# HuntØver — Design Doc

Design document

## Overview

HuntOver is a personal AI assistant that runs on the user’s computer and automates the repetitive parts of job hunting: finding matching jobs, researching companies, tailoring CVs and cover letters, filling application forms, and tracking every outcome from email. The goal is more quality applications per week with less manual work, and a clear view of what is working. Tagline: “Your AI agent that ends the job hunt.”

| Item | Definition |
| --- | --- |
| User | Multi-user from the start: every record belongs to a user, and the user is user #1. No personal data is hard-coded; the profile comes from the user's own CV import |
| Runs on | His Windows PC, in Docker, opened from VS Code |
| Built with | VS Code + Claude, Python backend, local web dashboard |
| Core loop | Discover jobs → score fit → research company → draft tailored documents → auto-apply where allowed, or queue in the Action Center for the user → track replies by email → learn what works |
| Portfolio value | A major project showing applied AI, agents, automation, Docker and full-stack skills |

## Goals and non-goals

**Product principle: autopilot by default.** There is no "busy mode". HuntOver works every day toward the user's daily application target (config `daily_application_target`, default 15, above `autopilot_min_fit_score`) whether or not the user opens the app. On channels where automation is allowed (ATS portals whose terms permit it, direct email applications) it is hands-free. For SEEK, LinkedIn and Indeed it prepares everything so each Action Center item takes seconds. The first week is a preview: every application is shown for one-tap approval; after that the app runs on autopilot and the Today page shows progress against the target. Platform rules never bend for the target: it is met only with allowed channels, above the fit threshold, within caps and spacing, and without duplicates.

**M4 scope (autopilot):** ATS auto-apply on allowed portals; direct email applications (Gmail `gmail.send` with per-user consent, daily caps, spacing between sends, bounce handling, no duplicate applications); daily target and progress digest; mobile-friendly Action Center for the seconds-per-item flow; graduate-program deadlines. Email access is read-only except for these direct application emails (Gmail `gmail.send`, off by default, one-tap approval for the first 7 days, audit log).

The primary goal is for the app to apply on its own and save the user’s time; anything it cannot finish by itself goes to a dedicated Action Center that tells him exactly what to do.

**Goals**

1. **Apply automatically** wherever the channel allows it (company career sites and ATS portals whose terms permit it, and direct email applications), end to end: tailored CV, cover letter, form answers, submit.
2. **Prepare everything else** that it cannot finish itself (LinkedIn, Indeed and SEEK, sign-ins, CAPTCHAs, questions only the user can answer) and park it in the **Action Center**, ready to finish in about a minute each.
3. **Tell the user what is on hold**: a daily summary and in-app alerts listing every application waiting for his action, with the reason and a direct link.
4. Discover and rank new matching jobs every day, so no good role is missed.
5. Track every application automatically from Gmail and Outlook, with status, next step and follow-up date.
6. Research each company and personalise every document and email.
7. Show what works: response rate by source, role type and CV version.
8. Run locally and privately on the user’s PC; free to use; portfolio-grade with Docker, tests and documentation.

**Non-goals (version 1)**

- No bots driving LinkedIn, Indeed or SEEK accounts: their terms ban automated applying (see Platform rules), so those applications always go to the Action Center.
- No getting around CAPTCHAs, sign-ins or a site’s limits; those also go to the Action Center.
- No mass applying to poor matches: auto-apply only runs above a fit-score threshold the user sets.
- No payments or cloud hosting yet. Data is already scoped per user; sign-up and sign-in screens arrive with the first milestone that needs a second user.

## Platform rules (decides how the app applies)

LinkedIn, Indeed and SEEK all prohibit bots and automated tools on their sites, so the app must never drive these accounts on its own. Breaking these rules risks suspension of the very accounts the job hunt depends on.

