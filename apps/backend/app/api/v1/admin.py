from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.authorization import Permission, Principal, require_permission
from app.core.database import get_db
from app.models.auth import AuthenticationAuditEvent, Permission as PermissionRow, Role, RolePermission, UserRole, UserSession
from app.models.review import User
from app.schemas.auth import (
    EmployeeCreateRequest, EmployeeListResponse, EmployeePasswordResetRequest, EmployeeResponse, EmployeeUpdateRequest,
    RoleListResponse, RolePermissionUpdateRequest, RoleResponse,
)
from app.services.auth.auth_service import make_password_hash
from app.services.auth.audit import record_auth_event

router = APIRouter(prefix="/admin", tags=["administration"])
_EMPLOYEE_ROLES = {"ADMINISTRATOR", "OPERATOR", "REVIEWER", "AUDITOR"}
_PROTECTED_ADMIN_PERMISSIONS = {"cheque.review", "cheque.approve", "cheque.reject"}
_REQUIRED_ADMIN_PERMISSIONS = {"users.view", "users.create", "users.update", "users.deactivate", "roles.assign", "permissions.manage"}
_REVIEW_PERMISSIONS = {"cheque.review", "cheque.approve", "cheque.reject"}
_ADMIN_PERMISSIONS = {"users.view", "users.create", "users.update", "users.deactivate", "roles.assign", "permissions.manage", "system.configure"}
_MUTATING_PERMISSIONS = {
    "cheque.upload", "cheque.process", "cheque.review", "cheque.approve", "cheque.reject",
    "users.create", "users.update", "users.deactivate", "roles.assign", "permissions.manage", "system.configure",
}


def _role_names(db: Session, user_id: uuid.UUID) -> list[str]:
    return sorted(db.scalars(select(UserRole.role_name).where(UserRole.user_id == user_id)).all())


def _employee_response(db: Session, user: User) -> EmployeeResponse:
    return EmployeeResponse(
        user_id=str(user.user_id), username=user.username, email=user.email, status=user.status,
        roles=_role_names(db, user.user_id), password_change_required=user.password_change_required,
        created_at=user.created_at.isoformat(),
    )


def _require_roles(db: Session, roles: list[str], *, employee_only: bool = True) -> list[str]:
    if len(set(roles)) != len(roles) or not roles:
        raise HTTPException(status_code=422, detail="At least one unique role is required.")
    allowed = _EMPLOYEE_ROLES if employee_only else _EMPLOYEE_ROLES | {"SYSTEM_SERVICE"}
    unknown = set(roles) - allowed
    if unknown:
        raise HTTPException(status_code=422, detail="One or more roles cannot be assigned to employee accounts.")
    known = set(db.scalars(select(Role.name).where(Role.name.in_(roles))).all())
    if known != set(roles):
        raise HTTPException(status_code=422, detail="One or more selected roles do not exist.")
    return roles


def _assert_not_last_admin(db: Session, user: User, roles: list[str]) -> None:
    # Serialize last-admin checks so concurrent updates cannot remove the
    # final Administrator in two transactions that both observed the same row.
    db.scalar(select(Role).where(Role.name == "ADMINISTRATOR").with_for_update())
    old_roles = set(_role_names(db, user.user_id))
    if user.status == "ACTIVE" and "ADMINISTRATOR" in old_roles and "ADMINISTRATOR" not in roles:
        other_admins = db.scalar(
            select(func.count(UserRole.user_id))
            .join(User, UserRole.user_id == User.user_id)
            .where(UserRole.role_name == "ADMINISTRATOR", User.status == "ACTIVE", User.user_id != user.user_id)
        ) or 0
        if not other_admins:
            raise HTTPException(status_code=409, detail="At least one active Administrator must remain.")


def _revoke_user_sessions(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        UserSession.__table__.update()
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=func.now())
    )


