# AI Sales Automation Platform

Lead intake → validation & deduplication → explainable scoring → personalised outreach draft → **human approval** →
idempotent CRM synchronisation → follow-up scheduling → pipeline dashboard.

A portfolio project demonstrating Sales and Revenue Operations automation with FastAPI, React, PostgreSQL and n8n.
It runs completely offline in **demo mode**: synthetic leads, a **simulated CRM** (mock adapter) and a **deterministic
template** for drafts — no paid API key, no AI model, nothing emailed. The seller "Northwind Flow" and every lead and
company are fictional.

![Pipeline dashboard](screenshots/01-pipeline-dashboard.png)

> Status: working vertical slice with tests and CI. Not production-validated. See [Known limitations](#known-limitations).

## Contents
[Problem](#business-problem) · [Solution](#solution) · [Features](#features) · [Screenshots](#screenshots) · [Setup](#setup) ·
[Demo](#demo) · [Architecture](#architecture) · [API](#api) · [Data provenance](#data-provenance) · [Tests](#tests) ·
[Metrics](#business-and-technical-metrics) · [Security](#security) · [Limitations](#known-limitations) · [Roadmap](#roadmap) ·
[AI-assisted development](#ai-assisted-development)

## Business problem
Inbound B2B leads arrive from forms, events and ad platforms in inconsistent shapes. Sales development reps spend time
cleaning duplicates, guessing which leads matter, writing first-touch emails and copying everything into the CRM — and the
riskiest part (contacting people who never opted in, or who unsubscribed) is often a manual check.

## Solution
A small service that does the repetitive work deterministically and leaves judgement to people:

* every inbound row is validated and **deduplicated** (exact email, and same name at the same company domain);
* each lead gets an **explainable score** — every point is attributed to a written rule;
* drafts are generated only for leads with **recorded consent**, and every draft carries a signed unsubscribe link;
* nothing reaches the CRM until a **named reviewer approves** the draft; consent is re-checked at approval and again right
  before each CRM write;
* CRM writes go through an **outbox** with unique idempotency keys, bounded retries and exponential backoff;
* follow-ups are scheduled in business days and pushed to the CRM as tasks;
* the dashboard shows only numbers computed from stored records. **Conversion is not reported**, because it can only be
  measured from real, authorised sales outcomes.

## Features
| Brief requirement | Implementation |
| --- | --- |
| Lead intake from CSV / webhook | `POST /api/leads/import` (multipart CSV), `POST /api/leads/import/json`, `POST /api/leads/webhook` (shared secret outside demo); n8n intake workflow; optional `Idempotency-Key` header |
| Deduplicate and validate | Normalisation (case, whitespace, control characters, lengths), email/domain/country/number checks, free-mail detection, structured issues per row; duplicates merged and missing fields filled from later rows |
| Explainable scoring | Rules model `rules-v1.0`: company fit 0–60 (industry, size band, seniority, market, business email) + expressed interest 0–40 (demo request, engagement, intent keywords, negative signals); tiers A/B/C; full component breakdown stored per score |
| Draft personalised outreach | Deterministic template (default) using company, industry, title and detected intent; optional OpenAI-compatible model with JSON-schema validation and fallback |
| Human approval | Approval queue UI; reviewer name required, edits recorded, rejection needs a comment, decisions are final; reviewer-only API key in production |
| CRM synchronisation | Outbox (`crm_events`) with idempotency keys, ordered writes (tasks wait for their contact), 2ⁿ s backoff, `CRM_MAX_ATTEMPTS`, manual re-queue; mock CRM (default) and optional HubSpot v3 adapter |
| Follow-up scheduling | +2/+3/+5 business days by tier on approval; `schedule_follow_up` CRM task; follow-ups page and n8n digest |
| Pipeline dashboard | Stages, tiers, score histogram, consent split, duplicate rate, approval rate, CRM status, processing time, cost-per-lead estimate |
| Data model | `Lead, Company, Consent, Score, Draft, Approval, CRMEvent` (+ `ImportBatch`, mock CRM tables) with UUIDs, timestamps, check/unique constraints, FKs; Alembic migration `0001` |
| Consent and unsubscribe | Append-only consent ledger; HMAC-signed unsubscribe link (GET shows a confirmation, POST acts); unsubscribe cancels pending drafts/CRM writes and queues a CRM consent update; an opt-out in any later import wins |

## Screenshots
All screenshots were captured from the running app by `tests/e2e/screenshots.spec.ts` (seeded synthetic demo).

| | |
| --- | --- |
| ![Leads](screenshots/02-leads-intake.png) Leads & intake | ![Score explanation](screenshots/03-lead-score-explanation.png) Score explanation |
| ![Approval queue](screenshots/04-approval-queue.png) Approval queue | ![CRM sync](screenshots/05-crm-sync-retries.png) CRM sync with simulated outage and retries |
| ![Evaluation](screenshots/07-scoring-evaluation.png) Scoring evaluation | ![Consent blocked](screenshots/09-consent-blocked.png) Outreach blocked after opt-out |
| ![Follow-ups](screenshots/06-follow-ups.png) Follow-ups | ![Mobile](screenshots/10-mobile-dashboard.png) Mobile layout |

## Setup
Requirements: Python 3.12+, Node 22+, PostgreSQL 15+ (developed against 17). Docker is optional.

### Option A — Docker Compose
```bash
cp .env.example .env            # set POSTGRES_PASSWORD
docker compose up --build       # UI http://localhost:8081 · API docs http://localhost:8110/docs
docker compose exec backend python -m app.seed
```
> The Compose file was written for this project but **was not run** on the build machine (no Docker available there).
> Everything else below was run and tested.

### Option B — local processes (Linux / macOS)
```bash
createdb sales                                  # or: psql -c "CREATE DATABASE sales"
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/sales
python -m app.seed                              # runs migrations, loads 100 synthetic leads, scores them
uvicorn app.main:app --host 127.0.0.1 --port 8110
# second terminal
cd frontend && npm ci && npm run dev            # http://127.0.0.1:5210
```

### Option B — local processes (Windows PowerShell)
```powershell
cd backend
py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@localhost:5432/sales"
python -m app.seed
uvicorn app.main:app --host 127.0.0.1 --port 8110
# second terminal
cd frontend; npm ci; npm run dev
```
Migrations run automatically on API start-up and in the seed command (`alembic upgrade head`); you can also run
`alembic upgrade head` from `backend/`. Configuration is documented in [`.env.example`](.env.example).

## Demo
1. Open the UI → **Leads & intake** → *Load 100 synthetic leads* → *Score all unscored*.
2. Filter consent = granted, open the top lead, read the **score explanation**, click *Draft outreach*.
3. **Approval queue** → edit if you like, enter a reviewer name, *Approve*. Three CRM writes are queued.
4. **CRM sync** → *Inject failures* (1) → *Run sync*: the contact write fails with a simulated 503, the two tasks wait.
   *Retry now* → all three succeed; the simulated CRM holds exactly three records.
5. Open a lead with consent = withdrawn → outreach is blocked. Use *Record unsubscribe* on another lead → its pending draft is cancelled.
6. **Pipeline dashboard** and **Scoring evaluation** show the derived metrics.

A timed five-minute script is in [docs/DEMO.md](docs/DEMO.md).

## Architecture
```mermaid
flowchart LR
  subgraph IN[Untrusted inputs]
    CSV[CSV upload]
    WH[Webhook / n8n]
    RCPT[Recipient clicks unsubscribe]
  end
  CSV --> V[Validate & normalise]
  WH -->|X-Webhook-Secret| V
  V --> D[Deduplicate & merge] --> DB[(PostgreSQL)]
  DB --> S[Explainable scoring]
  S --> G[Draft generator<br/>template or optional LLM]
  G -->|consent = granted| Q[Approval queue]
  Q -->|named reviewer| O[CRM outbox<br/>idempotency keys]
  O -->|retry + backoff| CRM[(Mock CRM / HubSpot)]
  O --> F[Follow-up schedule]
  DB --> R[Pipeline dashboard]
  RCPT -->|HMAC token| C[Consent ledger] --> O
```
Trust boundaries, failure paths and design decisions: [ARCHITECTURE.md](ARCHITECTURE.md).

## API
Interactive OpenAPI docs at `http://127.0.0.1:8110/docs`; the exported spec is [docs/openapi.json](docs/openapi.json).

| Method & path | Purpose |
| --- | --- |
| `POST /api/leads/import` · `/import/json` · `/webhook` | Intake (CSV multipart / JSON list / single lead) |
| `GET /api/leads` · `GET /api/leads/{id}` | List with filters (`status`, `tier`, `consent`, `q`) / full detail |
| `POST /api/leads/{id}/score` · `POST /api/leads/score-all` | Score (appends to score history) |
| `GET /api/scoring/model` · `GET /api/scoring/evaluation` | Rules and labelled-set evaluation |
| `POST /api/leads/{id}/drafts` | Draft outreach (409 without consent; idempotent per lead) |
| `GET /api/drafts` · `POST /api/drafts/{id}/approve` · `/reject` | Approval queue (reviewer role) |
| `POST /api/crm/sync` · `GET /api/crm/events` · `POST /api/crm/events/{id}/retry` | Outbox processing |
| `GET /api/follow-ups` · `GET /api/pipeline` | Follow-ups and dashboard metrics |
| `POST /api/leads/{id}/unsubscribe` · `/consent` · `GET/POST /api/unsubscribe` | Consent |
| `POST /api/demo/load` · `/reset` · `/crm-faults` | Demo-mode helpers (404 in production) |

Errors are JSON: `{"detail": "...", "errors": [...]}` with 401/403/404/409/413/422/429/503 as appropriate.

## Data provenance
* `sample-data/leads_100.csv` — 100 synthetic rows from `backend/scripts/generate_sample_data.py` (fixed seed): 84 unique
  leads, 8 exact duplicates (case/whitespace variants), 4 near-duplicates (same person + domain, different mailbox),
  4 invalid rows (2 missing, 2 malformed email), 14 rows with a deliberately removed field, mixed consent, two
  prompt-injection strings in free text, four free-mail addresses. Company domains use the reserved `.example` TLD.
* `sample-data/labeled_leads.csv` — 40 separately generated synthetic leads labelled with a written rubric (see
  [sample-data/README.md](sample-data/README.md)). The rubric was written by the project author with AI assistance; it is
  **not** real sales data.
* No real customer, prospect or employer data is included.

## Tests
| Suite | Command | Latest local result |
| --- | --- | --- |
| Backend unit + API integration + security + migrations (pytest, real PostgreSQL) | `python -m pytest --cov=backend/app` (repo root) | **87 passed**, 97% line coverage |
| End-to-end browser (Playwright, Chromium) | `cd tests/e2e && npm ci && npx playwright test sales.spec.ts` | **7 passed** |
| Frontend lint + type-check + build | `cd frontend && npm run lint && npm run build` | passed |
| n8n live check | `workflows/live-check/run.sh` | **10/10 checks passed** (n8n 1.123.102) |
| Secret scan | `gitleaks detect --source . --redact` | no leaks found |
| GitHub Actions CI | backend, frontend, e2e, secret-scan jobs | all green ([run 45943697911](https://github.com/nayges/ai-sales-automation-platform/actions/runs/45943697911)) |

Details, CI run and measurement method: [BENCHMARKS.md](BENCHMARKS.md).

## Business and technical metrics
Measured on the synthetic dataset (details and caveats in [BENCHMARKS.md](BENCHMARKS.md)):

* **Lead processing time** — 2.39 ms per row server-side for validation + dedupe + writes (median of 10 imports of 100 rows).
* **Duplicate rate** — 12% of rows (12/100), all merged; invalid rate 4%.
* **Scoring precision** — on the 40-row labelled synthetic set: Tier A precision 0.75 (recall 0.375); Tier A-or-B recall 1.0
  with precision 0.30; ranking AUC 0.81. These numbers show agreement with a synthetic rubric, not real-world precision.
* **Cost per lead** — an *estimate* from configured assumptions (tooling + reviewer minutes + model cost), shown with its formula.
* **Conversion** — not measured; requires real authorised trials.

Estimated reviewer capacity is not realised cash savings; see [docs/METRICS.md](docs/METRICS.md).

## Security
Summary (full detail in [SECURITY.md](SECURITY.md)): demo mode binds to 127.0.0.1; production mode requires role-scoped API
keys (operator vs reviewer) and a webhook secret, and refuses to start with the demo unsubscribe key; rate limiting, body
size limits, strict security headers; all inbound text is treated as untrusted data (never as instructions); optional model
output is schema-validated and rejected if it contains links, addresses or template braces; structured JSON logs redact emails
and bearer tokens; CRM writes require human approval and are idempotent; no secrets in Git (gitleaks in CI).

## Known limitations
* Docker Compose and the backend/frontend Dockerfiles were not executed (no Docker on the build machine).
* The HubSpot adapter has never been called against a real HubSpot account; it is covered only by tests with a mocked
  HTTP transport. Only contact upserts are idempotent on HubSpot's side; task creation relies on the outbox, so a crash
  between HubSpot's response and the database commit could create a duplicate task.
* The optional LLM draft path was tested only with a mocked HTTP endpoint; no real model was called.
* Scoring weights are hand-written rules evaluated against a synthetic rubric written by the same author; they need
  calibration on real, consented historical outcomes before being trusted.
* Business-day scheduling ignores public holidays. The rate limiter is in-memory (single instance).
* Consent handling is a technical aid, not legal advice; CASL/GDPR/CAN-SPAM obligations need review by the operator.
* No email is ever sent by the app; approved drafts become CRM tasks for a human rep.

## Roadmap
Calibrate scoring on real outcomes (with consent) and track drift · HubSpot sandbox test run · Salesforce adapter ·
per-user accounts (OIDC) instead of shared keys · background worker for the outbox · holiday calendars · A/B tests of
templates measured only with real, authorised replies.

## Portfolio notes
* **Repository description:** Lead intake, dedupe, explainable scoring, human-approved outreach drafts and idempotent CRM sync (FastAPI, React, PostgreSQL, n8n). Demo mode with mock CRM, no API key.
* **Topics:** `sales-automation` `revops` `lead-scoring` `fastapi` `react` `typescript` `postgresql` `n8n` `crm-integration` `human-in-the-loop` `explainable-ai` `portfolio-project`
* Resume bullets, a portfolio blurb and an interview guide: [docs/PORTFOLIO.md](docs/PORTFOLIO.md), [docs/INTERVIEW.md](docs/INTERVIEW.md).

## AI-assisted development
This repository was produced with substantial help from an AI coding assistant working under the owner's direction:
it wrote most of the code, tests and documentation, ran the test suites and captured the screenshots. The owner chose
the project, reviewed the result and is responsible for it. See [docs/AI_ASSISTED_DEVELOPMENT.md](docs/AI_ASSISTED_DEVELOPMENT.md).

## License
MIT — see [LICENSE](LICENSE).
