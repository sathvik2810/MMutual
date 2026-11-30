"""End-to-end checks against the currently supplied filled-cheque PDF.

The source scans have no associated banking tables, fraud labels, or
registered signatures. These tests check the live API flow and ensure those
missing reference inputs are reported conservatively, without asserting any
cheque-specific field value.
"""
from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.cheque_repository import get_cheque_repository
from app.repositories.review_repository import get_review_repository


DATASET_PATH = Path(__file__).resolve().parents[3] / "data" / "filled_cheques.pdf"
client = TestClient(app)
REVIEWER_HEADERS = {"X-User-Role": "REVIEWER", "X-User-Id": "workflow-test-reviewer"}


@pytest.fixture(autouse=True)
def _clean_repositories():
    yield
    get_cheque_repository().clear_for_testing()
    get_review_repository().clear_for_testing()


def _representative_page_indexes(page_count: int) -> list[int]:
    if page_count <= 0:
        return []
    return sorted({0, page_count // 2, page_count - 1})


def _page_image(pdf: pymupdf.Document, page_index: int) -> bytes:
    page = pdf.load_page(page_index)
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False)
    return pixmap.tobytes("png")


@pytest.mark.skipif(not DATASET_PATH.exists(), reason="Current filled-cheque PDF dataset not present")
def test_filled_cheques_complete_the_api_review_and_audit_workflow():
    with pymupdf.open(DATASET_PATH) as pdf:
        page_indexes = _representative_page_indexes(len(pdf))
        assert page_indexes

        for page_index in page_indexes:
            upload = client.post(
                "/api/v1/cheques/upload",
                files={"file": ("filled-cheque-page.png", _page_image(pdf, page_index), "image/png")},
            )
            assert upload.status_code == 201, upload.text
            cheque_id = upload.json()["cheque_id"]

            ocr_start = client.post(f"/api/v1/cheques/{cheque_id}/ocr")
            assert ocr_start.status_code == 200, ocr_start.text
            ocr = client.get(f"/api/v1/cheques/{cheque_id}/ocr")
            assert ocr.status_code == 200, ocr.text
            ocr_body = ocr.json()
            assert ocr_body["ocr_status"] in {"COMPLETED", "LOW_CONFIDENCE", "PARTIAL"}
            required_fields = {"cheque_number", "account_number", "payee_name", "amount", "date"}
            assert {"date", "payee_name", "amount", "amount_in_words", "account_number", "micr"} <= set(
                ocr_body["extracted_data"]
            )
            assert any(ocr_body["extracted_data"][name]["value"] not in (None, "") for name in required_fields)

            validation = client.post(f"/api/v1/cheques/{cheque_id}/validate")
            assert validation.status_code == 200, validation.text
            assert "MICR" in validation.json()["checks"]

            fraud = client.post(f"/api/v1/cheques/{cheque_id}/fraud-analysis")
            assert fraud.status_code == 200, fraud.text
            assert "duplicate_analysis" in fraud.json()
            assert "image_analysis" in fraud.json()

            signature = client.post(f"/api/v1/cheques/{cheque_id}/signature-analysis")
            assert signature.status_code == 200, signature.text
            signature_body = signature.json()
            if signature_body["signature_present"]:
                assert signature_body["risk_level"] == "UNAVAILABLE"
                assert signature_body["indicator"] == "REFERENCE_SIGNATURE_NOT_FOUND"
            else:
                assert signature_body["indicator"] == "SIGNATURE_MISSING"

            anomaly = client.post(f"/api/v1/cheques/{cheque_id}/anomaly-analysis")
            assert anomaly.status_code == 200, anomaly.text
            assert anomaly.json()["analysis_status"] in {"COMPLETED", "INSUFFICIENT_DATA"}

            risk = client.post(f"/api/v1/cheques/{cheque_id}/risk-score")
            assert risk.status_code == 200, risk.text
            assert isinstance(risk.json()["unavailable_inputs"], list)

            decision = client.post(f"/api/v1/cheques/{cheque_id}/decision")
            assert decision.status_code == 200, decision.text
            decision_body = decision.json()
            assert decision_body["decision"] == "REVIEW"
            assert decision_body["reasons"]

            audit = client.get(f"/api/v1/cheques/{cheque_id}/audit")
            assert audit.status_code == 200, audit.text
            event_types = {event["event_type"] for event in audit.json()["events"]}
            assert {"OCR_COMPLETED", "VALIDATION_COMPLETED", "FRAUD_ANALYSIS_COMPLETED", "DECISION_GENERATED"} <= event_types

            if decision_body["decision"] == "REVIEW":
                queue_response = client.get("/api/v1/reviews", headers=REVIEWER_HEADERS)
                assert queue_response.status_code == 200, queue_response.text
                case = next(item for item in queue_response.json()["cases"] if item["cheque_id"] == cheque_id)
                assigned = client.post(
                    f"/api/v1/reviews/{case['review_case_id']}/assign",
                    json={"reviewer_id": "workflow-test-reviewer"},
                    headers=REVIEWER_HEADERS,
                )
                assert assigned.status_code == 200, assigned.text
                completed = client.post(
                    f"/api/v1/reviews/{case['review_case_id']}/complete",
                    json={"decision": "APPROVE", "comment": "Integration workflow verification."},
                    headers=REVIEWER_HEADERS,
                )
                assert completed.status_code == 200, completed.text
                assert completed.json()["status"] == "CLOSED"

            dashboard = client.get("/api/v1/dashboard/summary", headers=REVIEWER_HEADERS)
            assert dashboard.status_code == 200, dashboard.text
            assert dashboard.json()["total_cheques"] >= 1

            detail = client.get(f"/api/v1/cheques/{cheque_id}")
            assert detail.status_code == 200, detail.text
