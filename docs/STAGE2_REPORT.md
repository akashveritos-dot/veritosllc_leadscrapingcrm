# Stage 2 report: authentication, roles, permissions, audit log

Date: 18 Dec 2026. Branch `stage-2-auth`, **not merged into main**. Status: **complete, awaiting review**.
Design and the 19 accepted architect-review changes: [STAGE2_DESIGN.md](STAGE2_DESIGN.md).

## What was built

**Sign-in and sessions**
- Passwords hashed with argon2id. Rules: at least 12 characters, not the email, not a common password, not the same as the current one.
- Server-side sessions. The browser gets a random token in a cookie that is HttpOnly, SameSite=Lax and Secure. The database stores only the token's SHA-256.
- Sessions end after 12 hours idle or 7 days in total. Logging out, changing the password, resetting it or disabling the account ends that user's sessions immediately.
- Every change request needs a per-session CSRF token and an allowed Origin.
- After 5 wrong passwords the account locks for 15 minutes; further tries don't extend the lock. Each IP address is limited to 20 failed sign-ins per 15 minutes.
- Unknown accounts, wrong passwords and disabled accounts all get the same error and similar timing.
- A temporary password must be changed before anything else works. The server enforces this, not the screen.

**Roles** (checked on the server for every request; the menu only hides links):

| Permission | Admin | Manager | Sales | Viewer |
|---|---|---|---|---|
| Read leads | yes | yes | yes | yes |
| Edit leads (Stage 3) | yes | yes | yes | no |
| Assign leads, approve email sending, see import report, read audit log | yes | yes | no | no |
| Manage users and settings | yes | no | no | no |

- Admins can't demote or disable themselves, and the last active admin can't be removed. This holds even if two admins act at the same moment, because the check uses row locks.

**Audit log**
- Records sign-ins (success and failure), lockouts, logouts, password changes and resets, user creation, every user change (before and after), and refused requests.
- Only a fixed list of fields is stored: never passwords, password hashes or tokens.
- A failed sign-in records the email only when it belongs to a real account; otherwise it records "(no matching account)". If someone types their password into the email box, it is never stored.
- Database triggers refuse any change or deletion. The app's database account can only read and add rows.

**Database account**
- The CRM runs as its own MariaDB user, `veritos_app`, never root.
- Root (`MIGRATION_DATABASE_URL`) is used only for migrations, the import and backups.

| Table | App's rights |
|---|---|
| users, sessions | read, add, change, delete |
| audit_log | read, add |
| Stage 1 tables: imported_leads, import_runs, sources, companies, contacts, discoveries, field_provenance, leads, emails | **read only** |
| alembic_version | read only |

**Commands**
- `python backend/scripts/create_admin.py` creates the first admin. The password is typed at a hidden prompt and never shown or stored in plain text. `--unlock EMAIL` clears a lockout.
- `python backend/scripts/create_db_app_user.py` sets the app account's rights. Re-run it after every migration that adds tables. `--rotate` sets a new password, which is written only to `.env`.

**Screens** (Astryx and StyleX; `astryx doctor` reports 0 failures)
- Sign in, change password, users (create, change role, disable, unlock, reset password), audit log (filters, detail view), and the import report.
- Phones get a list layout instead of tables.

## Database changes

- **Migration `0002`** adds three tables:
  - `users`
  - `sessions`
  - `audit_log`, with triggers `audit_log_no_update` and `audit_log_no_delete`
- **Stage 1 tables are unchanged.** Checksums after Stage 2:

| Table | Checksum |
|---|---|
| imported_leads | 1776420195 |
| companies | 1915118166 |
| leads | 3122433885 |
| emails | 3312845692 |
| contacts | 1569594400 |
| crm_veritosllc_leads.florida_leads (source) | 886054183 |

- A backup was taken before the migration: `backups/20261218-014601_before-stage2_veritos_crm.sql`.

## Test results (18 Dec 2026)

| Suite | Result |
|---|---|
| Backend (pytest, separate `veritos_crm_test` database) | **43 passed** (also 3 consecutive runs earlier) |
| Frontend unit (vitest) | **14 passed** |
| Browser end to end (Playwright: desktop 1440×900 and Pixel 7 phone, real API and test DB) | **8 passed** |
| TypeScript check, production build | pass |
| `astryx doctor --built src` | 26 pass, 0 fail, 1 warning (`cli-on-path`, harmless) |

**What the backend tests prove, through real HTTP requests:**
- **Sign-in:** login and logout; same error for wrong, unknown and disabled; similar timing; cookie flags; token stored only as a hash; no reuse of an old session.
- **Lockout:** lockout and its 15-minute limit; IP limit; admin unlock.
- **Sessions:** idle expiry, absolute expiry and revocation; disabling an account or changing a role takes effect immediately.
- **Requests and passwords:** CSRF and Origin required; forced password change; password rules.
- **Roles:** the full role matrix for all 4 roles and signed-out callers, 403 or 401 on every restricted endpoint; refused requests are audited.
- **Admin protection:** self-demotion, the last admin, and two admins demoting each other at once.
- **Audit log:** before and after values; no secrets stored; triggers refuse changes and deletions.
- **Database account, on the real database:** `veritos_app` is refused for UPDATE, DELETE and INSERT on every Stage 1 table, for changing the audit log, and for TRUNCATE, DROP, ALTER and reading the source database. It can still read the 1,633 leads.

**Secrets check:**
- All files going into git were scanned against the real passwords in `.env`, and for password hashes: none found.
- Server logs: no passwords, session cookies or secrets.
- `.env` and `backups/` are git-ignored.
- The temporary-password screenshot has the value blanked.

## Security review

1. **Architect review before coding:** 19 issues, all fixed. The list is in STAGE2_DESIGN.md.
2. **Security review of the branch:** no exploitable vulnerabilities. Three hardening notes, all fixed in this commit:
   - The admin script now writes audit data with `json.dumps`.
   - Failed sign-ins never store the typed email text.
   - The app's database account is read-only on all Stage 1 tables, tested at database level.
3. **Second security review** after the fixes: see the delivery message for its result.

## Screenshots

Each screen is in `docs/screenshots/` in a `-desktop` and a `-phone` version:

| Screen | File name prefix |
|---|---|
| Sign in | `stage2-login` |
| Users | `stage2-users` |
| New user's temporary password (value blanked) | `stage2-temp-password-dialog` |
| Audit log | `stage2-audit` |
| Audit log entry detail | `stage2-audit-detail` |
| Sales user opening an admin page | `stage2-no-access` |

## Known limitations

- **IP limit is in memory.** It resets when the server restarts and works for one server process only. Move it to the database or Redis if the CRM runs on several servers.
- **No HTTPS locally.** On this PC, `COOKIE_SECURE=false` allows plain http://localhost. A server deployment must use HTTPS with `COOKIE_SECURE=true`.
- **No email-based password reset.** An admin resets a password and shares the temporary one privately. Self-service reset needs an email sender, which comes in Stage 7.
- **No two-factor login yet.** It can be added later.
- **Root has no password.** The MariaDB root account has no password, as set up before this project. Give it one before anyone else uses this machine or the database port.
- **No admin yet.** The real `veritos_crm` database has no users. Run `create_admin.py` yourself to create the first admin.

## Run it

```
cd backend;  python -m uvicorn app.main:app --port 8000
cd frontend; npx vite                      # http://localhost:5173
cd backend;  python -m pytest tests -q     # backend tests (test DB only)
cd frontend; npx vitest run; npx playwright test
```
