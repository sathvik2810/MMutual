from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class SessionUserResponse(BaseModel):
    user_id: str
    username: str
    email: str
    roles: list[str]
    permissions: list[str]
    password_change_required: bool
    status: str = "ACTIVE"


class SessionResponse(BaseModel):
    user: SessionUserResponse
    expires_at: str


class ActionResponse(BaseModel):
    success: bool
    message: str


class EmployeeCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9._-]+$")
    email: str = Field(min_length=5, max_length=255)
    initial_password: str = Field(min_length=12, max_length=128)
    roles: list[str] = Field(min_length=1, max_length=5)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().casefold()
        if value.count("@") != 1 or "." not in value.split("@", 1)[1]:
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("roles")
    @classmethod
    def unique_roles(cls, value: list[str]) -> list[str]:
        if not value or len(set(value)) != len(value):
            raise ValueError("Select one or more unique roles.")
        return value


class EmployeeUpdateRequest(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=100, pattern=r"^[A-Za-z0-9._-]+$")
    email: str | None = Field(default=None, min_length=5, max_length=255)
    roles: list[str] | None = Field(default=None, min_length=1, max_length=5)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().casefold()
        if value.count("@") != 1 or "." not in value.split("@", 1)[1]:
            raise ValueError("Enter a valid email address.")
        return value


class EmployeePasswordResetRequest(BaseModel):
    initial_password: str = Field(min_length=12, max_length=128)


class EmployeeResponse(BaseModel):
    user_id: str
    username: str
    email: str
    status: str
    roles: list[str]
    password_change_required: bool
    created_at: str


class EmployeeListResponse(BaseModel):
    users: list[EmployeeResponse]


class RoleResponse(BaseModel):
    name: str
    label: str
    description: str
    permissions: list[str]


class RoleListResponse(BaseModel):
    roles: list[RoleResponse]


class RolePermissionUpdateRequest(BaseModel):
    permissions: list[str]
