from __future__ import annotations

from fastapi import Request
from sqlalchemy.orm import Session

from app.models.auth import AuthenticationAuditEvent


def record_auth_event(
    db: Session,
    *,
    event_type: str,
    result: str,
    request: Request | None = None,
    user_id=None,
    actor_user_id=None,
    details: dict | None = None,
) -> None:
    # Callers pass only allow-listed metadata. Credentials, raw request
    # bodies, session cookies, CSRF values and password hashes are excluded.
    request_client = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent", "")[:300] if request else None
    db.add(AuthenticationAuditEvent(
        event_type=event_type,
        result=result,
        user_id=user_id,
        actor_user_id=actor_user_id,
        ip_address=request_client,
        user_agent=user_agent,
        details=details,
    ))
