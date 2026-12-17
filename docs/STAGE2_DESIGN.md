# Stage 2 design: authentication, roles, permissions, audit log

## Decisions

| Topic | Choice | Reason |
|---|---|---|
| Password hashing | argon2id (`argon2-cffi`, already installed) | Current OWASP recommendation |
| Sessions | Server-side `sessions` table; the cookie holds a random 32-byte token, and the database stores only its SHA-256 | Revocable (logout, disable user, password change); a stolen database does not expose live tokens |
| Cookie | `veritos_session`, HttpOnly, SameSite=Lax, Path=/, Secure when `COOKIE_SECURE=true` (on for production) | Not readable by JavaScript |
| CSRF | Double-submit token: a readable `veritos_csrf` cookie must equal the `X-CSRF-Token` header on POST, PATCH, PUT and DELETE | Blocks cross-site form posts even if SameSite is relaxed |
| Session life | 12 h idle timeout, 7 days absolute; `last_seen_at` refreshed at most once a minute | Limits exposure |
| Brute force | 5 failed logins lock the account for 15 min; also at most 20 attempts per IP per 15 min, kept in memory | `ponytail:` in-memory per process; move to a database table if we run more than one API process |
| Password policy | 12+ characters, not equal to the email, not in a short common-password list | NIST 800-63B style: length over complexity rules |
| First admin | `python scripts/create_admin.py`: asks for email and name, and reads the password with `getpass` | No password in code, chat or shell history |
| New users | Admin creates a user and gets a **one-time temporary password** (shown once); the user must change it on first login | No email service needed yet |
| Errors | Login failure always returns "Email or password is incorrect" | No account enumeration |

## Roles and permissions (code, one table)

| Permission | Admin | Manager | Sales | Viewer |
|---|:-:|:-:|:-:|:-:|
| leads.read | ✓ | ✓ | ✓ | ✓ |
| leads.write | ✓ | ✓ | ✓ | |
| leads.assign | ✓ | ✓ | | |
| emails.approve_send | ✓ | ✓ | | |
| import.read | ✓ | ✓ | | |
| audit.read | ✓ | ✓ | | |
| users.manage | ✓ | | | |
| settings.manage | ✓ | | | |

Stage 2 enforces `import.read`, `audit.read` and `users.manage`. The rest are defined now for later stages.
Guards: an admin cannot demote or disable themselves, and the last active admin cannot be removed.

## Tables (migration 0002)

- `users`: id, email (unique, lower-case), name, password_hash, role, is_active, must_change_password, failed_logins, locked_until, last_login_at, created_at, updated_at
- `sessions`: id, user_id, token_sha256 (unique), csrf_token, created_at, last_seen_at, expires_at, revoked_at, ip, user_agent
- `audit_log`: id, at, user_id (null for anonymous), action, entity_type, entity_id, before_json, after_json, ip, user_agent, request_id. **Append-only**: triggers block UPDATE and DELETE, as for `imported_leads`.

## Audited actions

`auth.login_success`, `auth.login_failed` (with email tried, no password), `auth.locked`, `auth.logout`, `auth.password_changed`, `user.created`, `user.updated` (with before/after role and active flag, never hashes), `user.password_reset`, `session.revoked`, `permission.denied`. Audit writes happen in the same transaction as the change they record.

## API

| Method and path | Permission | Notes |
|---|---|---|
| POST /api/auth/login | public | Sets cookies; returns the user and `must_change_password` |
| POST /api/auth/logout | logged in | Revokes the session |
| GET /api/auth/me | logged in | User, role, permissions |
| POST /api/auth/change-password | logged in | Current and new password; revokes the user's other sessions |
| GET /api/users | users.manage | |
| POST /api/users | users.manage | Returns the temporary password once |
| PATCH /api/users/{id} | users.manage | name, role, is_active (guards above); disabling revokes sessions |
| POST /api/users/{id}/reset-password | users.manage | New temporary password, sessions revoked |
| GET /api/audit | audit.read | Filters: action, user_id, entity_type, from, to; paginated, newest first |
| GET /api/import/report | import.read | Was public in Stage 1; now protected |
| GET /api/health | public | Unchanged |

## Front end

