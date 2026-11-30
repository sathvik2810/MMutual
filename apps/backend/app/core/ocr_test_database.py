"""Fail-closed URL validation for opt-in OCR PostgreSQL integration tests."""
from __future__ import annotations

import os

from sqlalchemy.engine import URL, make_url

OCR_TEST_DATABASE_NAME = "mass_mutual_ocr_test"
OCR_TEST_HOST = "127.0.0.1"
OCR_TEST_PORT = 5433
OCR_TEST_ROLE = "mass_mutual_ocr_test"
OCR_TEST_FLAG = "MERIDIAN_ENABLE_POSTGRES_INTEGRATION_TESTS"
OCR_TEST_URL_ENV = "MERIDIAN_TEST_DATABASE_URL"


def ocr_integration_tests_enabled() -> bool:
    return os.environ.get(OCR_TEST_FLAG) == "1"


def validated_ocr_test_database_url() -> URL:
    """Return the dedicated URL or fail before any connection is opened.

    The password must be absent from the URL so psycopg obtains it from the
    configured PGPASSFILE. Error messages deliberately never include the URL.
    """
    if not ocr_integration_tests_enabled():
        raise RuntimeError(f"Set {OCR_TEST_FLAG}=1 to enable OCR PostgreSQL integration tests.")

    raw_url = os.environ.get(OCR_TEST_URL_ENV)
    if not raw_url:
        raise RuntimeError(f"{OCR_TEST_URL_ENV} must target the dedicated OCR test database.")
    try:
        url = make_url(raw_url)
    except Exception:  # noqa: BLE001 - suppress parser details that could echo a URL
        raise RuntimeError(f"{OCR_TEST_URL_ENV} is malformed.") from None

    if (
        url.drivername != "postgresql+psycopg"
        or url.host != OCR_TEST_HOST
        or url.port != OCR_TEST_PORT
        or url.database != OCR_TEST_DATABASE_NAME
        or url.username != OCR_TEST_ROLE
        or url.password is not None
        or bool(url.query)
    ):
        raise RuntimeError(
            f"{OCR_TEST_URL_ENV} must use the dedicated role and target "
            f"{OCR_TEST_HOST}:{OCR_TEST_PORT}/{OCR_TEST_DATABASE_NAME} with password-file authentication."
        )
    return url
