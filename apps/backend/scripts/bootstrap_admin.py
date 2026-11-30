"""Interactively create the first Administrator after database migrations."""
from __future__ import annotations

import getpass
import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models.auth import AuthenticationAuditEvent, Role, UserRole
from app.models.review import User
from app.services.auth.auth_service import make_password_hash


def main() -> int:
    print("Meridian first Administrator setup")
    print("Run database migrations before continuing. Credentials are entered interactively and are not echoed.")
    username = input("Username: ").strip().casefold()
    email = input("Email: ").strip().casefold()
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,100}", username):
        print("Username must be 3-100 characters: letters, numbers, dot, underscore or hyphen.", file=sys.stderr)
        return 2
    if email.count("@") != 1 or "." not in email.split("@", 1)[1]:
        print("Enter a valid email address.", file=sys.stderr)
        return 2
    password = getpass.getpass("Administrator password (12-128 characters): ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("Passwords do not match.", file=sys.stderr)
        return 2
    try:
        password_hash = make_password_hash(password)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    with SessionLocal() as db:
        # Serialize concurrent bootstrap attempts; the guard is transaction scoped.
        db.execute(select(func.pg_advisory_xact_lock(831942771)))
        if not db.get(Role, "ADMINISTRATOR"):
            print("RBAC tables are missing. Run `alembic upgrade head` first.", file=sys.stderr)
            return 3
        existing = db.scalar(
            select(User.user_id).join(UserRole, User.user_id == UserRole.user_id)
            .where(UserRole.role_name == "ADMINISTRATOR").limit(1)
        )
        if existing:
            print("An Administrator assignment already exists. Bootstrap is allowed only once.", file=sys.stderr)
            return 4
        user = User(
            user_id=uuid.uuid4(), username=username, email=email, password_hash=password_hash,
            role="ADMINISTRATOR", status="ACTIVE", password_change_required=False,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.user_id, role_name="ADMINISTRATOR"))
        db.add(AuthenticationAuditEvent(
            event_type="ADMINISTRATOR_BOOTSTRAPPED", result="SUCCESS", user_id=user.user_id,
            actor_user_id=user.user_id, details={"method": "interactive_cli"},
        ))
        db.commit()
    print(f"Administrator account {username!r} created. Store the credential in your approved password manager.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
