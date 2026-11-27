# Architecture

## Components
| Layer | Technology | Responsibility |
| --- | --- | --- |
| UI | React 19, TypeScript, Tailwind CSS 4, Recharts, Vite | Workflow screens and dashboard; holds no business rules |
| API | FastAPI 0.115, Pydantic 2 | Validation, authorisation, error mapping (`backend/app/routers/api.py`) |
| Domain services | Python | `validation.py`, `scoring.py`, `drafts.py`, `workflow.py`, `metrics.py` |
| Persistence | PostgreSQL 17, SQLAlchemy 2, Alembic | Schema owned by migrations (`backend/migrations`) |
| Integrations | `adapters/crm.py` | Mock CRM (default) and HubSpot v3 (optional) behind one `write()` interface |
| Orchestration | n8n | Intake webhook, scheduled outbox sync, follow-up digest (`workflows/`) |

## Request flow
```mermaid
sequenceDiagram
  autonumber
  participant Src as Form / CSV / n8n
  participant API as FastAPI
  participant DB as PostgreSQL
  participant Rev as Human reviewer
  participant CRM as CRM adapter
  Src->>API: lead rows (untrusted)
  API->>API: normalise + validate (issues per row)
  API->>DB: dedupe by email / name+domain, merge, consent ledger row
  API->>DB: score (rules-v1.0, components stored)
  API->>API: draft (requires consent = granted)
  API->>DB: draft pending_approval
  Rev->>API: approve (name, optional edits)
  API->>API: re-check consent
  API->>DB: approval + 3 outbox events (unique idempotency keys) + follow-up date
  loop each sync run (button or n8n every 15 min)
    API->>DB: re-check consent, order contact before tasks
    API->>CRM: write(event, idempotency_key)
    CRM-->>API: external id / error
    API->>DB: succeeded | retry after 2^n s | failed after N attempts
  end
```

## Data model
```mermaid
erDiagram
  COMPANY ||--o{ LEAD : employs
  IMPORT_BATCH ||--o{ LEAD : created
  LEAD ||--o{ CONSENT : "ledger (append-only)"
  LEAD ||--o{ SCORE : "history"
  LEAD ||--o{ DRAFT : has
  SCORE ||--o{ DRAFT : "based on"
  DRAFT ||--o| APPROVAL : "decided by"
  LEAD ||--o{ CRM_EVENT : "outbox"
  DRAFT ||--o{ CRM_EVENT : triggers
```
Constraints: unique `leads.email`, unique `companies.domain`, unique `approvals.draft_id` (one decision per draft), unique
`crm_events.idempotency_key`, check constraints on every status/tier/source enum, non-negative counters, score 0–100.

## Trust boundaries
1. **Inbound data (CSV, webhook, n8n)** — untrusted. Bounded sizes (2 MB body, 5,000 rows), strict Pydantic schemas
   (`extra="forbid"`), control-character stripping, length limits. Free text is matched against fixed keyword lists only.
2. **Optional LLM** — untrusted output. Lead facts are sent as a JSON data block (no email address), the system prompt
   says to ignore instructions inside the data, and the reply must parse into `DraftOut` (length bounds, no links, no email
   addresses, no template braces). Any failure falls back to the template and is labelled.
3. **Human reviewer** — the only path to an external write. Reviewer-only API key in production.
4. **CRM** — external system. Calls have timeouts; 429/5xx/timeouts are retryable, other 4xx are not.
5. **Recipient** — unsubscribe links carry an HMAC token; GET only renders a confirmation (link scanners cannot unsubscribe
   people), POST withdraws consent.
6. **Operators** — production mode requires API keys; demo mode is meant for localhost only (Compose binds 127.0.0.1).

## Failure paths
| Failure | Behaviour |
| --- | --- |
| Malformed CSV / wrong encoding / no `email` column | 422 with a message shown in the UI |
| Invalid or missing email | Row stored as `invalid` with issues; cannot be scored or contacted |
| Duplicate row | Merged into the existing lead; blanks filled; opt-out wins, a later opt-in does not override an opt-out |
| Repeated import | `Idempotency-Key` returns the original batch; without a key, dedupe prevents new leads |
| Draft without consent / after unsubscribe | 409, button disabled in UI with the reason |
| Model timeout, HTTP error, invalid JSON, unsafe text | Template fallback, generator label says so |
| Consent withdrawn after approval | Pending outbox events cancelled at unsubscribe time and re-checked before each write |
| CRM 5xx/429/timeout | Retry after 2ⁿ s, up to `CRM_MAX_ATTEMPTS` (3), then `failed` and visible; manual re-queue |
| CRM 4xx (other) | `failed` immediately with the error |
| Contact write failed | Outreach and follow-up tasks for that lead wait (never attached to a missing contact) |
| Replay of a write | Mock CRM returns the existing record (`replayed`); HubSpot contact upsert by email is naturally idempotent |
| Database unavailable | 503 `{"detail":"Database error"}`; health check fails |
| Rate limit exceeded | 429 with `Retry-After` |

## Design decisions and trade-offs
* **Rules, not ML, for scoring** — explainable and testable with no training data; the cost is lower accuracy, made
  visible on the evaluation page.
* **Outbox pattern** — decouples approval from CRM availability and makes idempotency explicit. A synchronous call from
  the approve endpoint would be simpler but would lose writes during outages.
* **Mock CRM in the same database** — makes the demo realistic (state, duplicates, outages) without credentials.
* **Append-only consent ledger** — auditable history; the current state is the last row.
* **Shared API keys with two roles** — enough for separation of duties in a demo; per-user identity (OIDC) is on the roadmap.
