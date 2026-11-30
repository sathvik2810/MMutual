from __future__ import annotations

from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.authorization import Principal, clear_session_cookies, get_current_principal, set_session_cookies
from app.core.database import get_db
from app.models.auth import RolePermission, UserRole
from app.models.review import User
from app.schemas.auth import ActionResponse, ChangePasswordRequest, LoginRequest, SessionResponse, SessionUserResponse
from app.services.auth.auth_service import InvalidCredentials, LoginRateLimited, authenticate_user, create_session, revoke_session, update_password

router = APIRouter(prefix="/auth", tags=["authentication"])


def _session_response(user: User, principal: Principal, expires_at) -> SessionResponse:
    return SessionResponse(
        user=SessionUserResponse(
            user_id=str(user.user_id),
            username=user.username,
            email=user.email,
            roles=sorted(principal.role_names),
            permissions=sorted(principal.permissions),
            password_change_required=principal.password_change_required,
        ),
        expires_at=expires_at.astimezone(timezone.utc).isoformat(),
    )


@router.post("/login", response_model=SessionResponse)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        user = authenticate_user(db, username=body.username, password=body.password, request=request)
        token, csrf_token, expires_at = create_session(db, user=user, request=request)
        role_names = frozenset(db.scalars(select(UserRole.role_name).where(UserRole.user_id == user.user_id)).all())
        permissions = frozenset(db.scalars(
            select(RolePermission.permission_key)
            .join(UserRole, RolePermission.role_name == UserRole.role_name)
            .where(UserRole.user_id == user.user_id)
        ).all())
        principal = Principal(user.user_id, user.username, user.email, role_names, permissions, user.password_change_required, None)
        set_session_cookies(response, token, csrf_token, expires_at)
        return _session_response(user, principal, expires_at)
    except InvalidCredentials:
        raise HTTPException(status_code=401, detail="Invalid username or password.", headers={"WWW-Authenticate": "Session"}) from None
    except LoginRateLimited:
        raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again later.", headers={"Retry-After": "900"}) from None
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Authentication database is unavailable.") from exc


@router.get("/session", response_model=SessionResponse)
def get_session(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    user = db.get(User, principal.user_id)
    if not user or user.status != "ACTIVE":
        raise HTTPException(status_code=401, detail="This account is no longer active.")
    return _session_response(user, principal, principal.session.expires_at)


@router.post("/logout", response_model=ActionResponse)
def logout(
    request: Request,
    response: Response,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    revoke_session(db, session=principal.session, request=request)
    clear_session_cookies(response)
    return ActionResponse(success=True, message="You have been signed out.")


@router.post("/change-password", response_model=ActionResponse)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    user = db.get(User, principal.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication is required.")
    try:
        update_password(
            db,
            user=user,
            current_password=body.current_password,
            new_password=body.new_password,
            session=principal.session,
            request=request,
        )
    except InvalidCredentials:
        raise HTTPException(status_code=400, detail="Current password is incorrect.") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Authentication database is unavailable.") from exc
    return ActionResponse(success=True, message="Password changed successfully.")


__all__ = ["router"]
