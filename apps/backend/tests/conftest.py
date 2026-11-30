"""Test-only adapter for pre-authentication cheque workflow contract tests.

The historical service/API tests exercise processing and review business
behavior using X-User headers. Those headers are intentionally rejected by
production code. This fixture supplies an in-memory Principal only to those
legacy tests so they can continue testing their subject matter. Tests marked
``auth_boundary`` run against the real authentication dependency and prove
that absent/spoofed headers do not grant access.
"""
from __future__ import annotations

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core.authorization import Permission, Principal, get_current_principal
from app.core.database import get_db
from app.main import app


@pytest.fixture(autouse=True)
def isolate_repository_tests_from_persistent_postgres(monkeypatch):
    """Legacy test cleanup calls clear_for_testing on repository factories.

    Keep those tests on their in-memory adapters even when a developer's
    configured PostgreSQL database is reachable, so teardown cannot delete
    project records. Tests of Postgres repository behavior must inject an
    explicitly isolated test session/database.
    """
    from app.repositories import db_availability

    monkeypatch.setattr(db_availability, "postgres_available", lambda: False)


class _TestAuditSession:
    def add(self, _record) -> None:
        pass

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass


_ROLE_PERMISSIONS = {
    "ADMINISTRATOR": {"cheque.view", "audit.view", "users.view", "users.create", "users.update", "users.deactivate", "roles.assign", "permissions.manage", "system.configure"},
    "OPERATOR": {"cheque.upload", "cheque.process", "cheque.view"},
    "REVIEWER": {"cheque.view", "cheque.review", "cheque.approve", "cheque.reject"},
    "AUDITOR": {"cheque.view", "audit.view"},
    "SYSTEM_SERVICE": {"cheque.view", "cheque.process"},
}
_TEST_WORKFLOW_PERMISSIONS = frozenset(permission.value for permission in Permission)


@pytest.fixture(autouse=True)
def legacy_workflow_auth_adapter(request):
    if request.node.get_closest_marker("auth_boundary"):
        yield
        return

    def test_principal(request: Request) -> Principal:
        role_name = request.headers.get("X-User-Role")
        if role_name and role_name not in _ROLE_PERMISSIONS:
            raise HTTPException(status_code=401, detail="Authentication is required.")
        # Unannotated historic pipeline tests predate role-specific API
        # access. Give them a clearly test-only pipeline identity. Explicit
        # role headers still use the production role-to-permission matrix.
        permissions = _ROLE_PERMISSIONS.get(role_name, _TEST_WORKFLOW_PERMISSIONS)
        user_id = request.headers.get("X-User-Id") or f"TEST-{role_name or 'WORKFLOW'}"
        roles = frozenset({role_name or "TEST_WORKFLOW"})
        return Principal(user_id, "test-user", "test@example.invalid", roles, frozenset(permissions), False, None)

    app.dependency_overrides[get_current_principal] = test_principal
    app.dependency_overrides[get_db] = lambda: _TestAuditSession()
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_current_principal, None)
        app.dependency_overrides.pop(get_db, None)
