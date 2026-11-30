"""Basic validation for the MICR evidence already extracted from OCR.

MICR formats vary by country and bank, so this validator does not invent a
single universal layout. It checks basic digit structure and carries forward
the extraction stage's account/cheque cross-check when available.
"""

from __future__ import annotations

import re

from app.core.config import settings
from app.services.validation.models import CheckResult


def check_micr(fields: dict, extraction_validation: dict | None = None) -> CheckResult:
    severity = settings.validation_severities.get("MICR", "MEDIUM")
    micr_entry = fields.get("micr") or {}
    value = micr_entry.get("value") if isinstance(micr_entry, dict) else None
    if value in (None, ""):
        return CheckResult("MICR", "NOT_CHECKED", severity, "MICR line was not available from OCR.")

    digits = re.sub(r"\D", "", str(value))
    if len(digits) < 15 or len(digits) > 32:
        return CheckResult(
            "MICR", "WARNING", severity,
            "MICR text was detected, but its digit length is outside the supported basic range.",
            details={"digit_count": len(digits)},
        )

    status = (extraction_validation or {}).get("micr_cheque_number", {}).get("status")
    details = {"digit_count": len(digits), "extraction_status": status}
    if status in ("CONFLICT", "ACCOUNT_FRAGMENT_CONFLICT"):
        return CheckResult(
            "MICR", "FAIL", severity,
            "MICR evidence conflicts with the extracted cheque number or account fragment.",
            details=details,
        )
    if status in ("PASS", "CHEQUE_NUMBER_DERIVED"):
        return CheckResult("MICR", "PASS", "INFO", "MICR structure and available cross-field evidence are consistent.", details)
    if status in ("CHEQUE_NUMBER_MATCH_ACCOUNT_UNVERIFIED", "CHEQUE_NUMBER_DERIVED_UNVERIFIED"):
        return CheckResult(
            "MICR", "WARNING", severity,
            "MICR cheque serial is plausible, but account consistency could not be verified.", details,
        )
    return CheckResult(
        "MICR", "WARNING", severity,
        "MICR text has plausible length, but cross-field consistency could not be established.", details,
    )
