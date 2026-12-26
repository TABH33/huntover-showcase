# API reference

The running API documents itself: open http://localhost:8000/docs (OpenAPI) for every route,
request body and response. This page is the map: what each area does and the routes used most.

## Areas

| Prefix | Purpose |
| --- | --- |
| `/health` | Liveness check |
| `/profile` | Profile vault: read, replace, import a CV, replace the CV |
| `/applications` | Tracker: record, list, edit, change status, history, review list, merge duplicates |
| `/jobs` | Job inbox: add, score, rank, research, cover letters, pin, dismiss, re-score |
| `/action-center` | The one ordered queue of things waiting for you, plus mark-as-applied with undo |
| `/analytics` | Aggregates for the dashboard: `today`, `overview?range=7d|30d|all` |
| `/digest` | Daily digest: new top jobs, waiting counts, replies, usage |
| `/mail` | Gmail and Outlook connection, sync runs, review proposals |
| `/outbox` | Direct email applications and follow-ups: list, approve, edit, cancel, audit, summary |
| `/follow-ups` | Copy-ready follow-up drafts (only for applications with a usable contact) |
| `/resolver` | Employer-site resolver: careers page, ATS board, application email |
| `/watchlist` | Companies whose public ATS boards are read daily; board discovery |
| `/answers` | Answer bank: saved answers, profile answers, match by meaning, suggest |
| `/assist` | Data for the assisted-apply browser extension |
| `/screeners` | Work-rights screener answers from the profile |
| `/pipeline` | Start the daily pipeline now; its progress |
| `/autopilot` | Pause and resume scheduled work |
| `/usage` | Premium AI usage against the caps |
| `/tasks` | Progress of background tasks (CV import and replace) |

## Common routes

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /health | Liveness check |
| GET | /profile | Read the profile (404 until one is saved) |
| PUT | /profile | Create or replace the profile |
| POST | /profile/import | Upload a CV (PDF, Word, text); answers 202 and parses in the background |
| POST | /profile/cv | Replace the CV; the previous file is kept once |
| POST | /applications | Record a job and its application |
| GET | /applications | List applications (optional `?status=`) |
| GET | /applications/{id} | Read one application |
| PATCH | /applications/{id} | Edit next step, contact email, follow-up date |
| PATCH | /applications/{id}/status | Change an application's status |
| GET | /applications/{id}/history | Every status change with its source and note |
| GET | /applications/review | Job emails that matched no application |
| GET | /applications/review/proposals | Applications proposed from the review list |
| POST | /applications/review/proposals/accept | Create the proposed applications |
| POST | /applications/review/rematch | Re-match review emails against the tracker |
| POST | /applications/merge-duplicates | Fold copies of one job into the earliest |
| POST | /jobs | Add a job from a pasted link or details (409 if it is a duplicate) |
| GET | /jobs, /jobs/{id} | List jobs or read one |
| POST | /jobs/{id}/score | Score the job's fit (local model by default; 503 if none is reachable) |
| POST | /jobs/{id}/research | Company summary from sourced evidence |
| POST | /jobs/{id}/cover-letter | Draft a tailored one-page letter (stored; Word file on demand) |
| POST | /jobs/clean | Normalise the inbox; hide duplicates and training programs |
| POST | /jobs/score-new, GET /jobs/top | Score new jobs; best matches with reasons |
| POST | /jobs/rescore?minimum_score=N | Re-score open jobs in the background; resumes after a restart |
| GET | /action-center | Everything waiting for you, with the reason |
| GET | /analytics/today | Today page numbers |
| GET | /analytics/overview?range=30d | Analytics page numbers (rates are percentages) |
| GET | /mail/status | Per provider: configured, connected, what is missing |
| POST | /mail/connect/{provider} | Start Gmail or Outlook sign-in; returns the link to open |
| POST | /mail/sync?max_messages=N | Start a background sync; returns a run id (202) |
| GET | /mail/sync/{id} | Progress and per-email results of a sync run |
| GET | /outbox, /outbox/summary | Emails prepared, queued, sent; counts and caps |
| POST | /outbox/{id}/approve, /cancel | Approve a held email, or cancel one that has not been sent |
| GET | /outbox/{id}/audit | Every step taken on one email |
| GET/POST/DELETE | /watchlist, /watchlist/seed, /watchlist/fetch | Companies whose public job boards are read daily |
| POST/GET | /pipeline/run, /pipeline | Start the daily pipeline now; its progress |
| POST | /autopilot/pause, /autopilot/resume | Pause or resume scheduled runs (GET /autopilot for state) |
| POST | /screeners/answer | Answer a work-rights screener from the profile; other visa questions are flagged |
| GET | /usage | Premium AI usage against your caps |
