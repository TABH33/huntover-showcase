# Progress

Milestones M0-M3 are done and M4 (autopilot) is in progress.

## M0 - project setup (done)

- Repo layout, Docker Compose, FastAPI skeleton, `/health`, profile vault, SQLModel tables.
- Alembic migrations applied at startup; gitleaks in CI and pre-commit; Ruff and pytest in CI.
- Local model through Ollama; a real smoke test scored a fictional profile against a fictional job.

## M1 - tracker and email watcher (done)

- Application tracker with status history, Gmail reader (read-only) and optional Outlook adapter.
- Local-model email classification, application matching, review list, proposals, employer-activity
  flag, daily sync, reply tracking.

## M2 - discovery, scoring, research, cover letters (done)

- Clean job inbox with duplicate hiding, public ATS boards (Greenhouse, Lever, Ashby,
  SmartRecruiters, Workable) and an employer watchlist.
- Fit scoring: relevance pre-filter, schema-checked model score, role-family weights, seniority
  ceilings, required-stack caps, deterministic rerank.
- CV import into an editable profile, sourced company research, one-page cover letters with a
  fact-check, daily pipeline and cleanup.

## M3 - dashboard, Action Center, answer bank (done)

- React + Vite dashboard, one ordered Action Center queue, answer bank, follow-up drafts, digest,
  assessment stage, usage page with caps.

## M4 - autopilot (in progress)

Built:
- Direct email applications through an outbox with an audit log, caps, spacing, business-day and
  holiday rules, a 7-day approval ramp, bounce detection and speculative emails.
- Follow-ups sent as replies in the original Gmail thread, only to human contacts.
- Employer-site resolver (search, careers pages, ATS detection, headless rendering for script
  pages), robots.txt respected.
- Assisted-apply browser extension (never submits), pin and quick-apply cards, mark as applied with
  undo, duplicate guard.
- Autopilot pause, missed-run catch-up, Windows tray app and launcher, daily report email.
- CV replacement, background tasks with progress, full local re-score as a resumable run.
- Dark dashboard redesign (Today, Analytics), skeleton loading, shared requests, imported-history
  flag.

Next:
- ATS portal auto-apply (terms checked per portal), tailored CVs, insights.
