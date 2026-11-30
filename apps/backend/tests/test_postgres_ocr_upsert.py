"""Unit coverage for PostgreSQL OCR persistence without opening a DB connection."""
from types import SimpleNamespace

from sqlalchemy.dialects import postgresql

from app.models.cheque import Cheque
from app.repositories.postgres_cheque_repository import PostgresChequeRepository


class _CaptureSession:
    def __init__(self):
        self.statements = []

    def scalars(self, statement):
        self.statements.append(statement)
        return SimpleNamespace(one=lambda: object())


def _compiled(session, index=0):
    return str(session.statements[index].compile(dialect=postgresql.dialect()))


def test_first_ocr_result_uses_single_atomic_insert_on_conflict_update():
    session = _CaptureSession()
    repo = PostgresChequeRepository()
    repo._apply_ocr(session, Cheque(cheque_id="test-ocr", image_path="", file_type=""), {
        "engine_name": "engine-v1", "raw_text": "first result", "ocr_status": "SUCCESS",
    })

    sql = _compiled(session)
    assert sql.startswith("INSERT INTO ocr_results")
    assert "ON CONFLICT (cheque_id) DO UPDATE" in sql
    assert "raw_text = excluded.raw_text" in sql
    assert len(session.statements) == 1  # no check-then-insert query


def test_repeated_and_retried_ocr_runs_reuse_the_same_unique_key_upsert():
    session = _CaptureSession()
    repo = PostgresChequeRepository()
    cheque = Cheque(cheque_id="test-ocr", image_path="", file_type="")
    for text in ("first", "retry", "concurrent retry"):
        repo._apply_ocr(session, cheque, {"engine_name": "engine-v1", "raw_text": text, "ocr_status": "SUCCESS"})

    assert len(session.statements) == 3
    assert all("ON CONFLICT (cheque_id) DO UPDATE" in _compiled(session, i) for i in range(3))
    assert all("cheque_id" in _compiled(session, i) for i in range(3))


def test_extraction_persistence_also_uses_atomic_upsert():
    session = _CaptureSession()
    repo = PostgresChequeRepository()
    repo._apply_extraction(session, Cheque(cheque_id="test-ocr", image_path="", file_type=""), {"fields": {}})

    sql = _compiled(session)
    assert sql.startswith("INSERT INTO ocr_results")
    assert "ON CONFLICT (cheque_id) DO UPDATE" in sql


def test_repository_writes_use_transaction_context_for_rollback_on_failure():
    class Transaction:
        def __init__(self, session):
            self.session = session
            self.rolled_back = False

        def __enter__(self):
            return self.session

        def __exit__(self, exc_type, _exc, _tb):
            self.rolled_back = exc_type is not None

    class Session:
        def get(self, _model, _cheque_id):
            return Cheque(cheque_id="test-ocr", image_path="", file_type="")

    class Factory:
        def __init__(self):
            self.transaction = Transaction(Session())

        def begin(self):
            return self.transaction

    factory = Factory()
    repo = PostgresChequeRepository(factory)
    repo._apply_ocr = lambda *_args: (_ for _ in ()).throw(RuntimeError("simulated persistence error"))

    try:
        repo.update("test-ocr", {"ocr": {"engine_name": "test"}})
    except RuntimeError:
        pass
    else:
        raise AssertionError("the simulated failure should propagate")

    assert factory.transaction.rolled_back
