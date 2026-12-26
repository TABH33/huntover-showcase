# HuntØver

[![CI](https://github.com/TABH33/huntover-showcase/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/TABH33/huntover-showcase/actions/workflows/ci.yml)

**Your AI agent that ends the job hunt.** A personal, local-first assistant that finds and scores
jobs, researches companies, drafts tailored documents, applies where it is allowed, and tracks
replies from your email.

> This repository is a **showcase** of a personal project, published to show the design and code.
> It is **not licensed for reuse**: all rights reserved. Screenshots below use invented demo data.

**Status:** milestones M0-M3 are done and **M4 (autopilot) is in progress**. See
[docs/PROGRESS.md](docs/PROGRESS.md), the design in [docs/DESIGN.md](docs/DESIGN.md) and the
reasoning behind each choice in [docs/DECISIONS.md](docs/DECISIONS.md).

![Today page with demo data](docs/screenshots/today.png)

![Analytics page with demo data](docs/screenshots/analytics.png)

## What it does

The core loop: **discover jobs, score fit, research the company, draft documents, apply where
allowed or queue the rest in an Action Center, then track replies by email.**

- **Dashboard** (dark, phone-friendly): Today (KPIs, applications per day, pipeline, top matches,
  what needs you), Analytics (7 days / 30 days / all time), Jobs, Applications, Answer bank, Usage.
- **Action Center:** one ordered queue with a reason and a one-tap action per item; mark as applied
  with a 10 second Undo.
- **Outbox:** direct email applications, speculative emails when a careers page lists no role, and
  follow-ups sent as replies in the original Gmail thread. The first 7 days wait for approval; then
  emails go out inside business hours with spacing, a daily cap, a per-company cooldown, bounce
  detection, an audit log and a holiday hold.
- **Employer-site resolver:** finds the careers page, ATS board or application address (web search,
  headless rendering for script-built pages). robots.txt is respected and a 403 is final.
- **ATS watchlist:** public Greenhouse, Lever, Ashby, SmartRecruiters and Workable boards, read daily.
- **Assisted apply:** a browser extension fills ATS forms; you review and press Submit yourself.
- **Autopilot controls:** pause and resume; missed-run catch-up; a Windows tray app and launcher.
- **Daily report email**, **usage caps** on every premium call, **CV replacement** and an
  **answer bank** that matches questions by meaning.

## Guardrails

These are design rules, enforced in code and covered by tests.

- **No bots on job boards.** LinkedIn, Indeed and SEEK ban automated applying, so the app never
  drives them. Jobs from those sites arrive through their own alert emails; the application is
  prepared and waits in the Action Center for a human to submit.
- **Never around sign-ins, CAPTCHAs, 403s, robots.txt or site limits.** Those go to a human.
- **Human approval.** The first 7 days of application emails wait for one-tap approval. The
  extension never submits a form, never ticks consent boxes and leaves personal questions
  (gender, ethnicity, disability, age) to the user. A global pause stops all scheduled work.
- **Fact-checking.** Every letter and email is checked claim by claim against the user's own
  profile and sourced company notes; anything unsupported is flagged and held for review. A number
  must come from the profile, a cited source or the user's own application record, never from the
  model's memory.
- **Follow-ups only to people.** Never to no-reply, shared or system mailboxes, and only as a reply
  in the original Gmail thread.
- **Spend protection.** Every premium call goes through a usage guard with per-day call and token
  caps and a monthly budget. A cap or provider limit falls back to the local model and is never
  retried in a loop.
- **Privacy.** Mail access is read-only except direct application emails (off by default, user
  consent). Only job-sender mail and replies to addresses you applied to are read. Tokens and API
  keys are encrypted per user; data stays in a local folder. No account passwords are stored.

## Architecture

```mermaid
flowchart LR
    Browser["Dashboard (web, :5173)"] -->|/api proxy| API
    Ext["Extension (Edge/Chrome)"] -->|localhost:8000 only| API
    subgraph Docker
        API["api (FastAPI, :8000)\nscheduler + background tasks"]
        Ollama["ollama\nlocal models"]
        DB[("SQLite ./data")]
    end
    API --> DB
    API --> Ollama
    API -->|premium tasks, capped| Claude["Claude API"]
    API -->|read, send with consent| Gmail["Gmail API"]
    API -->|public job boards| ATS["ATS APIs\nGreenhouse, Lever, Ashby,\nSmartRecruiters, Workable"]
    API -->|site discovery| Tavily["Tavily search"]
    Ext -.->|fills forms on| Portals["ATS application forms"]
```

Layering: `api` (thin routes) -> `modules` (services, one small public interface each) -> `db` and
`adapters` (every third party sits behind an adapter so it can be swapped or faked). All AI goes
through one `LLMProvider` interface; a router sends bulk tasks to the local model and quality
tasks (letters, emails, screener answers) to the premium model when one is configured. Every row
carries a `user_id`, so the app is multi-user from the start.

## Tech stack

Python 3.12, FastAPI, SQLModel (SQLite), Alembic, APScheduler, Playwright (headless rendering),
fpdf2 / python-docx (documents) · React 18, Vite, TypeScript, Vitest · Ollama (default local
models) and the Claude API (optional) · Docker Compose · pytest, Ruff, gitleaks, GitHub Actions ·
Manifest V3 browser extension (plain ES modules).

## Run it yourself

1. Install Docker Desktop.
2. `cp .env.example .env`
3. `docker compose up --build`
4. Dashboard: http://localhost:5173 · API docs: http://localhost:8000/docs
5. Pull the local model once: `docker compose exec ollama ollama pull qwen3:4b`
   (about 2.5 GB, about 8 GB RAM). Everything runs on the local model with no key at all.

### Optional: better letters with your own Anthropic API key

Create a key in the [Anthropic Console](https://console.anthropic.com), then in `.env`:

```
PREMIUM_PROVIDER=api_key
ANTHROPIC_API_KEY=<your key>
PREMIUM_CALLS_PER_DAY=20
PREMIUM_MONTHLY_BUDGET_AUD=10
```

Restart with `docker compose up -d`. The caps above stop spending; the Usage page shows today's
calls, tokens and cost. Keys are yours: never commit `.env` (it is git-ignored).

`PREMIUM_PROVIDER=subscription` signs the app in with a Claude subscription through the Agent SDK.
It exists for **personal use by the account holder only**: do not use it for other people, a shared
or hosted copy, or anything automated on someone else's behalf, and check Anthropic's current terms
yourself. For anything else use an API key.

### Settings that matter

| Flag | Default | Effect |
| --- | --- | --- |
| `EMAIL_APPLY_ENABLED` | `false` | Master switch for sending application emails and follow-ups (needs Gmail connected with the send permission) |
| `TAVILY_API_KEY` | empty | Finds company sites and job pages; without it the resolver only guesses `company.tld`. Free tier |
| `OLLAMA_CPUS` | `6` | CPU limit of the Ollama container, so the dashboard stays quick during a local re-score |
| `DAILY_REPORT_ENABLED` | `true` | Email a daily report after each pipeline run |
| `LETTER_BATCH_SIZE` | `1` | Cover letters per premium call |
| `PREMIUM_EFFORT` | empty | Reasoning effort passed to the Claude Agent SDK; empty keeps the default |
| `PREMIUM_PROVIDER` | `none` | `none`, `api_key` or `subscription` |

### Connect Gmail (your own Google app)

Mail features need an OAuth client you register once. In Google Cloud Console enable the Gmail API,
configure the consent screen (add yourself as a test user), create an OAuth client of type
**Desktop app** and save the JSON as `data/secrets/google_oauth_client.json`. Set `SECRET_KEY` in
`.env` (it encrypts tokens; the command is in `.env.example`). Then
`curl -X POST localhost:8000/mail/connect/gmail`, open the returned `authorization_url` and
approve. In Google's Testing mode a refresh token lasts 7 days, so reconnect weekly.
`GET /mail/status` shows what is missing.

### Assisted-apply extension

Open `edge://extensions` or `chrome://extensions`, switch on Developer mode, **Load unpacked** and
choose the `extension/` folder. Details in [extension/README.md](extension/README.md).

## Develop

```
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r backend/requirements.txt
pytest
ruff check . && ruff format --check .
cd frontend && npm install && npm test
```

Every schema change is an Alembic migration (never edit an old one); the API applies them at
startup and a test fails if models and migrations drift apart. The API map is in
[docs/API.md](docs/API.md), and the running app documents itself at `/docs`.

## Rights

Copyright is retained by the author. All rights reserved; no licence is granted.
