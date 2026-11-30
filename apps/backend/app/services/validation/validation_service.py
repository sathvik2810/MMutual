"""Validation Engine orchestrator (docs/16_Validation_Engine.md S7,
S25-S28).

Coordinates all the individual validators against a cheque's Milestone 3
extraction result and the Milestone 1 mock banking data, and assembles
the structured, explainable ValidationSummary.

Module boundary: this service does not declare a cheque fraudulent, does
not calculate a fraud/risk score, and does not approve/reject anything
(docs/16 S47) -- it only produces the evidence those later modules
(Milestones 5 and 7) will consume.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import logging
import time

from app.core.config import settings
from app.repositories.banking_repository import BankingDataRepository, get_banking_repository
from app.repositories.cheque_repository import get_cheque_repository
from app.services.audit import audit_service
from app.services.validation.exceptions import ChequeNotExtractedError
from app.services.validation.models import CheckResult, ValidationSummary, compute_overall_status
from app.services.validation.validators.account_validator import check_account_exists, check_account_status
from app.services.validation.validators.amount_validator import check_amount, check_amount_consistency
from app.services.validation.validators.cheque_validator import check_cheque_series, check_cheque_status
from app.services.validation.validators.cross_field_validator import check_cross_field
from app.services.validation.validators.date_validator import check_date_window
from app.services.validation.validators.duplicate_validator import check_duplicate
from app.services.validation.validators.payee_validator import check_payee_match
from app.services.validation.validators.required_fields import check_required_fields
from app.services.validation.validators.routing_validator import check_routing_transit
from app.services.validation.validators.micr_validator import check_micr

logger = logging.getLogger(__name__)


def _field_value(fields: dict, name: str):
    return fields.get(name, {}).get("value")


def _check_extraction_confidence(extraction: dict) -> CheckResult:
    """Carry OCR uncertainty into validation so it cannot disappear before decisions."""
    fields = extraction.get("fields", {})
    review_fields = {
        "cheque_number", "account_number", "routing_transit_number", "payee_name",
        "date", "amount", "amount_in_words", "micr",
    }
    ambiguous = set(extraction.get("ambiguous_fields", []))
    uncertain: list[str] = []
    for name in sorted(review_fields):
        field = fields.get(name)
        if not isinstance(field, dict):
            continue
        value = field.get("value")
        raw_value = field.get("raw_value")
        if value in (None, "") and not raw_value:
            continue
        confidence = field.get("confidence")
        has_confidence_metadata = "confidence" in field or "source" in field
        if (name in ambiguous or field.get("validation_status") == "UNCERTAIN"
                or (has_confidence_metadata and confidence is None)
                or (confidence is not None and confidence < settings.ocr_field_low_confidence_threshold)
                or value in (None, "")):
            uncertain.append(name)

    severity = settings.validation_severities.get("EXTRACTION_CONFIDENCE", "HIGH")
    if uncertain:
        return CheckResult(
            "EXTRACTION_CONFIDENCE", "WARNING", severity,
            "One or more extracted cheque fields are missing, ambiguous, or below the configured OCR confidence threshold; manual verification is required.",
            details={"uncertain_fields": uncertain},
        )
    return CheckResult(
        "EXTRACTION_CONFIDENCE", "PASS", "INFO",
        "All populated decision fields have usable confidence and no unresolved OCR ambiguity.",
    )


def _collect_live_duplicate_candidates(cheque_id: str) -> list[dict]:
    repo = get_cheque_repository()
    candidates: list[dict] = []
    for record in repo.list_all():
        if record["cheque_id"] == cheque_id:
            continue
        extraction = record.get("extraction")
        if not extraction:
            continue
        fields = extraction.get("fields", {})
        candidates.append({
            "cheque_id": record["cheque_id"],
            "account_number": _field_value(fields, "account_number"),
            "cheque_number": _field_value(fields, "cheque_number"),
            "amount": _field_value(fields, "amount"),
            "cheque_date": _field_value(fields, "date"),
        })
    return candidates


def validate_cheque(
    cheque_id: str,
    *,
    processing_date: date | None = None,
    banking_repo: BankingDataRepository | None = None,
) -> ValidationSummary:
    start = time.perf_counter()
    repo = get_cheque_repository()
    record = repo.get(cheque_id)
    if record is None:
        raise KeyError(cheque_id)

    extraction = record.get("extraction")
    if extraction is None:
        raise ChequeNotExtractedError(
            "Cheque has not completed OCR/extraction yet; validation cannot run."
        )

    banking_repo = banking_repo or get_banking_repository()
    processing_date = processing_date or datetime.now(timezone.utc).date()
    fields = extraction.get("fields", {})

    checks: dict[str, CheckResult] = {}

    checks["REQUIRED_FIELDS"] = check_required_fields(fields)
    checks["EXTRACTION_CONFIDENCE"] = _check_extraction_confidence(extraction)

    account_number = _field_value(fields, "account_number")
    account_exists_result, account = check_account_exists(
        account_number, banking_repo)
    checks["ACCOUNT_EXISTS"] = account_exists_result
    checks["ACCOUNT_STATUS"] = check_account_status(account)

    cheque_number = _field_value(fields, "cheque_number")
    checks["CHEQUE_SERIES"] = check_cheque_series(cheque_number, account)
    cheque_status_result, issuance = check_cheque_status(
        account_number, cheque_number, banking_repo)
    checks["CHEQUE_STATUS"] = cheque_status_result

    date_value = _field_value(fields, "date")
    checks["DATE_WINDOW"] = check_date_window(date_value, processing_date)

    payee_value = _field_value(fields, "payee_name")
    checks["PAYEE_MATCH"] = check_payee_match(payee_value, issuance)

    routing_value = _field_value(fields, "routing_transit_number")
    checks["ROUTING_TRANSIT"] = check_routing_transit(routing_value, account)
    checks["MICR"] = check_micr(fields, extraction.get("validation_results", {}))

    amount_value = _field_value(fields, "amount")
    checks["AMOUNT"] = check_amount(amount_value)

    amount_in_words_value = _field_value(fields, "amount_in_words")
    amount_field = fields.get("amount", {})
    amount_words_field = fields.get("amount_in_words", {})
    if (isinstance(amount_field, dict) and amount_field.get("source") == "ocr_derived") or (
        isinstance(amount_words_field, dict)
        and amount_words_field.get("validation_status") == "UNCERTAIN"
    ):
        checks["AMOUNT_CONSISTENCY"] = CheckResult(
            "AMOUNT_CONSISTENCY", "WARNING",
            settings.validation_severities.get("AMOUNT_CONSISTENCY", "HIGH"),
            "OCR could not reliably verify the amount figures against the amount in words; manual verification is required.",
            details={
                "numeric_amount_ocr": amount_field.get("raw_value") if isinstance(amount_field, dict) else None,
                "amount_in_words_ocr": amount_words_field.get("raw_value") if isinstance(amount_words_field, dict) else None,
            },
        )
    else:
        checks["AMOUNT_CONSISTENCY"] = check_amount_consistency(
            amount_value, amount_in_words_value)

    live_candidates = _collect_live_duplicate_candidates(cheque_id)
    checks["DUPLICATE_CHECK"] = check_duplicate(
        cheque_id=cheque_id, account_number=account_number, cheque_number=cheque_number,
        amount=amount_value, date_value=date_value, banking_repo=banking_repo,
        live_candidates=live_candidates,
    )

    checks["CROSS_FIELD"] = check_cross_field(checks)

    overall_status = compute_overall_status(checks)
    summary = ValidationSummary(
        cheque_id=cheque_id,
        overall_validation_status=overall_status,
        checks=checks,
        validation_timestamp=datetime.now(timezone.utc).isoformat(),
    )

    repo.update(cheque_id, {
        "validation": summary.as_dict(),
        "processing_status": "VALIDATED",
    })
    audit_service.record(
        event_type="VALIDATION_COMPLETED", cheque_id=cheque_id, source="SYSTEM",
        new_status="VALIDATED", action="RUN_VALIDATION", result=overall_status,
        reason=summary.validation_message,
    )

    logger.info(
        "ocr_stage stage=validation duration_ms=%.2f status=%s",
        (time.perf_counter() - start) * 1000, overall_status,
    )

    return summary


def get_validation_result(cheque_id: str) -> dict | None:
    record = get_cheque_repository().get(cheque_id)
    if record is None:
        return None
    return record.get("validation")
