# Stages 4–10: API contract

Same rules as stage 3: `/api` prefix, session cookie, `X-CSRF-Token` on POST/PATCH/DELETE, times are ISO UTC ending `Z`,
errors are `{"detail": "code"}`. Imported tables stay read-only. **Nothing is ever emailed by the CRM.**

## Permissions (new)
| Permission | admin | manager | sales | viewer |
|---|---|---|---|---|
| `ai.use` (command center, research, AI drafts) | y | y | y | - |
| `prospects.run` (lead generation) | y | y | - | - |
| `export.data` | y | y | - | - |
| `settings.manage` (AI providers, scoring, sender) | y | - | - | - |
"Sales may only write on leads assigned to them" applies to tasks, activities, drafts, research and scoring too.
`lead` below means `{"id":5,"company":"..."}`; `user` means `{"id":2,"name":"..."}`.

## Scoring (stage 4)
- `GET /api/scoring` -> `{"weights":{"fit":25,"size":20,"contact":25,"web":10,"engagement":20},"priority_groups":["Healthcare",...],"groups":[all group names],"scored":0,"total":1633}`
- `PATCH /api/scoring` (settings.manage) body `{"weights"?, "priority_groups"?}`; weights are ints that must total 100 (422 `weights_must_total_100`).
- `POST /api/scoring/run` (settings.manage) -> `{"scored":1633}`
- `POST /api/leads/{id}/score` -> score object. `GET /api/leads/{id}/score` -> `{"crm_score": null | {"score":72,"strength":"Strong","breakdown":[{"area","points","max","reason"}],"scored_at"}}`
  The imported score is never changed; this is a separate "CRM score".

## Tasks and follow-ups (stage 5)
- `GET /api/tasks?due=overdue|today|week|open|done&mine=true|false&lead_id=` -> `{"items":[task],"counts":{"overdue":0,"today":0,"week":0,"open":0}}`
  task = `{"id","lead":lead,"title","kind":"follow_up"|"call"|"meeting"|"todo","due_at","done_at":null,"assigned_to":user,"created_by":user}`
- `POST /api/tasks` `{"lead_id","title","kind","due_at","assigned_to"?}` -> task (201). `PATCH /api/tasks/{id}` `{"done"?:bool,"title"?,"due_at"?,"kind"?}` -> task.
- `GET /api/pipeline?mine=&per_stage=20` -> `{"stages":[{"status":"new","count":1600,"items":[{"id","company","score","strength","city","assigned_to":user|null,"next_task_due":null}]}]}`
  Statuses as stage 3; moving a card uses `PATCH /api/leads/{id}/state`.
- `GET /api/leads/{id}/communications` -> `[{"id","kind":"email"|"call"|"meeting"|"reply"|"note","direction":"out"|"in","subject","body","at","user"}]`
- `POST /api/leads/{id}/communications` `{"kind","direction","subject"?,"body"?,"at"?}` (records what a person did outside the CRM).

## AI providers, command center, research (stage 6)
- `GET /api/ai/providers` (settings.manage) -> `[{"id","kind":"anthropic"|"openai"|"openai_compatible"|"gemini","label","model","base_url":null,"key_hint":"…abcd","is_default":true}]`
- `POST /api/ai/providers` `{"kind","label","model","api_key","base_url"?,"is_default"?}`; `PATCH /api/ai/providers/{id}` (same fields, optional); `DELETE /api/ai/providers/{id}`; `POST /api/ai/providers/{id}/test` -> `{"ok":true}` or `{"ok":false,"error":"..."}`. Keys are write-only, never returned.
- `GET /api/ai/status` (ai.use) -> `{"configured":false,"provider":null|{"label","model","kind"}}`
- `POST /api/agent/runs` (ai.use) `{"prompt":"..."}` -> run. Without a provider the agent uses a built-in command parser (`"mode":"built_in"`), and the UI must say so.
  run = `{"id","prompt","status":"done"|"failed","mode":"ai"|"built_in","answer":"text","steps":[{"tool","input":{},"summary":"..."}],"leads":[{"id","company","score","city","industry"}],"proposals":[{"index":0,"kind":"create_task"|"set_status"|"add_note"|"draft_email","lead":lead,"summary","data":{},"applied":false}],"created_at"}`
  Agent writes are **proposals**: nothing changes until the user clicks Apply.
