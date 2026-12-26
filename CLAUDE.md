# HuntOver (logo: HUNTØVER)

Personal AI job-hunting agent. Source of truth: [docs/DESIGN.md](docs/DESIGN.md).
Core loop: discover jobs -> score fit -> research company -> draft documents ->
auto-apply where allowed, or queue in the Action Center -> track replies by email.

## Stack

Python 3.12, FastAPI, SQLModel (SQLite), APScheduler, python-docx, Playwright (later), Docker
Compose. AI: `LLMProvider` interface; default local model via Ollama, optional Claude (API key or
Agent SDK subscription). Quality: pytest, Ruff, GitHub Actions. Dashboard: React + Vite
(TypeScript, later), navy #14213D / cream #F4EDE0 / coral #F25C54 (coral only for "needs action").

## Layout

```
backend/app/
  main.py        app wiring only
  api/           thin routes; no business logic
  core/          config.py, errors.py (domain exceptions)
  db/            models.py, session.py
  adapters/      one adapter per third-party system (Ollama, Claude, Gmail, Graph, Playwright, Adzuna)
  modules/<name>/  ai (router, usage guard), profile, inbox, scoring, research, documents, autoapply,
                   action_center, tracker, email_watcher, scheduler
tests/           pytest; fakes for adapters, no real network
docs/            DESIGN.md, DECISIONS.md, PROGRESS.md
data/            git-ignored, mounted into the container
```

Layering: api -> modules (services) -> db / adapters. A module exposes a small public
service interface from its `__init__.py`; other modules use only that, never its internals.

## Commands

- Run: `docker compose up --build` (API on http://localhost:8000, docs at /docs)
- Test: `pytest` (from the repo root)
- Lint: `ruff check .` and `ruff format --check .`

## Autonomy rules

- Work autonomously. Do not ask approval for plans, layouts, names or library choices:
  decide from DESIGN.md and best practice, and add one line to docs/DECISIONS.md
  (decision + reason).
- Ask only for what the owner alone can give: secrets, sign-ins, paid services, deleting his
  files, anything irreversible. Group such questions into one message.
- Fix failures (install, Docker, tests) and retry before reporting; report only what remains.
- Commit after each completed step; push to origin main at the end of a milestone.
- Keep docs/PROGRESS.md current (done, next).

## Product rules (non-negotiable)

- **Autopilot by default, no "busy mode".** The app works every day toward the user's daily application target (config, default 15, above a minimum fit score). Hands-free on allowed channels (ATS portals whose terms allow it, direct email); seconds-per-item Action Center for SEEK, LinkedIn and Indeed. First week is a one-tap-approve preview, then autopilot. The target never overrides the platform rules, the fit threshold, send caps/spacing or the duplicate guard. Design every screen for glanceable progress and phone-sized, seconds-per-item use.

- **Multi-user from the start.** Every table row carries a `user_id` and every query is scoped to
  the current user. The owner is just user #1. No personal data (names, emails, CVs, employers)
  hard-coded in code, prompts or tests; tests use fictional fixtures in `tests/fixtures/`.
- **Profile comes from the user's CV import** (upload -> parse -> editable profile). Never ask the
  owner for his real CV for development.
- **Email OAuth:** the owner registers the Google/Azure app once; each user connects their own
  account with consent in the app. Tokens and API keys are encrypted per user.
- **AI is local first.** All AI goes through `LLMProvider` (`app/adapters/`). Default: Ollama.
  A `ModelRouter` picks the provider per task type (rules in config): bulk tasks local, quality
  tasks (cover letters, tailored CVs, screener answers, deep research, final review) premium when
  configured; no premium provider means everything runs locally.
- **Validate every AI output** with a Pydantic schema; retry a bounded number of times.
- **Spend protection is never bypassed.** Every premium call goes through `UsageGuard` (records
  tokens/cost, enforces per-user caps, safe defaults). Cap reached -> fall back to local. A
  usage-limit or rate-limit response stops premium calls, falls back to local, queues the item
  for retry after the reset and notifies the user. Never retry premium calls in a loop.
- Tests use a fake provider; no real model, no real network.

## Platform rules (non-negotiable)

- No bots on LinkedIn, Indeed or SEEK. Jobs from those come from job-alert emails and pasted
  links; applications are prepared and sent to the Action Center for the owner to submit.
- Never bypass sign-ins, CAPTCHAs or site limits; those also go to the Action Center.
- Auto-apply only on allowed ATS portals and by direct email, above the fit-score threshold
  and within the daily limit.
- Email access is read-only (Gmail API, Microsoft Graph Mail.Read) except direct application emails, which use Gmail `gmail.send` with per-user consent, off by default (`EMAIL_APPLY_ENABLED`), previewed for the first 7 days, and always on the audit log.
- Never store account passwords; secrets stay in `.env`, never in git.

## Clean Code rules (Robert C. Martin) - apply to every file

- **Names:** meaningful, pronounceable, searchable. Classes are nouns, functions are verbs.
  No abbreviations or type prefixes. One word per concept across the codebase.
- **Functions:** small, do ONE thing at one level of abstraction. Max ~3 arguments (use a
  dataclass or Pydantic model beyond that). No flag arguments, no hidden side effects,
  command-query separation.
- **Classes/modules:** Single Responsibility, high cohesion, depend on abstractions (SOLID).
- **Boundaries:** wrap every third-party system behind an adapter in `app/adapters/` so it can
  be swapped or faked. No third-party calls inside business logic.
- **Errors:** exceptions with context, not return codes. Domain exceptions live in
  `app/core/errors.py`. Never return or pass None where a value is expected (use an explicit
  Optional or a Null object). No bare `except`.
- **Comments:** code explains itself. Comment only WHY, legal notes or warnings. No
  commented-out code, no redundant docstrings.
- **DRY:** extract shared logic.
- **Formatting:** Ruff format + lint (E, F, I, N, B, UP, SIM, PL), line length 100, sorted
  imports, related code close together, top-down reading order.
- **Tests:** F.I.R.S.T. One concept per test, Arrange-Act-Assert, names describe behaviour.
  Write tests with each feature; fakes for adapters; no real network.
- **Boy Scout Rule:** leave every file cleaner than you found it.
- **Layering:** routes contain no business logic.

