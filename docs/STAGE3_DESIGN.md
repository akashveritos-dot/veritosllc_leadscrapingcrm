# Stage 3 design: lead management

## Rules
- The 1,633 imported records stay read-only. The app's database user has only SELECT on every Stage 1 table, and the tests check this.
- CRM work is stored in new tables:
  - `lead_states`: one row per lead, holding the status and who it is assigned to.
  - `lead_notes`: append-only. The app user can only SELECT and INSERT, so a note is a permanent record.
- Industry group is worked out in code from `companies.industry`. The stored industry is never changed. It drives industry-wise filtering, so the list isn't dominated by trucking.
- Links (website, maps, source URLs) are returned only if they start with `http://` or `https://`. Anything else comes back as null, which closes the `javascript:` link route to XSS.
- Every change is audited: `lead.status_changed`, `lead.assigned` and `lead.note_added`, with before and after values. A lead's activity timeline is built from these audit rows plus its notes.

## Permissions (server-side)

| Action | Admin | Manager | Sales | Viewer |
|---|---|---|---|---|
| List and view leads (`leads.read`) | yes | yes | yes | yes |
| Change status or add a note (`leads.write`) | any lead | any lead | **only leads assigned to them** | no |
| Assign or unassign (`leads.assign`) | yes | yes | no | no |

## Lead status
`new` (default), `contacted`, `follow_up`, `qualified`, `not_interested`, `not_a_fit`. Stage 5 adds the full sales pipeline on top of this.

## Industry groups (first match wins; anything unmatched goes to Other services)
1. Not clear yet
2. Hospitality, travel and consumer services
3. Healthcare
4. Professional services
5. Transportation and logistics
6. Energy, waste and environmental
7. Wholesale, distribution and manufacturing
8. Construction and trades
9. Other services

## API

All endpoints are JSON, the `/api` prefix applies, and the session cookie is required. A missing session gets 401 and a missing permission gets 403 `{"detail":"forbidden"}`. POST and PATCH need `X-CSRF-Token`. Times are ISO strings in UTC ending in `Z`.

### `GET /api/leads`
Query parameters, all optional:

| Parameter | Values |
|---|---|
| `q` | Searches company, city, industry, phone, and contact name or email |
| `group` | One or more industry group names; repeat the parameter |
| `industry` | Exact industry; repeat the parameter |
| `city` | Repeat the parameter |
| `strength` | `Very Strong`, `Strong`, `Moderate`, `Weak`, `Very Weak`; repeat the parameter |
| `status` | Repeat the parameter |
| `list` | `top600` or `overflow` |
| `assigned` | `me`, `none` or a user id |
| `email` | `has` (an email address, still unverified), `none` |
| `website` | `checked`, `none_found` |
| `owner` | `named` (a person's name is known), `none` |
| `min_score`, `max_score` | 0–100 |
| `sort` | `score`, `company`, `city`, `industry`, `first_found` or `status`; default `score` |
| `dir` | `asc` or `desc`; default `desc` |
| `page` | Default 1 |
| `page_size` | Default 25, at most 100 |

Response:
```json
{"items":[{"id":5,"company":"Trucks and Parts of Tampa LLC","industry":"Trucking and logistics company",
  "industry_group":"Transportation and logistics","city":"Tampa","score":88,"strength":"Very Strong","list_name":"top600",
  "status":"new","assigned_to":{"id":3,"name":"Ann"}|null,"contact_name":"Marvin Smith"|null,"contact_title":"Owner"|null,
  "email_status":"unverified"|"none","website_status":"checked"|"none_found","phone":"(813) 247-6637",
  "first_found_at":"2026-12-17T09:59:00Z","first_found_precision":"batch"}],
 "total":1633,"page":1,"page_size":25}
```

### `GET /api/leads/facets`
Counts over all leads, used to fill the filter controls:

```json
{"groups":[{"value":"Healthcare","count":120}],"industries":[...],"cities":[...top 60...],
 "strengths":[...],"statuses":[...],"lists":[...],"email":[...],"website":[...],"owner":[...],
 "assignees":[{"id":3,"name":"Ann","role":"sales"}]}
```

`assignees` lists active admin, manager and sales users.

### `GET /api/leads/{id}`

Returns 404 `not_found` if there is no such lead.

```json
{"id":5,"list_name":"top600","score":88,"strength":"Very Strong","score_source":"imported_baseline",
 "score_breakdown":[{"area":"Fit","points":22,"max":25,"reason":"..."}],
 "research_notes":"About: ...\nMay need: ...\nHow it helps: ...\nAsk on the call: ...","data_notes":"...","research_status":"researched",
 "first_found":{"at":"...Z","precision":"batch"},"last_researched":{"at":"...Z","precision":"batch"},
 "state":{"status":"new","assigned_to":null,"updated_at":null,"updated_by":null},
 "company":{"id":5,"name":"...","industry":"...","industry_group":"...","website":"https://..."|null,"website_status":"checked",
            "phone":"...","address":"...","city":"Tampa","state":"FL","zip":"33619","maps_url":"https://..."|null,
            "vehicles":35,"drivers":12,"employee_count":null},
 "contacts":[{"id":1,"name":"...","title":"...","email":"..."|null,"email_status":"unverified"|null,"is_decision_maker":true,"role_confirmed":false}],
 "discoveries":[{"keyword":"...","search_query":"...","location":"...","discovered_at":"...Z","time_precision":"batch",
                 "source":{"kind":"dot","url":"https://...","ref_id":"553386","label":"..."}}],
 "provenance":[{"entity_type":"company","field":"website","value":"...","status":"verified","collected_at":"...Z","time_precision":"batch",
                "source_kind":"dot"}],
 "emails":[{"id":5,"to_email":"...","subject":"...","body":"...","mode":null,"status":"draft","created_at":"...Z"}],
 "notes":[{"id":1,"body":"...","created_at":"...Z","user":{"id":2,"name":"..."}}],
 "activity":[{"at":"...Z","action":"lead.status_changed","user":{"id":2,"name":"..."},"before":{"status":"new"},"after":{"status":"contacted"}}],
 "can":{"edit":true,"assign":false}}
```

Notes on this response:
- `precision: "batch"` means the time a collection batch was saved, not the exact moment this company was found. The UI must say so.
- `research_notes` has four lines: About, May need, How it helps, Ask on the call.
- `provenance.status` is one of `verified`, `public`, `estimated`, `ai_inferred` or `missing`.
- Each email `body` keeps its `[Your Name]` placeholder, and every `status` is `draft`. Nothing is ever sent.
- `notes` are newest first, and so is `activity`.

### `PATCH /api/leads/{id}/state`
Body: `{"status"?: "...", "assigned_to"?: int|null}`. Returns the new `state`.

| Status code | Meaning |
|---|---|
| 403 `forbidden` | Not allowed. This includes a sales user changing a lead that isn't assigned to them. |
| 422 `invalid_assignee` | The assignee is not an active admin, manager or sales user. |
| 422 | Invalid status. |

### `POST /api/leads/{id}/notes`
Body: `{"body": "1..5000 chars"}`. Returns the note with status 201. The same permission rule applies as for a status change.
