"""Opt-in PostgreSQL integration tests for one-row-per-cheque OCR writes.

These tests never create a database or migrate it. Provision
mass_mutual_ocr_test separately, apply Alembic migrations with the explicit
test URL, then set MERIDIAN_ENABLE_POSTGRES_INTEGRATION_TESTS=1 to run them.
"""
from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest

from app.core.ocr_test_database import (
    OCR_TEST_DATABASE_NAME,
    ocr_integration_tests_enabled,
    validated_ocr_test_database_url,
)

pytestmark = pytest.mark.skipif(
    not ocr_integration_tests_enabled(),
    reason="Set MERIDIAN_ENABLE_POSTGRES_INTEGRATION_TESTS=1 and provide the validated isolated test URL.",
)


@pytest.fixture(scope="module")
def postgres_test_db():
    # URL validation is deliberately before create_engine or any app-model
    # import that can construct a SQLAlchemy engine.
    url = validated_ocr_test_database_url()
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=2, hide_parameters=True)
    sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    try:
        with engine.connect() as connection:
            database_name, address, port, version = connection.execute(text(
                "SELECT current_database(), host(inet_server_addr()), inet_server_port(), "
                "current_setting('server_version_num')::integer"
            )).one()
        if database_name != OCR_TEST_DATABASE_NAME or address != "127.0.0.1" or port != 5433:
            pytest.fail("Connected PostgreSQL endpoint did not match the dedicated OCR integration test target.")
        if not 180000 <= version < 190000:
            pytest.fail("OCR PostgreSQL integration tests require PostgreSQL 18.")

        # Imports that use app.core.database occur only after the strict URL
        # check; their global engine is also pinned to the same test URL when
        # the integration flag is enabled.
        from app.models.cheque import Cheque
        from app.models.processing_results import OCRResult
        from app.repositories.postgres_cheque_repository import PostgresChequeRepository

        yield SimpleNamespace(
            engine=engine,
            sessions=sessions,
            cheque_model=Cheque,
            ocr_model=OCRResult,
            repository=PostgresChequeRepository(sessions),
        )
    finally:
        engine.dispose()


@pytest.fixture
def test_cheque(postgres_test_db):
    db = postgres_test_db
    cheque_id = f"OCRIT-{uuid.uuid4().hex}"
    with db.sessions.begin() as session:
        session.add(db.cheque_model(
            cheque_id=cheque_id,
            image_path="integration-test-only",
            file_type="image/png",
            processing_status="UPLOADED",
        ))
    try:
        yield cheque_id
    finally:
        # Target only this test's unique key. No table-wide cleanup, TRUNCATE,
        # cascade, or shared application repository cleanup is used.
        with db.sessions.begin() as session:
            results = session.query(db.ocr_model).filter_by(cheque_id=cheque_id).all()
            for result in results:
                session.delete(result)
            cheque = session.get(db.cheque_model, cheque_id)
            if cheque is not None:
                session.delete(cheque)


def _read_ocr(db, cheque_id):
    with db.sessions() as session:
        return session.query(db.ocr_model).filter_by(cheque_id=cheque_id).one_or_none()


def _count_ocr(db, cheque_id):
    with db.sessions() as session:
        return session.query(db.ocr_model).filter_by(cheque_id=cheque_id).count()


def test_first_ocr_persistence_inserts_one_result(postgres_test_db, test_cheque):
    db = postgres_test_db
    db.repository.update(test_cheque, {"ocr": {
        "engine_name": "integration-engine", "engine_version": "1", "raw_text": "first run",
        "average_confidence": 91.5, "ocr_status": "SUCCESS",
    }})

    row = _read_ocr(db, test_cheque)
    assert row is not None
    assert row.raw_text == "first run"
    assert row.status == "SUCCESS"
    assert _count_ocr(db, test_cheque) == 1


def test_repeated_ocr_processing_updates_the_same_result(postgres_test_db, test_cheque):
    db = postgres_test_db
    db.repository.update(test_cheque, {"ocr": {
        "engine_name": "integration-engine", "raw_text": "initial result", "ocr_status": "SUCCESS",
    }})
    first = _read_ocr(db, test_cheque)

    db.repository.update(test_cheque, {"ocr": {
        "engine_name": "integration-engine", "raw_text": "updated result", "ocr_status": "SUCCESS",
    }})
    second = _read_ocr(db, test_cheque)

    assert first is not None and second is not None
    assert second.ocr_id == first.ocr_id
    assert second.raw_text == "updated result"
    assert _count_ocr(db, test_cheque) == 1


