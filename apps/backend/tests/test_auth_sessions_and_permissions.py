from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Request, Response

from app.core.authorization import Permission, Principal, get_current_principal, require_permission
from app.services.auth.auth_service import create_session, revoke_session, update_password
from app.services.auth.security import hash_password, token_digest, verify_password


class FakeDatabase:
    def __init__(self, *, session=None, user=None, values=()):
        self.session = session
        self.user = user
        self.values = list(values)
        self.added = []
        self.commits = 0
        self.executed = []

    def scalar(self, _statement):
        return self.session

    def scalars(self, _statement):
        return SimpleNamespace(all=lambda: self.values.pop(0))

    def get(self, _model, _key):
        return self.user

    def add(self, instance):
        self.added.append(instance)

    def execute(self, statement):
        self.executed.append(statement)

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


def make_request(*, method="GET", path="/api/v1/cheques", token="raw-session", csrf=None, csrf_header=None):
    cookies = [f"meridian_session={token}"] if token else []
    if csrf:
        cookies.append(f"meridian_csrf={csrf}")
    headers = [(b"cookie", "; ".join(cookies).encode())] if cookies else []
    if csrf_header:
        headers.append((b"x-csrf-token", csrf_header.encode()))
    return Request({
        "type": "http", "method": method, "path": path, "scheme": "http",
        "server": ("testserver", 80), "client": ("127.0.0.1", 50000),
        "headers": headers, "query_string": b"", "state": {},
    })


def make_identity(*, active=True, forced=False, revoked=False, expires=None):
    session = SimpleNamespace(
        token_hash=token_digest("raw-session"), csrf_hash=token_digest("csrf-secret"),
        user_id="user-1", session_id="session-1", revoked_at=datetime.now(timezone.utc) if revoked else None,
        expires_at=expires or datetime.now(timezone.utc) + timedelta(hours=1),
    )
    user = SimpleNamespace(
        user_id="user-1", username="reviewer", email="reviewer@example.invalid",
        status="ACTIVE" if active else "INACTIVE", password_change_required=forced,
    )
    db = FakeDatabase(session=session, user=user, values=[["REVIEWER"], ["cheque.view", "cheque.review", "cheque.approve"]])
    return db, session, user


def test_session_resolves_roles_and_permissions_from_database():
    db, _session, _user = make_identity()
    principal = get_current_principal(make_request(), Response(), db)
    assert principal.role_names == {"REVIEWER"}
    assert principal.has_permission(Permission.CHEQUE_APPROVE)
    assert principal.user_id == "user-1"


def test_missing_revoked_expired_and_inactive_sessions_are_rejected():
    with pytest.raises(HTTPException) as missing:
        get_current_principal(make_request(token=None), Response(), FakeDatabase())
    assert missing.value.status_code == 401

    for kwargs in (
        {"revoked": True},
        {"expires": datetime.now(timezone.utc) - timedelta(seconds=1)},
        {"active": False},
    ):
        db, _session, _user = make_identity(**kwargs)
        with pytest.raises(HTTPException) as rejected:
            get_current_principal(make_request(), Response(), db)
        assert rejected.value.status_code == 401


def test_csrf_token_must_match_cookie_and_stored_digest():
    db, _session, _user = make_identity()
    with pytest.raises(HTTPException) as rejected:
        get_current_principal(
            make_request(method="POST", csrf="csrf-secret", csrf_header="wrong"), Response(), db,
        )
    assert rejected.value.status_code == 403

    db, _session, _user = make_identity()
    principal = get_current_principal(
        make_request(method="POST", csrf="csrf-secret", csrf_header="csrf-secret"), Response(), db,
    )
    assert principal.user_id == "user-1"


def test_forced_password_change_blocks_cheque_api_but_allows_password_routes():
    db, _session, _user = make_identity(forced=True)
    with pytest.raises(HTTPException, match="PASSWORD_CHANGE_REQUIRED"):
        get_current_principal(make_request(), Response(), db)

    db, _session, _user = make_identity(forced=True)
    principal = get_current_principal(
        make_request(path="/api/v1/auth/change-password"), Response(), db,
    )
    assert principal.password_change_required


def test_permission_dependency_rejects_and_audits_missing_permission():
    principal = Principal("user-1", "auditor", "a@example.invalid", frozenset({"AUDITOR"}), frozenset({"cheque.view"}), False, None)
    db = FakeDatabase()
    dependency = require_permission(Permission.CHEQUE_APPROVE)
    with pytest.raises(HTTPException) as rejected:
        dependency(make_request(), principal, db)
    assert rejected.value.status_code == 403
    assert db.commits == 1
    assert db.added[0].event_type == "AUTHORIZATION_DENIED"


def test_session_creation_and_logout_store_only_token_digests_and_revoke():
    db = FakeDatabase()
    user = SimpleNamespace(user_id="user-1")
    request = make_request()
    session_token, csrf_token, expiry = create_session(db, user=user, request=request)
    stored = next(item for item in db.added if hasattr(item, "token_hash"))
    assert stored.token_hash == token_digest(session_token)
    assert stored.csrf_hash == token_digest(csrf_token)
    assert stored.token_hash != session_token
    assert expiry > datetime.now(timezone.utc)

    revoke_session(db, session=stored, request=request)
    assert stored.revoked_at is not None
    assert db.commits == 2


def test_password_change_hashes_new_password_and_revokes_other_sessions():
    old_password = "PreviousPassword123"
    new_password = "ReplacementPassword456"
    user = SimpleNamespace(
        user_id="user-1", password_hash=hash_password(old_password),
        password_change_required=True, updated_at=None,
    )
    current_session = SimpleNamespace(session_id="current", user_id="user-1")
    db = FakeDatabase()
    update_password(
        db, user=user, current_password=old_password, new_password=new_password,
        session=current_session, request=make_request(method="POST", path="/api/v1/auth/change-password"),
    )
    assert verify_password(new_password, user.password_hash)
    assert not user.password_change_required
    assert db.executed
    assert db.commits == 1
