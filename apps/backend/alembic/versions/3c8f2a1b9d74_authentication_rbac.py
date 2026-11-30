"""Add database-backed authentication, sessions and permission RBAC."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "3c8f2a1b9d74"
down_revision: Union[str, Sequence[str], None] = "f8c784d77f6b"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("cheque.upload", "Upload a cheque."), ("cheque.process", "Run automated cheque processing."),
    ("cheque.view", "View cheque records and details."), ("cheque.review", "Access and assign manual review cases."),
    ("cheque.approve", "Approve a cheque during manual review."), ("cheque.reject", "Reject a cheque during manual review."),
    ("audit.view", "View audit history."), ("users.view", "View employee accounts."),
    ("users.create", "Create employee accounts."), ("users.update", "Update employee accounts."),
    ("users.deactivate", "Deactivate employee accounts."), ("roles.assign", "Assign employee roles."),
    ("permissions.manage", "Manage role permissions."), ("system.configure", "Change system configuration."),
]

ROLES = [
    ("ADMINISTRATOR", "Administrator", "Manage employee accounts and access configuration."),
    ("OPERATOR", "Operator", "Upload cheques, initiate processing and view submitted records."),
    ("REVIEWER", "Reviewer", "Inspect review cases and submit authorized review decisions."),
    ("AUDITOR", "Auditor", "Read-only access to cheque records and audit history."),
    ("SYSTEM_SERVICE", "System Service", "Non-interactive identity for automated backend work."),
]

ROLE_PERMISSIONS = {
    "ADMINISTRATOR": ["cheque.view", "audit.view", "users.view", "users.create", "users.update", "users.deactivate", "roles.assign", "permissions.manage", "system.configure"],
    "OPERATOR": ["cheque.upload", "cheque.process", "cheque.view"],
    "REVIEWER": ["cheque.view", "cheque.review", "cheque.approve", "cheque.reject"],
    "AUDITOR": ["cheque.view", "audit.view"],
    "SYSTEM_SERVICE": ["cheque.process", "cheque.view"],
}


def upgrade() -> None:
    op.add_column("users", sa.Column("password_change_required", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.create_table(
        "auth_roles",
        sa.Column("name", sa.String(50), primary_key=True),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "auth_permissions",
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("description", sa.Text(), nullable=False),
    )
    op.create_table(
        "auth_role_permissions",
        sa.Column("role_name", sa.String(50), sa.ForeignKey("auth_roles.name", ondelete="CASCADE"), primary_key=True),
        sa.Column("permission_key", sa.String(80), sa.ForeignKey("auth_permissions.key", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "auth_user_roles",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role_name", sa.String(50), sa.ForeignKey("auth_roles.name", ondelete="RESTRICT"), primary_key=True),
        sa.Column("assigned_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_auth_user_roles_role_name", "auth_user_roles", ["role_name"])
    op.create_table(
        "auth_sessions",
        sa.Column("session_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("csrf_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_index("ix_auth_sessions_token_hash", "auth_sessions", ["token_hash"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])
    op.create_table(
        "auth_login_attempts",
        sa.Column("key_hash", sa.String(64), primary_key=True),
        sa.Column("failure_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "auth_audit_events",
        sa.Column("event_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("result", sa.String(30), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(300), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index("ix_auth_audit_events_event_type", "auth_audit_events", ["event_type"])
    op.create_index("ix_auth_audit_events_user_id", "auth_audit_events", ["user_id"])
    op.create_index("ix_auth_audit_events_occurred_at", "auth_audit_events", ["occurred_at"])

    op.bulk_insert(sa.table("auth_roles", sa.column("name", sa.String), sa.column("label", sa.String), sa.column("description", sa.Text), sa.column("is_system", sa.Boolean)),
                   [{"name": n, "label": l, "description": d, "is_system": n == "SYSTEM_SERVICE"} for n, l, d in ROLES])
    op.bulk_insert(sa.table("auth_permissions", sa.column("key", sa.String), sa.column("description", sa.Text)),
                   [{"key": k, "description": d} for k, d in PERMISSIONS])
    op.bulk_insert(sa.table("auth_role_permissions", sa.column("role_name", sa.String), sa.column("permission_key", sa.String)),
                   [{"role_name": role, "permission_key": key} for role, keys in ROLE_PERMISSIONS.items() for key in keys])

    # Preserve any pre-existing directory entries if this migration is run
    # over a database that already contains users from the original schema.
    for legacy_role in ("ADMINISTRATOR", "OPERATOR", "REVIEWER", "AUDITOR", "SYSTEM_SERVICE"):
        op.execute(sa.text("""
            INSERT INTO auth_user_roles (user_id, role_name)
            SELECT user_id, :role_name FROM users WHERE role = :role_name
            ON CONFLICT DO NOTHING
        """).bindparams(role_name=legacy_role))


def downgrade() -> None:
    op.drop_index("ix_auth_audit_events_occurred_at", table_name="auth_audit_events")
    op.drop_index("ix_auth_audit_events_user_id", table_name="auth_audit_events")
    op.drop_index("ix_auth_audit_events_event_type", table_name="auth_audit_events")
    op.drop_table("auth_audit_events")
    op.drop_table("auth_login_attempts")
    op.drop_index("ix_auth_sessions_expires_at", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_token_hash", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_user_id", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_index("ix_auth_user_roles_role_name", table_name="auth_user_roles")
    op.drop_table("auth_user_roles")
    op.drop_table("auth_role_permissions")
    op.drop_table("auth_permissions")
    op.drop_table("auth_roles")
    op.drop_column("users", "password_change_required")