| Platform | What its terms say | Source |
| --- | --- | --- |
| LinkedIn | Does not permit third-party software, bots or extensions that scrape or automate activity on the site; accounts using them can be restricted until the software is removed. | [Prohibited software](https://www.linkedin.com/help/linkedin/answer/a1341387), [Automated activity](https://www.linkedin.com/help/linkedin/answer/90586) |
| Indeed | Job seeker guidelines tell users not to use third-party bots or automated tools to apply for jobs. | [Indeed job seeker guidelines](https://support.indeed.com/hc/en-in/articles/360028540531) |
| SEEK | Website terms forbid robots, screen scraping and similar automated data gathering tools on its sites and apps. | [SEEK terms](https://nz.seek.com/terms) |

**Design rule that follows: “auto-apply where allowed, Action Center for the rest.”**

- **Company career sites and ATS portals** (Workable, SmartRecruiters, Ashby, JobAdder and similar): the app applies on its own, end to end, once that portal’s terms are checked and allowed. If it hits a sign-in, CAPTCHA or a question it can’t answer, it stops and sends the application to the Action Center.
- **Direct email applications:** the app writes and sends a personalised application to the hiring address from the user’s own account, within a daily limit and only above the fit-score threshold. No bulk or repeat sending.
- **Job boards (LinkedIn, Indeed, SEEK):** no bots. Jobs come in through each site’s own job-alert emails and pasted links; the app prepares the tailored CV, cover letter and screener answers, and the application waits in the Action Center for the user to submit in about a minute.
- **Standard flow for job-board jobs (autopilot, no pasting):** an alert email gives only a stub (title, company, a tracking link the app never opens). The owner never pastes ads in the normal flow. The daily pipeline runs the employer-site resolver on stub-ad jobs first (careers page, ATS board API for the full ad, published application email), then scores, re-scores any job whose full ad was found, and writes letters. When no full ad is found, a qualifying job (fit score at or above the threshold) still gets a title-based letter and answers, written only from the title, the company research and the profile, fact-checked, and labelled "title-based". These wait in the Action Center as "Quick apply on SEEK/LinkedIn/Indeed" cards: open the link, copy the letter and answers, mark as applied. The paste box survives only as an optional "Improve with full ad" link on the job detail page (`PUT /jobs/{id}/ad`).
- **Email inboxes:** read-only through the official Gmail and Microsoft Graph APIs, with his consent; a separate send permission covers direct email applications.

This keeps the speed gain (the slow part is writing, not clicking) without risking his accounts.

## Features

Version 1 (MVP) delivers the full loop for one user; later versions add depth and polish.

| Module | MVP (v1) | Later |
| --- | --- | --- |
| Profile vault | Onboarding: the user uploads a CV, the app parses it, and the user edits the resulting profile (contact details, skills, projects, target roles and locations); cover letter defaults (one page, Calibri, justified). Tests use a fictional sample CV in `tests/fixtures/` | Multiple CV versions per role type; portfolio links |
| Job inbox | Import jobs from job-alert emails (SEEK, LinkedIn, Indeed) and from pasted links; de-duplicate | Company career pages and public job APIs (e.g. Adzuna) |
| Fit scoring | AI scores each job 0–100 against the profile, with reasons and missing skills; sets which jobs qualify for auto-apply | Learns from which applications got replies |
| Company research | Summary of the company, product, tech stack, recent news and the hiring manager if public | Saved research library; interview prep notes |
| Document studio | Tailored CV, cover letter (.docx in his format), screener answers | A/B test CV versions |
| Auto-apply engine | Submits applications on its own on allowed ATS portals and by direct email, above the fit threshold and within daily limits | More portals as their terms are checked |
| Action Center | One section listing every application on hold: what is ready, why it is waiting (job board, sign-in, CAPTCHA, a question for the user), copy-ready answers and a direct link | One-tap finish on phone |
| Notifications | Daily summary of applications sent automatically and those waiting in the Action Center | Push alerts to phone |
| Tracker | Every application with status (Applied, Waiting, Rejected, Interview, Offer, Closed), source, dates, next step | Kanban board; calendar sync for interviews |
| Email watcher | Reads Gmail and Outlook (read-only), matches replies to applications, updates status, flags positive replies | Follow-up reminders and drafts after 7 days |
| Scheduler | Daily run at a set time: import, score, research, auto-apply where allowed, fill the Action Center | Per-source schedules |
| Insights | Response rate by source, role and CV version | Weekly report |

**A day with the app:** at 7 pm the scheduler imports new jobs and scores them, researches the best matches, and applies on its own wherever allowed. Next morning the user gets a summary: what was sent, and a short Action Center list (mostly LinkedIn, Indeed and SEEK) that takes a minute each to finish. Through the day the email watcher updates the tracker.

## Accounts and integrations

Every integration uses an official channel (email alerts, an official API, or the user’s own clicks); each source’s terms are checked before it is switched on.

| Source | Type | How the app connects (v1) |
| --- | --- | --- |
| SEEK | Job board (AU) | Job-alert emails + pasted links; the user submits |
| LinkedIn | Job board + network | Job-alert emails + pasted links; the user submits and messages |
| Indeed | Job board | Job-alert emails + pasted links; the user submits |
| Jora | Job board (AU aggregator) | Job-alert emails + pasted links |
| GradConnection, Prosple | Graduate roles (AU) | Job-alert emails + pasted links |
| Work With Indies, Hitmarker | Game industry roles | Job-alert emails + pasted links |
| Adzuna | Public job search API | Official API key (free tier) for daily discovery |
| Company ATS portals (Workable, SmartRecruiters, Ashby, JobAdder, Greenhouse, Lever) | Where many applications are actually submitted | Assisted form filling in a visible browser; final submit approved |
| Gmail | Email | Official Gmail API, read-only scope. The OAuth app is registered once by the owner; each user connects their own account with consent inside the app; tokens are stored encrypted per user |
| Outlook | Email | Optional, off by default (`OUTLOOK_ENABLED=false`). A personal Microsoft account has no Azure directory to register an app in, so the owner forwards Outlook job emails to Gmail with an inbox rule and HuntOver reads Gmail only. The Graph adapter (`Mail.Read`, MSAL public client) stays in the code for users who can register an app |
| Google Calendar / Outlook Calendar | Calendar | Later: add interview events after approval |

Sending outreach email uses a separate, narrower send permission, added only when that feature is built, and every message still needs approval.

**Notifications.** After each daily pipeline run the app emails the owner a short report (`gmail.send`, to the profile address, subject "HuntØver daily report – <date>"). It is not an application: it ignores the send window, holidays and the daily email cap, and never appears in the outbox or the application tracker. Telegram is a possible future channel for the same report and for urgent items (replies, interviews); it is not built.

**Assisted apply.** A Chrome/Edge extension (`extension/`) fills the application forms of Lever, Greenhouse, Ashby, SmartRecruiters and Workable from the Action Center: profile details, CV, cover letter, saved screener answers; unknown questions get a draft from the answer bank for the owner to accept and save. The owner reviews and presses Submit; the extension then marks the job applied. No auto-submit, no CAPTCHA handling, no personal (demographic) answers, and it only talks to localhost:8000.

## Architecture

A local web dashboard talks to a Python backend of eight modules; all data stays on the user’s PC, and only official APIs reach outside.

*Diagram: The app applies where allowed and queues the rest in the Action Center (architecture · dashboard, 8 backend modules, local data, external services)*

```
Dashboard (web) ──> FastAPI backend (api container)
  Modules: profile vault · job inbox · fit scoring · company research ·
           document studio · auto-apply engine · Action Center · tracker ·
           email watcher · scheduler (drives the daily pipeline)
  Local data: SQLite + CVs/documents in ./data (mounted volume)
  External (official channels only): Claude API, Gmail API (read-only),
           Microsoft Graph (Mail.Read), Adzuna API, allowed ATS portals
           (Playwright, headed), job-alert emails from SEEK/LinkedIn/Indeed
Pipeline: inbox -> scoring -> research -> document studio ->
          auto-apply (where allowed) OR Action Center (everything else)
```

The scheduler drives the daily pipeline (inbox → scorer → research → document studio), the auto-apply engine submits wherever it is allowed, and everything else lands in the Action Center for the user to finish.

## Tech stack and Docker

Use Docker from day one: it costs about an hour of setup, makes the app run the same on any machine, and is the path to offering it to other users or companies later.

| Layer | Choice | Why |
| --- | --- | --- |
| Language | Python 3.12 | the user’s strongest language; best AI and automation libraries |
| Backend API | FastAPI | Fast to build, typed, auto-generated API docs |
| Dashboard | React + Vite (TypeScript) | Decided: portfolio-grade, and it can serve many users |
| AI | `LLMProvider` interface; default local model through Ollama; optional Claude (API key, or subscription via the Agent SDK for the owner's personal use) | Free and private by default; premium quality only where it pays off, under hard spend caps (see AI layer) |
| Scheduling | APScheduler inside the backend | Simple daily jobs without extra services |
| Browser assist | Playwright, visible (headed) mode | For ATS form filling with the user watching and approving |
| Documents | python-docx | .docx cover letters in his standard format |
| Database | SQLite (v1) → PostgreSQL (multi-user) | Zero setup now; Postgres when there are many users |
| Email | Gmail API, Microsoft Graph | Official, read-only, OAuth |
| Packaging | Docker + Docker Compose | One command to run: `docker compose up` |
| Quality | pytest, Ruff, GitHub Actions | Tests and linting on every push |

**Docker layout (v1):** four containers in one Compose file: `api` (FastAPI + scheduler), `ollama` (local model; skip it and set `OLLAMA_BASE_URL` to use an Ollama installed on the host), `web` (dashboard), and `browser` (Playwright, started only when assisting an application). Data and secrets live in a mounted local folder, never inside the image.

### AI layer: local first, premium where it pays, hard spend caps

- **Providers** (all behind the `LLMProvider` interface in `app/adapters/`): Ollama (default, free, private); Claude API key (bring your own key, encrypted in Settings); Claude subscription through the Agent SDK (owner and personal use only).
- **Validated output:** every AI answer is checked against a Pydantic schema; invalid output is retried a bounded number of times, then fails with a clear error.
- **Hybrid routing:** a `ModelRouter` picks the provider per task type, from rules in config. Local model: job parsing, de-duplication, email classification, first-pass fit scoring. Premium provider (when configured): cover letters, tailored CVs, screener answers, deep research on top matches, final review before auto-submit. No premium provider means everything runs locally.
- **Spend protection (never bypassed):** a `UsageGuard` wraps every premium call. It records tokens and cost per call and enforces user-set caps (premium calls per day, tokens per day, monthly AUD budget for API keys). Safe defaults apply (20 premium calls per day). When a cap is reached the task falls back to the local model. In subscription mode the app never spends beyond the plan: on a usage-limit or rate-limit response it stops premium calls, falls back to local, queues the items for a premium retry after the reset and notifies the user. It never retries in a loop.
- **Visibility:** the dashboard shows usage against caps.

**Path to a product:** the same containers deploy to a cloud host later; SQLite swaps for PostgreSQL, and user accounts are added on top. Nothing in v1 needs rewriting.

## Visual identity

The app uses a three-colour palette: deep navy for calm, cream for readability, and coral only where the user needs to act.

| Colour | Hex | Used for |
| --- | --- | --- |
| Navy | #14213D | App background, sidebar, cards (slightly lighter tints) |
| Cream | #F4EDE0 | Main text on navy; light-mode background |
| Coral | #F25C54 (confirm exact value) | Primary buttons, Action Center badge and count, “needs your action” alerts |

**Rules**

- **Name and logo:** the product name is **HuntOver**; the logo wordmark is **HUNTØVER**, with the O drawn as a slashed Ø in coral. The slash reads as “hunt crossed out” (the search is over) and as a zero (zero searching left). The rest of the wordmark is cream on navy. Use plain “HuntOver” in text, code, repo names and URLs (huntover), since Ø is hard to type and search.
- **Coral is reserved for action.** Primary buttons (Finish application, Approve, Open in Action Center) and the Action Center count. If everything is coral, nothing stands out.
- **Buttons:** coral fill with navy text, rounded 12 px; secondary buttons are a cream outline.
- **Look:** navy background with a soft blurred coral and blue glow behind the dashboard header; cards are translucent navy with a thin cream border at low opacity.
- **Status colours** (tracker), muted to sit with the palette: Applied (cream), Waiting (soft blue), Interview (green), Offer (gold), Rejected and Closed (grey). Coral stays only for “needs action”.
- **Type:** one clean sans-serif (Inter), large light headings, small cream body text at good contrast.
- **Accessibility:** cream on navy passes contrast for all text; coral is never used for small body text on navy.

The reference image is mood only; the app’s layout, name and content are its own.

## Data, privacy and security

All personal data stays on the user’s PC; the app reads only what it needs, and he can wipe everything with one button.

- **Least access:** email access is read-only and limited to job-related messages (filters on known senders such as SEEK, LinkedIn, Indeed, ATS platforms, and replies to sent applications). Other mail is never stored.
- **Local storage:** database, CVs and generated documents sit in a local folder mounted into Docker; nothing is uploaded except the text sent to the Claude API for each task.
- **Secrets:** OAuth tokens and API keys are encrypted at rest and kept out of the code and GitHub (`.env` in `.gitignore`).
- **No passwords stored:** job-board and ATS sign-ins happen in the visible browser by the user; the app never stores account passwords.
- **Audit log:** every action the app takes (read, draft, fill, send) is logged with time and outcome.
- **Kill switch:** one setting pauses all scheduled runs; another revokes email access and deletes local data.
- **Per user from day one:** every record carries a user id and every query is scoped to the current user; email tokens and API keys are encrypted per user.
- **Before other users sign up:** sign-in screens, a privacy policy, consent screens and compliance with the Australian Privacy Principles.

## Roadmap

| Milestone | Deliverable |
| --- | --- |
| M0 | Project setup: repo, Docker Compose, FastAPI skeleton, database, profile vault |
| M1 | Tracker + email watcher (Gmail + Outlook, read-only) |
| M2 | Discovery + scoring + research + cover letters: clean job inbox, public ATS job boards with a company watchlist, fit scoring, cached company research, one-page .docx cover letters |
| M3 | Dashboard (React + Vite), Action Center UI, assisted apply |
| M4 | Autopilot: direct email applications (caps, spacing, bounces, no duplicates), daily target and progress digest, follow-ups in the original thread, analytics |

## Open decisions

- [x] Final name: HuntOver, written HuntØver in the logo (decided 21 Dec 2026).
- [x] Dashboard: React + Vite (TypeScript) (decided 22 Dec 2026).
- [x] AI default: local model through Ollama; premium Claude optional behind spend caps (decided 22 Dec 2026). Defaults: 20 premium calls per day.
- [ ] Which job-alert emails to set up on SEEK, LinkedIn, Indeed, Jora and game-industry boards, with which keywords.
- [ ] Which ATS portals to support first, after checking their terms.
- [ ] Whether and when to open it to other users (milestone M5).
