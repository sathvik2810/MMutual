from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets

from fastapi import Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.auth import LoginAttempt, UserRole, UserSession
from app.models.review import User
from app.services.auth.audit import record_auth_event
from app.services.auth.security import dummy_password_check, hash_password, needs_rehash, random_token, token_digest, verify_password


class InvalidCredentials(Exception):
    pass


class LoginRateLimited(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _login_keys(username: str, ip_address: str) -> list[str]:
    normalized = username.strip().casefold()
    values = (f"account:{normalized}", f"source:{normalized}:{ip_address}")
    return [hashlib.sha256(value.encode("utf-8")).hexdigest() for value in values]


def _lock_key(key_hash: str) -> int:
    return int.from_bytes(bytes.fromhex(key_hash)[:8], "big", signed=True)


def _rate_limited(db: Session, keys: list[str], now: datetime) -> bool:
    for key_hash in keys:
        db.execute(select(func.pg_advisory_xact_lock(_lock_key(key_hash))))
        attempt = db.scalar(select(LoginAttempt).where(LoginAttempt.key_hash == key_hash).with_for_update())
        if attempt and attempt.locked_until and attempt.locked_until > now:
            return True
    return False


def _record_failed_attempt(db: Session, keys: list[str], now: datetime) -> None:
    window = timedelta(minutes=settings.auth_login_window_minutes)
    lockout = timedelta(minutes=settings.auth_login_lockout_minutes)
    for key_hash in keys:
        attempt = db.scalar(select(LoginAttempt).where(LoginAttempt.key_hash == key_hash).with_for_update())
        if not attempt:
            attempt = LoginAttempt(key_hash=key_hash, failure_count=0, window_started_at=now)
            db.add(attempt)
        if now - attempt.window_started_at >= window:
            attempt.failure_count = 0
            attempt.window_started_at = now
            attempt.locked_until = None
        attempt.failure_count += 1
        if attempt.failure_count >= settings.auth_login_max_failures:
            attempt.locked_until = now + lockout
        attempt.updated_at = now


def authenticate_user(db: Session, *, username: str, password: str, request: Request) -> User:
    ip_address = request.client.host if request.client else "unknown"
    keys = _login_keys(username, ip_address)
    now = _now()
    if _rate_limited(db, keys, now):
        record_auth_event(db, event_type="LOGIN_RATE_LIMITED", result="DENIED", request=request)
        db.commit()
        raise LoginRateLimited

    normalized = username.strip().casefold()
    user = db.scalar(select(User).where(
        func.lower(User.username) == normalized,
    ).limit(1))
    if user is None and "@" in normalized:
        user = db.scalar(select(User).where(func.lower(User.email) == normalized).limit(1))

    password_ok = verify_password(password, user.password_hash) if user else False
    if user is None:
        dummy_password_check(password)
    roles = db.scalars(select(UserRole.role_name).where(UserRole.user_id == user.user_id)).all() if user else []
    account_ok = bool(user and user.status == "ACTIVE" and roles and "SYSTEM_SERVICE" not in roles)
    if not password_ok or not account_ok:
        _record_failed_attempt(db, keys, now)
        record_auth_event(
            db,
            event_type="LOGIN_FAILED",
            result="DENIED",
            request=request,
            user_id=user.user_id if user else None,
        )
        db.commit()
        raise InvalidCredentials

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    db.execute(delete(LoginAttempt).where(LoginAttempt.key_hash.in_(keys)))
    return user


def create_session(db: Session, *, user: User, request: Request) -> tuple[str, str, datetime]:
    now = _now()
    token, csrf_token = random_token(), random_token()
    expires_at = now + timedelta(hours=settings.auth_session_lifetime_hours)
    db.add(UserSession(
        user_id=user.user_id,
        token_hash=token_digest(token),
        csrf_hash=token_digest(csrf_token),
        created_at=now,
        expires_at=expires_at,
        last_seen_at=now,
    ))
    record_auth_event(db, event_type="LOGIN_SUCCEEDED", result="SUCCESS", request=request, user_id=user.user_id)
    db.commit()
    return token, csrf_token, expires_at


def revoke_session(db: Session, *, session: UserSession, request: Request, event_type: str = "LOGOUT") -> None:
    if session.revoked_at is None:
        session.revoked_at = _now()
        record_auth_event(db, event_type=event_type, result="SUCCESS", request=request, user_id=session.user_id)
        db.commit()


def update_password(db: Session, *, user: User, current_password: str, new_password: str, session: UserSession, request: Request) -> None:
    if not verify_password(current_password, user.password_hash):
        record_auth_event(db, event_type="PASSWORD_CHANGE_FAILED", result="DENIED", request=request, user_id=user.user_id)
        db.commit()
        raise InvalidCredentials
    if len(new_password) < 12 or len(new_password) > 128 or not re.search(r"[A-Za-z]", new_password) or not re.search(r"\d", new_password):
        raise ValueError("Password must be 12-128 characters and include a letter and a number.")
    user.password_hash = hash_password(new_password)
    user.password_change_required = False
    user.updated_at = _now()
    now = _now()
    db.execute(
        UserSession.__table__.update()
        .where(UserSession.user_id == user.user_id, UserSession.session_id != session.session_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_auth_event(db, event_type="PASSWORD_CHANGED", result="SUCCESS", request=request, user_id=user.user_id)
    db.commit()


def validate_employee_password(password: str) -> None:
    if len(password) < 12 or len(password) > 128:
        raise ValueError("Password must be between 12 and 128 characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must include at least one letter and one number.")


def make_password_hash(password: str) -> str:
    validate_employee_password(password)
    return hash_password(password)
