"""Focused tests for layout-independent OCR candidate extraction."""
from __future__ import annotations

import numpy as np

from app.services.extraction.extraction_service import extract_cheque_data
from app.services.ocr.engine import OCRRawResult, WordBox


IMAGE = np.full((900, 1500, 3), 250, dtype=np.uint8)


def word(text, x, y, width=100, height=24, confidence=94, line=1):
    return WordBox(text, x, y, width, height, confidence, 1, 1, line, 1)


def ocr(words, raw_text=""):
    return OCRRawResult(
        "PaddleOCR", "test", raw_text, words,
        90, 1500, 900, status="COMPLETED",
    )


def test_arbitrary_indian_layout_uses_labels_and_relative_geometry():
    words = [
        word("A/C", 1050, 180), word("No", 1130,
                                     180), word("001234567890", 1220, 180, 190),
        word("Beneficiary", 120, 330, 140), word(
            "Kavita", 280, 330), word("Sharma", 370, 330),
        word("Date", 1120, 70), word("15-08-2026", 1210, 70, 150),
        word("Chq", 1060, 120), word(
            "No", 1120, 120), word("004321", 1200, 120),
        word("Amount", 100, 470), word("Rs.1,25,000/-", 230, 470, 180),
        word("Rupees", 100, 540), word(
            "One", 220, 540), word("Lakh", 280, 540),
        word("Twenty", 360, 540), word(
            "Five", 460, 540), word("Thousand", 530, 540),
        word("IFSC", 1050, 240), word("HDFC0123456", 1130, 240, 150),
        word("12345678900032156789012", 180, 820, 300, 24),
    ]
    result = extract_cheque_data("DYNAMIC-INDIA-001", ocr(words), IMAGE)

    assert result.fields["cheque_number"].value == "004321"
    assert result.fields["date"].value == "2026-08-15"
    assert result.fields["payee_name"].value == "Kavita Sharma"
    assert result.fields["amount"].value == 125000
    assert result.fields["amount_in_words"].value == "One Lakh Twenty Five Thousand"
    assert result.fields["account_number"].value == "001234567890"
    assert result.fields["ifsc"].value == "HDFC0123456"
    assert result.fields["micr"].value == "12345678900032156789012"
    assert result.fields["cheque_number"].bbox is not None
    assert result.fields["cheque_number"].extraction_method
    assert result.fields["cheque_number"].evidence
    assert result.validation_results["micr_cheque_number"]["status"] == "CONFLICT"


def test_conflicting_spatial_candidates_are_marked_ambiguous():
    words = [
        word("Date", 100, 100), word("01/01/2026", 210, 100),
        word("Date", 100, 180), word("02/01/2026", 210, 180),
    ]
    result = extract_cheque_data("DYNAMIC-CONFLICT-001", ocr(words), IMAGE)

    assert result.fields["date"].value in {"2026-01-01", "2026-01-02"}
    assert "date" in result.ambiguous_fields
    assert any(
        "conflicting OCR candidates" in warning for warning in result.warnings)
    assert result.extraction_status == "PARTIAL"


def test_low_confidence_handwritten_candidate_is_preserved_as_uncertain():
    words = [
        word("Pay", 120, 300), word("Ramesh", 230, 300, confidence=12),
        word("Kumar", 340, 300, confidence=18),
    ]
    result = extract_cheque_data("DYNAMIC-LOW-CONF-001", ocr(words), IMAGE)
    field = result.fields["payee_name"]

    assert field.value == "Ramesh Kumar"
    assert field.confidence < 40
    assert field.as_dict()["reliability"] == "UNCERTAIN"
    assert any("low OCR confidence" in warning for warning in result.warnings)


def test_missing_candidate_is_not_fabricated():
    result = extract_cheque_data("DYNAMIC-MISSING-001", ocr([]), IMAGE)

    assert result.fields["payee_name"].value is None
    assert result.fields["payee_name"].raw_value is None
    assert result.fields["payee_name"].as_dict(
    )["reliability"] == "NOT_DETECTED"
    assert "payee_name" in result.missing_fields


def test_micr_can_derive_cheque_number_from_bottom_line_structure():
    words = [word("12345678900012345678901", 80, 820, 300, confidence=96)]
    result = extract_cheque_data("DYNAMIC-MICR-001", ocr(words), IMAGE)

    assert result.fields["micr"].value == "12345678900012345678901"
    assert result.fields["cheque_number"].value == "000123"
    assert result.validation_results["micr_cheque_number"]["status"] == "CHEQUE_NUMBER_DERIVED_UNVERIFIED"


