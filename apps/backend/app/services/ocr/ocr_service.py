"""OCR orchestration (docs/14_OCR_Engine.md S6, S16-S17).

Runs the configured OCREngine against Milestone 2's processed image. If
the result comes back LOW_CONFIDENCE, retries once against the original
(unprocessed) image as an alternate representation -- a concrete, simple
version of the documented "Attempt 1 standard preprocessing -> OCR ->
low confidence -> Attempt 2 enhanced preprocessing -> OCR -> compare
results" strategy (docs/14 S17), bounded to a single retry so it cannot
threaten the <30s/cheque budget.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
import logging

from app.services.ocr.engine import OCREngine, OCRRawResult
from app.services.ocr.tesseract_engine import get_ocr_engine, get_tesseract_engine
from app.services.preprocessing.preprocessing_service import load_image_bgr

logger = logging.getLogger(__name__)


def _extraction_quality(result: OCRRawResult, image) -> int:
    """Score usable field evidence so confident but incomplete OCR can fall back."""
    from app.services.extraction.extraction_service import REQUIRED_FIELDS, extract_cheque_data
    from app.services.validation.amount_words import words_to_amount

    extraction = extract_cheque_data("ocr_quality_check", result, image)
    score = sum(extraction.fields.get(name) is not None
                and extraction.fields[name].value not in (None, "") for name in REQUIRED_FIELDS)
    words = extraction.fields.get("amount_in_words")
    if words and words.value and words_to_amount(str(words.value)) is not None:
        score += 1
    if extraction.validation_results.get("amount_consistency", {}).get("status") == "PASS":
        score += 1
    return score


@dataclass
class OCRRunOutcome:
    result: OCRRawResult
    attempts: int
    total_processing_time_ms: float


def run_ocr_for_cheque(
    processed_image_path: str,
    original_image_path: str,
    *,
    engine: OCREngine | None = None,
) -> OCRRunOutcome:
    engine = engine or get_ocr_engine()
    start = time.perf_counter()
    attempts = 0

    try:
        load_start = time.perf_counter()
        processed_image = load_image_bgr(processed_image_path)
        logger.info(
            "ocr_stage stage=image_loading duration_ms=%.2f path=%s",
            (time.perf_counter() - load_start) * 1000, processed_image_path,
        )
    except Exception as exc:  # noqa: BLE001
        elapsed_ms = (time.perf_counter() - start) * 1000
        failed = OCRRawResult(
            engine_name=engine.name, engine_version=engine.version, raw_text="",
            status="FAILED", error_message=f"Unable to load processed image: {exc}",
            processing_time_ms=elapsed_ms,
        )
        return OCRRunOutcome(result=failed, attempts=0, total_processing_time_ms=elapsed_ms)

    errors: list[str] = []
    result = None
    attempts += 1
    try:
        result = engine.run(processed_image)
        if result.status in ("FAILED", "PARTIAL", "LOW_CONFIDENCE") or not result.raw_text.strip() or len(result.words) < 2:
            errors.append(
                result.error_message or "Primary OCR output was empty or insufficient.")
            result = None
    except Exception as exc:  # Paddle can fail during import, model loading, or inference.
        errors.append(str(exc))

    if result is None and engine.name != "Tesseract":
        logger.info(
            "ocr_stage stage=primary_quality_gate decision=tesseract_fallback reason=unusable_output")
        fallback = get_tesseract_engine()
        try:
            attempts += 1
            result = fallback.run(processed_image)
            if errors:
                result.error_message = "Primary OCR fallback: " + \
                    "; ".join(errors)
        except Exception as exc:
            errors.append(str(exc))
    elif result is not None and engine.name != "Tesseract":
        # Do not pay for a second OCR engine when the primary result already
        # contains reliable evidence for every required field. Tesseract is
        # reserved for clearly insufficient Paddle evidence.
        try:
            primary_score = _extraction_quality(result, processed_image)
            from app.services.extraction.extraction_service import REQUIRED_FIELDS
            reliable = primary_score >= len(REQUIRED_FIELDS)
            logger.info(
                "ocr_stage stage=primary_quality_gate decision=%s quality_score=%d",
                "stop" if reliable else "tesseract_fallback",
                primary_score,
            )
            if not reliable:
                fallback = get_tesseract_engine()
                attempts += 1
                fallback_result = fallback.run(processed_image)
                if (fallback_result.status not in ("FAILED", "PARTIAL", "LOW_CONFIDENCE")
                        and fallback_result.raw_text.strip() and len(fallback_result.words) >= 2
                        and _extraction_quality(fallback_result, processed_image) > primary_score):
                    fallback_result.error_message = (
                        f"PaddleOCR extraction incomplete (quality {primary_score}); "
                        "Tesseract fallback produced stronger field evidence."
                    )
                    result = fallback_result
        except Exception as exc:
            # Fallback quality evaluation is best-effort; retain valid Paddle
            # output when Tesseract is unavailable or itself errors.
            errors.append(f"Tesseract quality fallback unavailable: {exc}")
    elif result is None:
        # A caller may explicitly inject Tesseract for isolated adapter use.
        result = OCRRawResult(engine.name, engine.version, "",
                              status="FAILED", error_message="; ".join(errors))

    if result is None:
        fallback = get_tesseract_engine()
        result = OCRRawResult(fallback.name, "unavailable", "", status="FAILED",
                              error_message="; ".join(errors) or "Both OCR engines failed.")

    if result.engine_name == "Tesseract" and result.status == "LOW_CONFIDENCE":
        try:
            original_image = load_image_bgr(original_image_path)
            retry_result = get_tesseract_engine().run(original_image)
            attempts += 1
            if retry_result.average_confidence > result.average_confidence:
                result = retry_result
        except Exception:  # noqa: BLE001 - retry is best-effort; keep the first result on any failure
            pass

    total_elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "ocr_stage stage=ocr_orchestration duration_ms=%.2f attempts=%d engine=%s",
        total_elapsed_ms, attempts, result.engine_name,
    )
    return OCRRunOutcome(result=result, attempts=attempts, total_processing_time_ms=total_elapsed_ms)
