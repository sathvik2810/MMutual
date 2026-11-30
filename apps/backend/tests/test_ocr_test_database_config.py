"""Unit tests for the fail-closed OCR integration database URL validator."""
import pytest

from app.core.ocr_test_database import (
    OCR_TEST_FLAG,
    OCR_TEST_URL_ENV,
    validated_ocr_test_database_url,
)


GOOD_URL = "postgresql+psycopg://mass_mutual_ocr_test@127.0.0.1:5433/mass_mutual_ocr_test"


def _configure(monkeypatch, url=GOOD_URL, flag="1"):
    monkeypatch.setenv(OCR_TEST_FLAG, flag)
    if url is None:
        monkeypatch.delenv(OCR_TEST_URL_ENV, raising=False)
    else:
        monkeypatch.setenv(OCR_TEST_URL_ENV, url)


def test_validated_url_is_exact_test_target_without_embedded_password(monkeypatch):
    _configure(monkeypatch)
    url = validated_ocr_test_database_url()
    assert url.host == "127.0.0.1"
    assert url.port == 5433
    assert url.database == "mass_mutual_ocr_test"
    assert url.username == "mass_mutual_ocr_test"
    assert url.password is None


@pytest.mark.parametrize("flag,url", [
    ("0", GOOD_URL),
    ("1", None),
    ("1", "not a URL"),
    ("1", "postgresql+psycopg://test@localhost:5433/mass_mutual_ocr_test"),
    ("1", "postgresql+psycopg://test@127.0.0.1:5432/mass_mutual_ocr_test"),
    ("1", "postgresql+psycopg://test@127.0.0.1:5433/mass_mutual_db"),
    ("1", "postgresql+psycopg://other@127.0.0.1:5433/mass_mutual_ocr_test"),
    ("1", "postgresql+psycopg://mass_mutual_ocr_test:secret@127.0.0.1:5433/mass_mutual_ocr_test"),
    ("1", GOOD_URL + "?sslmode=disable"),
])
def test_invalid_or_unsafe_target_is_rejected_before_connecting(monkeypatch, flag, url):
    _configure(monkeypatch, url=url, flag=flag)
    with pytest.raises(RuntimeError):
        validated_ocr_test_database_url()