@router.get("/users", response_model=EmployeeListResponse)
def list_users(
    principal: Principal = Depends(require_permission(Permission.USERS_VIEW)),
    db: Session = Depends(get_db),
):
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return EmployeeListResponse(users=[_employee_response(db, user) for user in users])


@router.post("/users", status_code=201, response_model=EmployeeResponse)
def create_user(
    body: EmployeeCreateRequest,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_CREATE)),
    db: Session = Depends(get_db),
):
    if not principal.has_permission(Permission.ROLES_ASSIGN):
        raise HTTPException(status_code=403, detail="Role assignment permission is required.")
    roles = _require_roles(db, body.roles)
    try:
        user = User(
            user_id=uuid.uuid4(), username=body.username.strip().casefold(), email=body.email,
            password_hash=make_password_hash(body.initial_password),
            role=roles[0], status="ACTIVE", password_change_required=True,
        )
        db.add(user)
        db.flush()
        for role_name in roles:
            db.add(UserRole(user_id=user.user_id, role_name=role_name, assigned_by=principal.user_id))
        record_auth_event(db, event_type="EMPLOYEE_CREATED", result="SUCCESS", request=request,
                          user_id=user.user_id, actor_user_id=principal.user_id, details={"roles": roles})
        db.commit()
        db.refresh(user)
        return _employee_response(db, user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username or email is already in use.") from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Authentication database is unavailable.") from exc


@router.patch("/users/{user_id}", response_model=EmployeeResponse)
def update_user(
    user_id: uuid.UUID,
    body: EmployeeUpdateRequest,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_UPDATE)),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Employee account not found.")
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one account field to update.")
    roles = changes.pop("roles", None)
    if roles is not None:
        if not principal.has_permission(Permission.ROLES_ASSIGN):
            raise HTTPException(status_code=403, detail="Role assignment permission is required.")
        roles = _require_roles(db, roles)
        if user.user_id == principal.user_id and "ADMINISTRATOR" in roles:
            raise HTTPException(status_code=403, detail="Administrators cannot assign Administrator privileges to themselves.")
        _assert_not_last_admin(db, user, roles)
    for field in ("username", "email"):
        if field in changes and changes[field] is not None:
            setattr(user, field, changes[field].strip().casefold() if field == "username" else changes[field])
    user.updated_at = func.now()
    try:
        if roles is not None:
            db.execute(delete(UserRole).where(UserRole.user_id == user.user_id))
            for role_name in roles:
                db.add(UserRole(user_id=user.user_id, role_name=role_name, assigned_by=principal.user_id))
            user.role = roles[0]
            _revoke_user_sessions(db, user.user_id)
        record_auth_event(db, event_type="EMPLOYEE_UPDATED", result="SUCCESS", request=request,
                          user_id=user.user_id, actor_user_id=principal.user_id,
                          details={"fields": sorted(changes), "roles_changed": roles is not None})
        db.commit()
        db.refresh(user)
        return _employee_response(db, user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username or email is already in use.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Authentication database is unavailable.") from exc


@router.post("/users/{user_id}/deactivate", response_model=EmployeeResponse)
def deactivate_user(
    user_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_DEACTIVATE)),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Employee account not found.")
    if user.user_id == principal.user_id:
        raise HTTPException(status_code=409, detail="Administrators cannot deactivate their own account.")
    _assert_not_last_admin(db, user, [])
    user.status = "INACTIVE"
    user.updated_at = func.now()
    _revoke_user_sessions(db, user.user_id)
    record_auth_event(db, event_type="EMPLOYEE_DEACTIVATED", result="SUCCESS", request=request,
                      user_id=user.user_id, actor_user_id=principal.user_id)
    db.commit()
    db.refresh(user)
    return _employee_response(db, user)


@router.post("/users/{user_id}/activate", response_model=EmployeeResponse)
def activate_user(
    user_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_UPDATE)),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Employee account not found.")
    user.status = "ACTIVE"
    user.updated_at = func.now()
    record_auth_event(db, event_type="EMPLOYEE_ACTIVATED", result="SUCCESS", request=request,
                      user_id=user.user_id, actor_user_id=principal.user_id)
    db.commit()
    db.refresh(user)
    return _employee_response(db, user)