- `POST /api/agent/runs/{id}/apply` `{"index":0}` -> run. `GET /api/agent/runs` -> last 30 of my runs.
- `POST /api/leads/{id}/research` (ai.use) reads the company's own website -> `{"id","url","status":"done"|"failed","error":null,"title","description","emails":[],"phones":[],"social":[{"network","url"}],"people":[{"name","title"}],"pages":[urls],"at"}`. `GET /api/leads/{id}/research` -> list, newest first. Show as "found on website, not verified".

## Email drafts (stage 7)
- `GET /api/drafts/modes` -> `[{"value":"professional","label":"Professional and formal"},...]` (professional, friendly, consultative, short, executive, technical, follow_up_no_reply, follow_up_after_talk, meeting, custom)
- `GET /api/sender` (any with ai.use) / `PATCH /api/sender` (settings.manage) `{"name","title","company","phone","signature"}`
- `GET /api/leads/{id}/drafts` -> `[draft]`; draft = `{"id","lead":lead,"to_email","subject","body","mode","status":"draft"|"approved"|"sent_manually","generated_by":"ai"|"template","facts":[strings used],"created_at","updated_at","approved_by":user|null}`
- `POST /api/leads/{id}/drafts` `{"mode","instructions"?,"to_email"?}` -> draft (201)
- `GET /api/drafts?status=` -> `{"items":[draft]}` (the Email & Outreach page)
- `POST /api/drafts/bulk` `{"lead_ids":[..max 50],"mode"}` -> `{"created":n,"skipped":n}`
- `PATCH /api/drafts/{id}` `{"subject"?,"body"?,"to_email"?}` (editing returns it to `draft`)
- `POST /api/drafts/{id}/approve` (emails.approve_send); 422 `sender_not_set` if the text still has `[Your Name]` or no sender is set.
- `POST /api/drafts/{id}/mark-sent` -> records that a person sent it from their own mail app (only when approved). UI offers "Copy" and a `mailto:` link; there is **no send button**.

## Lead generation and export (stage 8)
- `GET /api/prospects/options` (prospects.run) -> `{"categories":[{"value","label"}],"cities":[...]}`
- `POST /api/prospects/search` `{"category","city"}` -> `{"found":n,"new":n,"duplicates":n,"items":[prospect]}` (public OpenStreetMap data, may take 30s; 502 `source_unavailable`)
- `GET /api/prospects?status=new|accepted|dismissed` -> `{"items":[prospect]}`; prospect = `{"id","name","category","city","phone","email","website","address","source_url","status","duplicate_of":lead|null,"found_at"}`
- `PATCH /api/prospects/{id}` `{"status":"accepted"|"dismissed"|"new"}`. Accepted prospects stay on the prospects list (they are unscored, unverified).
- `GET /api/export/leads.csv?<same filters as GET /api/leads>` (export.data) downloads a file.

## Dashboard and analytics (stage 9)
`GET /api/dashboard` ->
```json
{"kpis":{"total_leads":1633,"very_strong":111,"strong":665,"assigned":0,"contacted":0,"qualified":0,"tasks_overdue":0,"tasks_today":0,"drafts":0,"approved":0,"prospects_new":0},
 "by_strength":[{"label":"Very Strong","count":111}],"by_group":[{"label":"Healthcare","count":139,"strong":20,"contacted":0}],
 "by_city":[{"label":"Miami","count":162}],"by_status":[{"label":"new","count":1633}],
 "activity":[{"date":"2026-12-18","status_changes":0,"notes":0,"communications":0,"tasks_done":0}],
 "my_tasks":[task],"recent":[{"at","user":user|null,"action","lead":lead|null}]}
```
`activity` has one entry per day for the last 30 days (query `?days=7|30|90`). Every KPI and bar must link to the matching
filtered view (`/leads?strength=...`, `?group=`, `?city=`, `?status=`, `/follow-ups?due=overdue`, `/outreach`, `/lead-generation`).

## Screens and navigation
- **Workspace:** Dashboard (`/`, landing page), AI Command Center (`/command`), Leads (`/leads`), Lead generation (`/lead-generation`)
- **Sales:** Pipeline (`/pipeline`), Email & outreach (`/outreach`), Follow-ups (`/follow-ups`)
- **Administration:** Data import, AI providers (`/settings/ai`), Scoring (`/settings/scoring`), Sender (`/settings/sender`), Users, Audit log
Lead profile gains: "CRM score" on the Score tab, "Website research" on the Research tab, draft editor on the Emails tab
(imported drafts stay read-only below), and tasks + communications on the activity tab.
