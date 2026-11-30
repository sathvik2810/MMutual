from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.authorization import Principal, get_current_principal
from app.core.database import get_db
from app.models.auth import RolePermission, UserRole
from app.models.review import User
from app.schemas.auth import SessionUserResponse

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=SessionUserResponse)
def get_current_user(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    user = db.get(User, principal.user_id)
    if not user or user.status != "ACTIVE":
        raise HTTPException(status_code=401, detail="Authentication is required.")
    roles = sorted(db.scalars(select(UserRole.role_name).where(UserRole.user_id == user.user_id)).all())
    permissions = sorted(db.scalars(
        select(RolePermission.permission_key)
        .join(UserRole, RolePermission.role_name == UserRole.role_name)
        .where(UserRole.user_id == user.user_id)
    ).all())
    return SessionUserResponse(
        user_id=str(user.user_id),
        username=user.username,
        email=user.email,
        roles=roles,
        permissions=permissions,
        password_change_required=user.password_change_required,
        status=user.status,
    )
