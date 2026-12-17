# Veritos CRM: Architecture and Development Plan

Status: **draft for review**. Nothing is built yet. Implementation starts after approval.

## 1. Goals and ground rules

- One integrated product: lead generation, research agents, MySQL backend, AI scoring, pipeline, AI email drafting, Gmail, Google Sheets sync, analytics, roles and audit, plus a polished front end.
- Starting data is the verified lead set: the 1,633 rows in `crm_veritosllc_leads.florida_leads`. The CRM **reads** it once at import and never writes to it. The Google Sheet, `leads/` scripts and backups stay untouched.
- Nothing is sent without explicit approval by a permitted user. Verifying an email address and sending an email are separate steps.
- Every fact keeps its source and status (verified, public, estimated, AI-inferred, missing, outdated). Time precision is stored with each timestamp, so batch times are never shown as exact per-company times.
- Research respects robots.txt, site terms and rate limits. No CAPTCHA bypass. **No scraping of personal LinkedIn profiles.** Social links are only the ones a company lists on its own website.

## 2. Technology choices

| Layer | Choice | Why |
|---|---|---|
| Database | Existing MariaDB 10.4 at `127.0.0.1:3309`, **new database `veritos_crm`** | Already running; a separate database keeps the verified dataset safe |
| Backend API | Python 3.11, FastAPI, SQLAlchemy 2, Alembic migrations, PyMySQL | The research code is already Python and can be ported, not rewritten |
| Background work | Jobs stored in a database table and run by a worker process (`python -m app.worker`) | Pause, cancel, retry and progress tracking with no extra servers (no Redis) |
| AI providers | Adapters for Anthropic Claude (default), OpenAI, Google Gemini and local Ollama | Keys are entered in Settings and stored encrypted; the model can be chosen per task |
| Agents | A tool-calling loop. Every step (thought, tool call, result) is saved to `agent_steps` | The Command Center can stream, pause and cancel runs, and every result has evidence behind it |
| Front end | React 19, TypeScript, Vite, **Astryx** (`@astryxdesign/core` 0.7.28, theme-neutral), **StyleX** 0.19, TanStack Query, React Router | As the spec asks. Astryx provides AppShell, SideNav, Table, Chat, CommandPalette, Drawer and DateRangeInput |
| Charts | A small charting library, picked in Phase 8 | Astryx has no chart components |
| Auth | Email and password (argon2 hashes), session cookie (httpOnly), roles: Admin, Manager, Sales, Viewer | Simple and secure for a small team; single sign-on can come later |
| Google | One Google Cloud OAuth client for Gmail and Sheets | Official APIs only |
| Tests | pytest on a separate test database (`veritos_crm_test`), Vitest for the UI, one Playwright smoke test per phase | Each phase is tested before the next starts |

Risk: Astryx is pre-1.0 (0.7.x), so its API may change. We pin exact versions and run `astryx doctor` in CI.

## 3. Folder structure

```
veritos-crm/
  backend/
    app/
      main.py            FastAPI app, routers
      config.py          settings from .env
      db.py              engine, session
      models/            SQLAlchemy tables (one file per area)
      api/               routers: auth, leads, companies, contacts, pipeline,
                         activities, emails, agents, providers, sheets,
                         analytics, admin
      services/          business logic: scoring, dedupe, provenance,
                         email_quality, suppression, sheets_sync, gmail
      agents/            runtime.py (loop, pause/cancel), tools/ (dot, osm,
                         sunbiz, website, social_links, score, draft_email)
      ai/                providers/ (anthropic, openai, gemini, ollama), usage.py
      worker.py          job runner
    migrations/          Alembic
    scripts/import_verified_leads.py   one-time read-only import
    tests/
  frontend/
    src/
      app/               AppShell, routes, auth guard
      theme/             StyleX tokens (spacing, type, color, radius)
      features/          leads, companies, pipeline, outreach, command-center,
                         analytics, admin (each: pages, components, api hooks)
      lib/               api client, formatters (timezone-aware)
    tests/
  docs/                  this plan, API notes, runbooks
  .env.example           no real keys committed
```

## 4. Database schema (main tables)

All times are stored in UTC as `DATETIME(6)`, returned by the API as ISO 8601 with `Z`, and shown in the user's time zone with its label. MariaDB 10.4 has no time-zone-aware column type, so "always UTC" is enforced in the code and covered by tests.

**People and security**
- `users`: id, name, email, password_hash, role (admin, manager, sales, viewer), timezone, active, created_at
- `audit_log`: user_id, action, entity_type, entity_id, before_json, after_json, ip, at

**Companies and research**
- `companies`: id, name, normalized_name (unique dedupe key), industry, industry_group, description, services, website, website_status, phone, address, city, zip, employee_count, employee_source, vehicles, drivers, founded_year, created_at, updated_at
- `contacts`: company_id, name, title, email, email_status (unverified, valid, invalid, bounced), phone, is_decision_maker, role_confirmed, source_id
- `social_profiles`: company_id, platform, url, source_id (company pages only)
- `sources`: kind (dot, osm, sunbiz, website, sheet, manual), url, ref_id, collected_at, time_precision (exact or batch), job_id
- `discoveries`: company_id, keyword, search_query, source_id, location, job_id, discovered_at, time_precision. One row for each time a company is found, so nothing is overwritten.
- `field_provenance`: entity_type, entity_id, field, value, source_id, status (verified, public, estimated, ai_inferred, missing, outdated), collected_at