def test_date_boxes_beat_instructional_date_text_and_account_digits():
    words = [
        word("VALID FOR THREE MONTHS FROM THE DATE OF ISSUE", 80, 45, 600),
        *[word(digit, 1000 + index * 24, 55, 18, 30) for index, digit in enumerate("12042014")],
        word("A/C No", 100, 430), word("93859094338641", 220, 430, 220),
    ]
    result = extract_cheque_data("DATE-BOX-REGRESSION", ocr(words), IMAGE)

    assert result.fields["date"].value == "2014-04-12"
    assert result.fields["account_number"].value == "93859094338641"


def test_payee_anchor_stops_at_bearer_and_ignores_signature_instructions():
    words = [
        word("Pay", 80, 200), word("K.", 180, 200), word("Aruna", 225, 200),
        word("or", 340, 200), word("Bearer", 380, 200),
        word("GEETA MALHOTRA", 1050, 760, 180),
        word("Please sign above", 1050, 790, 180),
    ]
    result = extract_cheque_data("PAYEE-INSTRUCTION-REGRESSION", ocr(words), IMAGE)

    assert result.fields["payee_name"].value == "K. Aruna"


def test_numeric_candidates_are_not_reused_across_fields():
    words = [
        word("VALID", 80, 40), word("12042014", 1000, 40, 120),
        word("500028", 800, 100),
        word("Cheque No", 1000, 150), word("000123", 1120, 150),
        word("Account No", 80, 430), word("001234567890", 220, 430, 180),
        word("Amount", 80, 500), word("Rs. 14,00,000/-", 220, 500, 180),
        word("Rupees", 80, 550), word("Fourteen", 220, 550), word("Lakh", 340, 550),
        word("Only", 420, 550),
        word("12345678900012356789001", 120, 840, 360, 28),
    ]
    result = extract_cheque_data("NUMERIC-OWNERSHIP-REGRESSION", ocr(words), IMAGE)

    assert result.fields["cheque_number"].value == "000123"
    assert result.fields["account_number"].value == "001234567890"
    assert result.fields["amount"].value == 1400000
    assert result.fields["date"].value == "2014-04-12"
    assert result.fields["micr"].value == "12345678900012356789001"
    assert result.validation_results["micr_cheque_number"]["status"] == "PASS"


def test_amount_words_and_date_support_indian_formats():
    result = extract_cheque_data(
        "DYNAMIC-INDIA-002",
        ocr([], "Date: 07/11/2026\nAmount: Rs. 1,25,000/-\n"
            "Rupees One Lakh Twenty Five Thousand Only"),
        IMAGE,
    )

    assert result.fields["date"].value == "2026-11-07"
    assert result.fields["amount"].value == 125000
    assert result.fields["amount_in_words"].value == "One Lakh Twenty Five Thousand Only"
    assert result.validation_results["amount_consistency"]["status"] == "PASS"


def test_unparseable_numeric_amount_uses_words_as_uncertain_fallback():
    words = [
        word("Rupees", 100, 500), word("14,0001", 240, 500),
        word("Fourteen", 100, 560), word("Thousand", 220, 560),
        word("Only", 350, 560),
    ]
    result = extract_cheque_data("DYNAMIC-AMOUNT-FALLBACK", ocr(words), IMAGE)

    field = result.fields["amount"]
    assert field.value == 14000
    assert field.raw_value == "14,0001"
    assert field.source == "ocr_derived"
    assert field.validation_status == "UNCERTAIN"
    assert result.validation_results["amount_consistency"]["status"] == "UNCERTAIN"
    assert any("derived from amount in words" in warning for warning in result.warnings)


def test_amount_words_stop_at_ocr_misread_account_label_and_remain_uncertain():
    words = [
        word("Rupees", 80, 500), word("Seventeen", 190, 500),
        word("lakh", 330, 500), word("1100,000", 1040, 500, 130),
        word("oly", 190, 540), word("A/e", 80, 590),
        word("No", 145, 590), word("123456789012", 210, 590, 180),
    ]
    result = extract_cheque_data("DYNAMIC-AMOUNT-BOUNDARY", ocr(words), IMAGE)

    assert result.fields["amount_in_words"].value == "Seventeen lakh oly"
    assert result.fields["amount_in_words"].validation_status == "UNCERTAIN"
    assert result.fields["amount"].value == 1_700_000
    assert result.fields["amount"].source == "ocr_derived"
    assert result.fields["amount"].validation_status == "UNCERTAIN"
    assert result.validation_results["amount_consistency"]["status"] == "UNCERTAIN"
