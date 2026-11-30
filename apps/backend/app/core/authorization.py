from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.auth import AuthenticationAuditEvent, RolePermission, UserRole, UserSession
from app.models.review import User
from app.services.auth.security import constant_time_digest_matches, token_digest


class Permission(str, Enum):
    CHEQUE_UPLOAD = "cheque.upload"
    CHEQUE_PROCESS = "cheque.process"
    CHEQUE_VIEW = "cheque.view"
    CHEQUE_REVIEW = "cheque.review"
    CHEQUE_APPROVE = "cheque.approve"
    CHEQUE_REJECT = "cheque.reject"
    REVIEW_VIEW = "cheque.review"
    REVIEW_UPDATE = "cheque.review"
    DECISION_APPROVE = "cheque.approve"
    DECISION_REJECT = "cheque.reject"
    AUDIT_VIEW = "audit.view"
    USERS_VIEW = "users.view"
    USERS_CREATE = "users.create"
    USERS_UPDATE = "users.update"
    USERS_DEACTIVATE = "users.deactivate"
    ROLES_ASSIGN = "roles.assign"
    PERMISSIONS_MANAGE = "permissions.manage"
    SYSTEM_CONFIGURE = "system.configure"


@dataclass(frozen=True)
class Principal:
    user_id: object
    username: str
    email: str
    role_names: frozenset[str]
    permissions: frozenset[str]
    password_change_required: bool
    session: UserSession | None

    @property
    def role(self) -> str:
        return next(iter(sorted(self.role_names)), "")

    def has_permission(self, permission: Permission | str) -> bool:
        key = permission.value if isinstance(permission, Permission) else permission
        return key in self.permissions


def cookie_is_secure() -> bool:
    if settings.auth_cookie_secure is not None:
        return settings.auth_cookie_secure
    return settings.environment.lower() not in {"development", "dev", "testing", "test"}


def clear_session_cookies(response: Response) -> None:
    for name in (settings.auth_session_cookie_name, "meridian_csrf"):
        response.delete_cookie(name, path="/", secure=cookie_is_secure(), httponly=name != "meridian_csrf", samesite="strict")


def set_session_cookies(response: Response, session_token: str, csrf_token: str, expires_at: datetime) -> None:
    max_age = max(0, int((expires_at - datetime.now(timezone.utc)).total_seconds()))
    response.set_cookie(
        settings.auth_session_cookie_name,
        session_token,
        max_age=max_age,
        expires=expires_at,
        path="/",
        secure=cookie_is_secure(),
        httponly=True,
        samesite="strict",
    )
    response.set_cookie(
        "meridian_csrf",
        csrf_token,
        max_age=max_age,
        expires=expires_at,
        path="/",
        secure=cookie_is_secure(),
        httponly=False,
        samesite="strict",
    )


def _unauthorized(detail: str = "Authentication is required.") -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Session"})


def get_current_principal(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Principal:
    token = request.cookies.get(settings.auth_session_cookie_name)
    if not token:
        raise _unauthorized()
    try:
        session = db.scalar(select(UserSession).where(UserSession.token_hash == token_digest(token)))
        now = datetime.now(timezone.utc)
        if not session or session.revoked_at is not None or session.expires_at <= now:
            if session and session.revoked_at is None:
                session.revoked_at = now
                db.commit()
            clear_session_cookies(response)
            raise _unauthorized("Your session has expired. Sign in again.")
        user = db.get(User, session.user_id)
        if not user or user.status != "ACTIVE":
            if session.revoked_at is None:
                session.revoked_at = now
                db.commit()
            clear_session_cookies(response)
            raise _unauthorized("This account is inactive. Contact an administrator.")

        role_names = frozenset(db.scalars(select(UserRole.role_name).where(UserRole.user_id == user.user_id)).all())
        permission_keys = frozenset(db.scalars(
            select(RolePermission.permission_key)
            .join(UserRole, RolePermission.role_name == UserRole.role_name)
            .where(UserRole.user_id == user.user_id)
        ).all())
        if not role_names:
            raise _unauthorized("This account has no active role assignment.")

        if request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            csrf_cookie = request.cookies.get("meridian_csrf", "")
            csrf_header = request.headers.get("X-CSRF-Token", "")
            import hmac
            if (not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header)
                    or not constant_time_digest_matches(csrf_cookie, session.csrf_hash)):
                raise HTTPException(status_code=403, detail="CSRF token validation failed.")

        prefix = settings.api_v1_prefix.rstrip("/")
        allowed_during_password_change = {
            f"{prefix}/auth/session", f"{prefix}/auth/change-password", f"{prefix}/auth/logout", f"{prefix}/users/me",
        }
        if user.password_change_required and request.url.path not in allowed_during_password_change:
            raise HTTPException(status_code=403, detail="PASSWORD_CHANGE_REQUIRED")

        principal = Principal(
            user_id=user.user_id,
            username=user.username,
            email=user.email,
            role_names=role_names,
            permissions=permission_keys,
            password_change_required=user.password_change_required,
            session=session,
        )
        request.state.principal = principal
        return principal
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Authentication database is unavailable.") from exc


def require_permission(permission: Permission | str):
    key = permission.value if isinstance(permission, Permission) else permission

    def _dependency(
        request: Request,
        principal: Principal = Depends(get_current_principal),
        db: Session = Depends(get_db),
    ) -> Principal:
        if key not in principal.permissions:
            db.add(AuthenticationAuditEvent(
                event_type="AUTHORIZATION_DENIED",
                result="DENIED",
                user_id=principal.user_id,
                actor_user_id=principal.user_id,
                ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent", "")[:300],
                details={"path": request.url.path, "method": request.method, "permission": key},
            ))
            try:
                db.commit()
            except SQLAlchemyError as exc:
                db.rollback()
                raise HTTPException(status_code=503, detail="Authentication database is unavailable.") from exc
            raise HTTPException(status_code=403, detail="You do not have permission to perform this action.")
        return principal

    return _dependency