@router.post("/users/{user_id}/reset-password")
def reset_employee_password(
    user_id: uuid.UUID,
    body: EmployeePasswordResetRequest,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_UPDATE)),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Employee account not found.")
    if user.user_id == principal.user_id:
        raise HTTPException(status_code=409, detail="Use the password-change flow to update your own password.")
    try:
        user.password_hash = make_password_hash(body.initial_password)
        user.password_change_required = True
        user.updated_at = func.now()
        _revoke_user_sessions(db, user.user_id)
        record_auth_event(db, event_type="EMPLOYEE_PASSWORD_RESET", result="SUCCESS", request=request,
                          user_id=user.user_id, actor_user_id=principal.user_id)
        db.commit()
        return {"success": True, "message": "Password reset. The employee must set a new password at next sign-in."}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Authentication database is unavailable.") from exc


@router.get("/roles", response_model=RoleListResponse)
def list_roles(
    principal: Principal = Depends(require_permission(Permission.USERS_VIEW)),
    db: Session = Depends(get_db),
):
    roles = db.scalars(select(Role).order_by(Role.name)).all()
    result = []
    for role in roles:
        permissions = db.scalars(select(RolePermission.permission_key).where(RolePermission.role_name == role.name)).all()
        result.append(RoleResponse(name=role.name, label=role.label, description=role.description, permissions=sorted(permissions)))
    return RoleListResponse(roles=result)


@router.put("/roles/{role_name}/permissions", response_model=RoleResponse)
def update_role_permissions(
    role_name: str,
    body: RolePermissionUpdateRequest,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.PERMISSIONS_MANAGE)),
    db: Session = Depends(get_db),
):
    role = db.get(Role, role_name)
    if not role:
        raise HTTPException(status_code=404, detail="Role not found.")
    permissions = set(body.permissions)
    known = set(db.scalars(select(PermissionRow.key).where(PermissionRow.key.in_(permissions))).all()) if permissions else set()
    if known != permissions:
        raise HTTPException(status_code=422, detail="One or more permissions do not exist.")
    if role_name == "ADMINISTRATOR" and permissions & _PROTECTED_ADMIN_PERMISSIONS:
        raise HTTPException(status_code=409, detail="Administrator cannot be granted review or approval permissions.")
    if role_name == "ADMINISTRATOR" and not _REQUIRED_ADMIN_PERMISSIONS.issubset(permissions):
        raise HTTPException(status_code=409, detail="Administrator must retain core account and access-management permissions.")
    if role_name != "REVIEWER" and permissions & _REVIEW_PERMISSIONS:
        raise HTTPException(status_code=409, detail="Review and manual decision permissions are reserved for the Reviewer role.")
    if role_name != "ADMINISTRATOR" and permissions & _ADMIN_PERMISSIONS:
        raise HTTPException(status_code=409, detail="Employee administration permissions are reserved for the Administrator role.")
    if role_name == "AUDITOR" and permissions & _MUTATING_PERMISSIONS:
        raise HTTPException(status_code=409, detail="Auditor must remain read-only.")
    if role_name == "SYSTEM_SERVICE" and permissions & (_MUTATING_PERMISSIONS - {"cheque.process"}):
        raise HTTPException(status_code=409, detail="System Service cannot receive interactive employee permissions.")
    db.execute(delete(RolePermission).where(RolePermission.role_name == role_name))
    db.add_all([RolePermission(role_name=role_name, permission_key=key) for key in sorted(permissions)])
    record_auth_event(db, event_type="ROLE_PERMISSIONS_UPDATED", result="SUCCESS", request=request,
                      actor_user_id=principal.user_id, details={"role": role_name, "permissions": sorted(permissions)})
    db.commit()
    return RoleResponse(name=role.name, label=role.label, description=role.description, permissions=sorted(permissions))