def test_extraction_upsert_updates_the_same_result(postgres_test_db, test_cheque):
    db = postgres_test_db
    db.repository.update(test_cheque, {"ocr": {
        "engine_name": "integration-engine", "raw_text": "payee text", "ocr_status": "SUCCESS",
    }})
    first = _read_ocr(db, test_cheque)
    extraction = {
        "extraction_status": "COMPLETED",
        "fields": {"payee_name": {"value": "Integration fixture payee", "confidence": 99}},
    }

    db.repository.update(test_cheque, {"extraction": extraction})
    after_extraction = _read_ocr(db, test_cheque)

    assert first is not None and after_extraction is not None
    assert after_extraction.ocr_id == first.ocr_id
    assert after_extraction.raw_text == "payee text"
    assert after_extraction.extracted_fields == extraction["fields"]
    assert after_extraction.full_result["ocr"]["raw_text"] == "payee text"
    assert after_extraction.full_result["extraction"] == extraction
    assert _count_ocr(db, test_cheque) == 1


def test_unique_cheque_id_constraint_rejects_duplicate_plain_insert(postgres_test_db, test_cheque):
    from sqlalchemy.exc import IntegrityError

    db = postgres_test_db
    db.repository.update(test_cheque, {"ocr": {
        "engine_name": "integration-engine", "raw_text": "original", "ocr_status": "SUCCESS",
    }})

    with pytest.raises(IntegrityError):
        with db.sessions.begin() as session:
            session.add(db.ocr_model(
                cheque_id=test_cheque,
                engine_name="duplicate-plain-insert",
                status="SUCCESS",
            ))

    assert _count_ocr(db, test_cheque) == 1


def test_simultaneous_upserts_complete_without_duplicate_results(postgres_test_db, test_cheque):
    db = postgres_test_db
    barrier = Barrier(2)

    def process(run_number: int):
        payload = {
            "engine_name": "integration-engine",
            "raw_text": f"concurrent run {run_number}",
            "ocr_status": "SUCCESS",
        }
        extraction = {
            "extraction_status": "COMPLETED",
            "fields": {"payee_name": {"value": f"Concurrent fixture {run_number}"}},
        }
        barrier.wait(timeout=20)
        # PostgresChequeRepository opens a fresh transaction/session for each
        # update, so these two workers exercise independent connections.
        db.repository.update(test_cheque, {"ocr": payload, "extraction": extraction})

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(process, (1, 2)))

    row = _read_ocr(db, test_cheque)
    assert row is not None
    assert row.raw_text in {"concurrent run 1", "concurrent run 2"}
    assert row.full_result["ocr"]["raw_text"] == row.raw_text
    assert "extraction" in row.full_result
    assert _count_ocr(db, test_cheque) == 1


def test_failure_after_ocr_upsert_rolls_back_the_transaction(postgres_test_db, test_cheque, monkeypatch):
    db = postgres_test_db
    db.repository.update(test_cheque, {"ocr": {
        "engine_name": "integration-engine", "raw_text": "committed baseline", "ocr_status": "SUCCESS",
    }})
    baseline = _read_ocr(db, test_cheque)
    assert baseline is not None

    def fail_after_ocr_upsert(*_args, **_kwargs):
        raise RuntimeError("injected failure after OCR upsert")

    monkeypatch.setattr(db.repository, "_apply_extraction", fail_after_ocr_upsert)
    with pytest.raises(RuntimeError, match="injected failure"):
        db.repository.update(test_cheque, {
            "ocr": {"engine_name": "integration-engine", "raw_text": "uncommitted replacement", "ocr_status": "SUCCESS"},
            "extraction": {"fields": {}},
        })

    after_failure = _read_ocr(db, test_cheque)
    assert after_failure is not None
    assert after_failure.ocr_id == baseline.ocr_id
    assert after_failure.raw_text == "committed baseline"
    assert after_failure.full_result == baseline.full_result
    assert _count_ocr(db, test_cheque) == 1
