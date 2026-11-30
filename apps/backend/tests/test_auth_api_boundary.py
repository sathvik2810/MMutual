from fastapi.testclient import TestClient
import pytest

from app.main import app


client = TestClient(app)
pytestmark = pytest.mark.auth_boundary


def test_cheque_read_requires_a_session_even_when_role_headers_are_supplied():
    response = client.get(
        "/api/v1/cheques",
        headers={"X-User-Role": "OPERATOR", "X-User-Id": "spoofed-user"},
    )
    assert response.status_code == 401


def test_cheque_upload_requires_a_session_even_when_role_headers_are_supplied():
    response = client.post(
        "/api/v1/cheques/upload",
        files={"file": ("sample.png", b"not-an-image", "image/png")},
        headers={"X-User-Role": "OPERATOR", "X-User-Id": "spoofed-user"},
    )
    assert response.status_code == 401


def test_review_queue_requires_a_session():
    assert client.get("/api/v1/reviews").status_code == 401
