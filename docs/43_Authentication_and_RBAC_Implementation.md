# Authentication and RBAC Implementation

This document records the implemented behavior of Meridian Cheque Operations. It supersedes earlier proposal language in `29_User_Roles_and_Access.md` and `28_Security_and_Privacy.md` wherever that language differs from the current code.

## Identity and session handling

Employee identities and role assignments are stored in PostgreSQL. There is no public registration endpoint. Passwords use Argon2id through `argon2-cffi`; plaintext credentials, session cookies, CSRF values, and hashes are excluded from authentication audit details.

`POST /api/v1/auth/login` accepts a username or email and password. A successful login sets an opaque server-managed `meridian_session` HttpOnly cookie and a separate `meridian_csrf` cookie. Only SHA-256 digests are stored for both tokens. Cookies use SameSite=Strict, Secure outside development/test, and an eight-hour default lifetime. `GET /api/v1/auth/session` and `GET /api/v1/users/me` return the current identity and effective permissions.

State-changing API calls require `X-CSRF-Token` to match both the CSRF cookie and its stored digest. The React client sends cookies with API requests; roles and user IDs are never accepted from client-controlled headers. Logout revokes the current session. Password changes and account deactivation revoke other or all active sessions. Administrators can reset another employee’s password to a temporary value; it revokes that employee’s sessions and forces a password change at next sign-in. Newly created employee accounts must change the administrator-supplied initial password on first sign-in.

Failed sign-ins are rate-limited by account and source address. Authentication successes, failures, lockouts, session revocation, password changes, employee changes, role-permission changes, and authorization denials are recorded in `auth_audit_events` without credentials or cookie values.

## Enforced permissions

| Permission | Administrator | Operator | Reviewer | Auditor | System Service |
|---|:---:|:---:|:---:|:---:|:---:|
| `cheque.upload` | — | ✓ | — | — | — |
| `cheque.process` | — | ✓ | — | — | ✓ |
| `cheque.view` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `cheque.review` | — | — | ✓ | — | — |
| `cheque.approve`, `cheque.reject` | — | — | ✓ | — | — |
| `audit.view` | ✓ | — | — | ✓ | — |
| `users.view`, `users.create`, `users.update`, `users.deactivate` | ✓ | — | — | — | — |
| `roles.assign`, `permissions.manage`, `system.configure` | ✓ | — | — | — | — |

Permissions are loaded from database role assignments on every protected request. The Administrator role cannot review or decide cheques. The Auditor role is read-only. System Service is non-interactive and cannot sign in through the employee login endpoint.

The API uses `cheque.process` for automated processing and `cheque.approve` or `cheque.reject` for manual reviewer decisions. Earlier role tables are proposals and must not be read as current API behavior where they conflict with this matrix.

## Employee administration and first Administrator

Administrators can manage employees and role permissions in the **Employee access** workspace. Backend checks remain authoritative. The API prevents removal or deactivation of the last active Administrator, self-assignment of Administrator privileges, removal of core Administrator permissions, and privileged grants that would make Auditor or System Service interactive/mutable.

Apply the database migration and interactively bootstrap the initial Administrator from `apps/backend`:

```powershell
alembic upgrade head
python scripts/bootstrap_admin.py
```

The command prompts for a username, email, and confirmed password (12–128 characters, including a letter and number). It uses no default credential or seeded account, serializes concurrent attempts, and refuses to create an additional Administrator assignment. PostgreSQL must be reachable and migrations applied before the frontend can authenticate.

## Current limits

The application provides local employee accounts and role-based permissions. Enterprise SSO/MFA, password-reset delivery, lockout administration UI, per-branch/per-cheque scopes, and noninteractive service credentials are not implemented. System Service is reserved as a non-login role; API requests use employee sessions. Production deployments require HTTPS, a protected PostgreSQL service, and deployment-specific CORS origins.
