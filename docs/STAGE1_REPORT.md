# Stage 1 report: project setup and import of the verified leads

Date: 18 Dec 2026. Status: **complete, awaiting review**. Stage 2 has not started.

## What was built

- **New project** `veritos-crm/` (its own git repository) with `backend/` (Python, FastAPI, SQLAlchemy, Alembic) and `frontend/` (React 19, Astryx 0.7.28, StyleX 0.19). Nothing in `leads/`, the Google Sheet or `crm_veritosllc_leads` was changed.
- **New database** `veritos_crm` on the local MariaDB (127.0.0.1:3309). Tables are created by migration `0001` ([schema.sql](schema.sql)).
- **Secrets** live only in `veritos-crm/.env`, which git ignores. `.env.example` has placeholders only, and a test fails if a password or key appears in the code.

## How the import keeps data safe

1. Backups are taken **before** the import (source database and empty target) and **after** it, each with a SHA-256 file. Restoring the after-import backup into a scratch database gave identical table checksums, including the read-only triggers.
2. The source table is only read. Its checksum was `886054183` before the import and `886054183` after.
3. `imported_leads` is a verbatim copy of all 1,633 rows, with **the original IDs (1–1633)** and a SHA-256 hash per row. Database triggers **refuse every UPDATE and DELETE** on this table.
4. The whole import runs in one transaction: either everything lands or nothing does. A second import is refused.
5. Scores are copied as `score_source = imported_baseline`. Nothing is rescored.

## Field mapping

| Source column | Goes to |
|---|---|
| company, phone, location, maps_url, website | `companies` (address also split into street, city, state, zip; no website gives `website_status = none_found`) |
| founder_owner | `contacts` (name, title). "Company officer" gives `role_confirmed = false` |
| email (one or more) | `contacts`, one row per address, `email_status = unverified` |
| score, strength, why_score | `leads` (the breakdown is stored as JSON per scoring area) |
| what_they_may_need, data_notes | `leads.research_notes`, `leads.data_notes` |
| email_draft | `emails`: subject and body split, `status = draft`, nothing sent |
| keyword, original_search, source_url | `discoveries` and `sources` (kind: dot or osm, plus the USDOT number or OSM id) |
| first_found_ist, last_researched_ist | converted from IST to UTC, `time_precision = batch` (batch save time, **not** an exact per-company time) |
| every important field | `field_provenance`: value, status (verified, public, estimated, missing), source and time |

## Import report

| Check | Result |
|---|---|
| Rows read / imported | 1,633 / 1,633 |
| Field-level mismatches (every column of every row) | 0 |
| Duplicates by normalized name, phone, website domain or email | 0, 0, 0, 0 |
| Source checksum before and after | 886054183 = 886054183 |
| Records created | 1,633 companies, 3,172 contacts, 1,633 leads, 776 email drafts, 1,633 discoveries, 3,066 sources, 12,913 provenance records |
| Strength | Very Strong 111, Strong 665, Moderate 749, Weak 105, Very Weak 3 |
| Lists | Top 600: 600, overflow: 1,033 |
| Coverage | 1,433 with a checked website, 200 without; 1,449 with email (not delivery-tested); 1,158 officers whose role is not confirmed |
| Time precision | All 1,633 timestamps are batch times; none are marked exact |

Full machine-readable report: [import_report.json](import_report.json).

## Tests ([test_results.txt](test_results.txt))

Backend, 11 passed, run on a separate `veritos_crm_test` database, never the real one:
unit helpers · all rows imported and verified · independent column-by-column comparison · original IDs, scores and drafts preserved · read-only baseline (UPDATE and DELETE blocked) · second import refused · source unchanged · no duplicates and the duplicate guard works · timestamps are batch, not exact · API · no secrets in source.
Front end: 2 passed (the time-zone formatter; this caught and fixed a real bug). `astryx doctor`: 0 failures.

## Screenshots

- Desktop: [screenshots/import-report-1440.png](screenshots/import-report-1440.png)
- Tablet: [screenshots/import-report-768.png](screenshots/import-report-768.png)
- Phone: not captured yet. Headless Chrome cannot render narrower than about 500px, so a true phone check comes with the Stage 9 browser tests.

## How to run it

```
cd veritos-crm/backend  &&  python -m uvicorn app.main:app --port 8000
cd veritos-crm/frontend &&  npm run dev        # then open http://localhost:5173
cd veritos-crm/backend  &&  python -m pytest   # tests (rebuilds veritos_crm_test)
```

## Known limits

- The database runs as `root` with no password, as your local setup does. Before other people use the CRM, a password-protected database user with limited rights should be created.
- Industry labels are estimates from the earlier research. 201 companies are "not clear yet".
- Nothing is committed to git yet. That waits for your go-ahead.