**Leads, scoring and sales**
- `leads`: company_id, stage_id, owner_id, score, strength, confidence, score_breakdown_json, next_action, research_status, first_found_at, last_researched_at, last_scored_at, last_email_at
- `scoring_configs`: version, weights_json, thresholds_json, active
- `score_history`: lead_id, old_score, new_score, reason, config_version, user_id (for manual overrides, reason required), at
- `pipeline_stages`: name, position, is_won, is_lost
- `activities`: lead_id, type (note, call, meeting, task, stage_change, email), body, due_at, done_at, user_id
- `saved_views`: user_id, page, name, filters_json

**Email**
- `emails`: lead_id, contact_id, to_email, subject, body, mode, status (draft, review, approved, sent, failed, archived), facts_json (which researched facts were used), provider, model, created_at, updated_at, approved_by, sent_by, sent_at, gmail_message_id, thread_id
- `email_events`: email_id, type (reply, bounce), payload, at
- `suppression_list`: email, reason (opt-out, bounce, manual), at
- `mailboxes`: user_id, gmail_address, token_enc, daily_limit

**AI and automation**
- `ai_providers`: kind, label, api_key_enc, base_url, default_model, enabled
- `ai_usage`: provider, model, task, tokens_in, tokens_out, cost_estimate, ms, status
- `jobs`: type, params_json, status (queued, running, paused, cancelled, done, failed), progress, created_by, retries, error, started_at, finished_at
- `agent_steps`: job_id, step_no, kind, tool, input_json, output_json, at
- `sheet_syncs`: spreadsheet_id, tab, direction, rows, status, at

## 5. How the main flows work

1. **Import (once):** read `florida_leads` and create companies, contacts, leads, sources and discoveries. The 17 Dec times are marked `time_precision = batch`. The score and its breakdown are kept, and the same row count (1,633) is confirmed in a test.
2. **Research agent:** you type a goal, for example "find 50 Florida manufacturers, 20-500 staff". The agent plans a run and calls tools: DOT register, OpenStreetMap, Sunbiz officers (from the state's official data files), the company website (about and team pages, contact details, the company's own social links), then dedupe, then score. Each step is logged. The run can be paused or cancelled, and the totals come back with reasons.
3. **Scoring:** the same five scoring areas as the sheet, with weights an admin can change. A new industry-fit table covers all Veritos industries, not only fleets. The score is recalculated when research changes. History and manual overrides (with a reason) are audited.
4. **Email:** drafts are made automatically from saved research, in a mode you choose. Quality checks look at the recipient, the facts used, suppression and repetition. Drafts move from draft to review to approved. Sending is a separate action: it needs a permitted user, a connected Gmail account and a daily limit, and it is skipped for suppressed addresses. Replies and bounces are synced back.
5. **Sheets:** import and export the Leads and Overflow tabs, and optionally sync both ways on demand. Sync never overwrites the master sheet without asking first.

## 6. Roadmap (each phase ends with tests and a short demo)

| Phase | Delivers | Done when |
|---|---|---|
| 0 Setup and import | Repo, `.env`, database, migrations, read-only import of 1,633 rows | Counts, scores and strengths match the verified set |
| 1 Auth and audit | Login, roles, permissions, audit log, app shell and navigation | A role test matrix passes |
| 2 Lead directory and profiles | Table with search, filters (industry, score, city, source, dates), saved views, CSV export; company profile tabs | Filters are checked against SQL counts |
| 3 Scoring engine | Configurable weights, explanations, history, overrides, industry-balanced qualification | Scores match the sheet for imported leads |
| 4 Pipeline and activities | Stages, assignment, notes, tasks, follow-up reminders | Stage changes are audited |
| 5 AI and agents | Provider settings, usage and cost log, agent runtime, Command Center, research tools (website, Sunbiz, social links, DOT, OSM) | A sample run is reproducible and every step logged |
| 6 Email and Gmail | Writing modes, quality checks, Outreach workspace, Gmail OAuth, approval-gated send, suppression, bounces, replies | No send without approval (tested) |
| 7 Google Sheets | Import, export, sync history | A round-trip test on a copy of the sheet |
| 8 Analytics | KPIs, growth, pipeline and email charts from real data; click a metric to see its records; "Not enough data" for empty comparisons | Each number is checked against SQL |
| 9 Hardening | Responsive and accessibility pass, end-to-end tests, backup scripts, run guide | All checks green |

## 7. Needed from Veritos

- **API keys** for the AI providers you want. You will enter them yourself in Settings, never in chat or in code. A local Ollama model can work with no key.
- **A Google Cloud OAuth client** (Gmail and Sheets APIs) owned by the company account, needed for Phases 6 and 7.
- **Sender identity:** name, title and signature, to replace `[Your Name]`.
- **Sunbiz access:** the state publishes its data files with public access details. You add those to `.env`; I will not enter them myself.
- **Hosting:** the default is your PC (localhost). Tell us if it should run on a server for the whole team.
- **Users:** the first admin, plus the sales users and their roles.