Login page; forced change-password screen; app shell with grouped side navigation shown by permission, and an account menu (change password, log out); Users page (table, create user with a one-time password dialog, edit role or active flag); Audit log page (filterable, paginated table with before/after detail). All screens use Astryx and pass `astryx doctor`.

## Tests

Hashing and policy; login success and failure, same error text, lockout and unlock; IP limit; session expiry, idle timeout and revocation; CSRF rejected without the header; each role against each endpoint (matrix); last-admin and self-demotion guards; audit row written for every action and no secret in any audit row; audit_log is append-only; Stage 1 data unchanged (row checksums).

## Architect review: accepted changes (all 19 points)

High
1. Failure events (`auth.login_failed`, `auth.locked`, `permission.denied`) and the failed-login counter commit in their own short transaction before the error is raised, so a rollback cannot erase them. State changes still write audit in the same transaction.
2. `must_change_password` is enforced by the server: every endpoint except `/auth/me`, `/auth/change-password` and `/auth/logout` returns 403 `password_change_required`.
3. The last-admin guard locks the admin rows (`SELECT ... FOR UPDATE`) before counting. The failed-login counter uses an atomic `UPDATE ... SET failed_logins = failed_logins + 1`.

Medium
4. Login always creates a new session and revokes any session cookie sent with it. Password change and admin reset revoke all of that user's sessions; password change then issues a new one.
5. CSRF is synchronizer-token based: `csrf_token` is returned in the `/login` and `/me` bodies, kept in memory by the front end, sent as `X-CSRF-Token` and compared with the session row using `hmac.compare_digest`. There is no CSRF cookie. Unsafe requests with an `Origin` outside `ALLOWED_ORIGINS` are rejected, which covers `/login` too. Logout needs CSRF. No GET changes state.
6. `Secure` defaults to on and needs `COOKIE_SECURE=false` explicitly in dev. `Max-Age` equals the 7-day limit. Logout deletes the cookie with the same attributes. No CORS middleware: the dev proxy keeps everything same-origin.
7. Unknown, disabled and locked accounts still run argon2 against a dummy hash and get the same answer. A locked account rejects even the correct password. Email is `strip().lower()`. Passwords are capped at 256 characters. The hash is upgraded via `check_needs_rehash`.
8. Attempts made while an account is locked don't extend the lock. Admins can unlock a user (PATCH `unlock`, audited), and `create_admin.py --unlock EMAIL` is the CLI fallback.
9. IP limits use only `request.client.host`, never X-Forwarded-For parsed by hand, count failures only, and prune old entries. Production runs uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy>`.
10. A session is valid when it is not revoked, now < `expires_at` (7 days) and now - `last_seen_at` < 12 h, all in naive UTC. Validation happens before `last_seen_at` is refreshed. The user row is joined on every request: disabled means rejected, and the role is read live. Expired sessions are cleaned up at login.
11. Two database users. The owner (`MIGRATION_DATABASE_URL`) is only for Alembic, imports and backups. The app user `veritos_app` has SELECT, INSERT, UPDATE and DELETE only, and just SELECT and INSERT on `audit_log` and `imported_leads`. It has no TRIGGER, ALTER or DROP rights.
12. Audit before/after data comes from an allowlist (id, email, name, role, is_active, must_change_password, locked_until). Passwords, hashes, tokens, CSRF values, cookies and request bodies are never logged. A failed-login email is truncated to 254 characters, or recorded as `(not an email)`. `request_id` is a server-side uuid4.
13. Temporary passwords come from `secrets.token_urlsafe(12)`, are returned once with `Cache-Control: no-store`, and are never logged. A wrong current password on password change counts as a failed login. A new password cannot equal the current one.

Low
14. Only authenticated 403s are audited, not 401s.
15. A middleware sets nosniff, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, and `Cache-Control: no-store` on `/api`.
16. Public `/api/health` returns only `{"status":"ok"}`. Details move to `/api/health/details` (logged in). OpenAPI docs are on only when `DEV_MODE=true`.
17. `create_admin.py` applies the password policy, refuses if an active admin exists unless `--force`, and writes an audit row marked `cli`.
18. The `session.revoked` action is dropped.
19. Email cannot be changed via PATCH. Uniqueness is backed by the database's unique index on the lower-cased email.

Not adopted: temporary password expiry (optional; revisit later). `__Host-` cookie prefix: at deployment.
