# Portfolio material

**Repository description (GitHub):** Lead intake, dedupe, explainable scoring, human-approved outreach drafts and idempotent CRM sync (FastAPI, React, PostgreSQL, n8n). Demo mode with mock CRM, no API key.

**Topics:** sales-automation, revops, lead-scoring, fastapi, react, typescript, postgresql, n8n, crm-integration, human-in-the-loop, explainable-ai, portfolio-project

## Portfolio blurb
A sales-operations automation platform that turns messy inbound leads into prioritised, consent-checked outreach. It
validates and deduplicates CSV/webhook leads, scores them with an explainable rules model, drafts personalised emails that a
human must approve, and synchronises approved work to a CRM through an idempotent outbox with retries. Runs fully offline
with synthetic data and a simulated CRM; built with AI-assisted development and verified by 87 backend tests, 7 browser
tests and CI.

## LinkedIn project description
Built (with an AI coding assistant) a portfolio Sales/RevOps automation app: FastAPI + PostgreSQL + React + n8n. Leads are
validated, deduplicated and scored with transparent rules; outreach drafts require consent and a named human approval;
approved CRM writes go through an idempotent outbox with retries. All metrics come from stored records; conversion is
deliberately not claimed. Synthetic data only.

## Resume bullets (truthful to what is implemented)
* Directed the AI-assisted build of a FastAPI/PostgreSQL lead pipeline that validates and deduplicates CSV and webhook leads
  (12 of 100 synthetic rows merged, 2.4 ms per row measured) and scores them with an explainable 100-point rules model.
* Designed a human-in-the-loop outreach flow with an append-only consent ledger, HMAC-signed unsubscribe links and an
  idempotent CRM outbox with bounded exponential-backoff retries, verified by 87 pytest and 7 Playwright tests in CI.
* Integrated n8n workflows (lead intake, scheduled CRM sync, follow-up digest) validated against a live n8n instance, and a
  React/Recharts dashboard whose every metric is derived from stored records.
