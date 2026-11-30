from __future__ import annotations

from pydantic import BaseModel


class CurrentUserResponse(BaseModel):
    """docs/26_API_Specification.md S31 (GET /users/me).

    Legacy profile schema. Active routes use the database-backed
    SessionUserResponse from schemas.auth instead."""

    user_id: str
    username: str
    role: str
    status: str
