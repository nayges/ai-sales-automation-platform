# n8n workflows

Three importable workflows (n8n 1.x). They orchestrate; all business rules (validation, dedupe, consent,
approval, idempotency, retries) stay in the API, so a misconfigured workflow cannot bypass them.

| File | Trigger | What it does |
| --- | --- | --- |
| `01-lead-intake-webhook.json` | `POST /webhook/sales-lead` | Forwards a lead to `POST /api/leads/webhook` (with `X-Webhook-Secret`) and returns the API's status and import summary. |
| `02-scheduled-crm-sync.json` | every 15 min, or `POST /webhook/sales-crm-sync` | Calls `POST /api/crm/sync` once. The outbox only contains writes a reviewer approved. |
| `03-follow-up-digest.json` | weekdays 08:00, or `GET /webhook/sales-follow-up-digest` | Reads `GET /api/follow-ups` and builds a digest of due follow-ups for the team. Sends nothing to leads. |

## Setup
1. Set the n8n environment variable `SALES_API_URL` (Docker Compose: `http://backend:8110`) and `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`.
2. Create two **Header Auth** credentials: `X-API-Key` = operator key, `X-Webhook-Secret` = `WEBHOOK_SECRET`. In demo mode any value works.
3. Import the JSON files, select the credentials in the HTTP nodes, activate.

`build_workflows.py` regenerates the JSON (stable node ids).

## Validation
`live-check/run.sh` imports the workflows into a throw-away n8n user folder, starts n8n on port 5290 and drives all three
against the running API (demo mode). Latest output: [`live-check/last-run.txt`](live-check/last-run.txt).
It was run with the n8n **1.123.102** npm CLI. The Compose file pins the matching `n8nio/n8n:1.123.102` image, which was
**not** started here (no Docker on the build machine).
