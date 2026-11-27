# Benchmarks and test results

Every number here was produced by running the commands shown. Nothing is estimated unless labelled as such.

**Machine:** shared Linux VM (8 vCPU, 15 GB RAM), Linux 6.12, Python 3.13.5, Node 24, PostgreSQL 17 (local, same host),
Chromium from Playwright 1.65.1. Date: 2026-11-27 (America/Toronto). Other workloads were running on the same machine, so
timings are indicative only.

## Test suites
| Suite | Command | Result |
| --- | --- | --- |
| Backend (unit, API integration, consent, CRM, security, metrics, migrations) | `python -m pytest --cov=backend/app` | 87 passed, 0 failed · line coverage 97% (1488 statements, 50 missed) |
| End-to-end (Playwright, Chromium) | `npx playwright test sales.spec.ts` | 7 passed, 0 failed (≈9 s) |
| Frontend | `npm run lint && npm run build` | 0 lint errors, build succeeded |
| n8n live check | `workflows/live-check/run.sh` (n8n 1.123.102 CLI) | 10 passed, 0 failed — see `workflows/live-check/last-run.txt` |
| Secret scan | `gitleaks detect --source . --redact` (v8.24.3) | no leaks found |
| GitHub Actions | `.github/workflows/ci.yml` | [run 45943697911](https://github.com/nayges/ai-sales-automation-platform/actions/runs/45943697911): all 4 jobs passed (backend 87 passed / 97% coverage, frontend build, e2e 7 passed, gitleaks no leaks) |

Failures seen during development (fixed): a log field named `created` collided with a reserved `LogRecord` attribute;
approval relationship was stale after commit (fixed by assigning through the relationship); CRM tasks could be written
before their contact during a simulated outage (fixed: tasks now wait for the contact write).

## Performance (`backend/scripts/benchmark.py --runs 10`, real HTTP against uvicorn on 127.0.0.1)
The benchmark server ran with `RATE_LIMIT_PER_MINUTE=10000`; at the default 240/min the latency loop is rate limited by design.

| Measurement | median | p95 / max | n |
|---|---|---|---|
| Import 100-row CSV, client wall-clock (ms) | 244.4 | 294.0 (max) | 10 |
| Import 100-row CSV, server batch time (ms) | 239.3 | 288.7 (max) | 10 |
| → per row, server (ms) | 2.39 | | 10 |
| Score 84 valid leads (ms) | 111.0 | 155.8 (max) | 10 |
| One lead: draft + approve + CRM sync, 3 mock writes (ms) | 34.0 | 59.8 (max) | 10 |
| GET /api/pipeline (ms) | 31.9 | 43.9 | 50 |
| GET /api/leads (ms) | 12.2 | 14.1 | 50 |
| GET /api/scoring/evaluation (ms) | 4.4 | 5.3 | 50 |

Lead processing time = server batch time ÷ rows (validation, dedupe lookups, inserts, one commit). It excludes network
and human review time.

## Data-quality metrics (synthetic dataset, n = 100 rows)
* Duplicate rate 0.12 (12 rows merged: 8 exact, 4 name + domain) · invalid rate 0.04 · rows with ≥1 missing recommended field: 15
  (14 deliberately blanked + 1 free-mail lead with no company domain).

## Scoring precision (labelled synthetic set, n = 40, 8 positives)
| Threshold | Predicted positive | True positive | Precision | Recall |
| --- | --- | --- | --- | --- |
| Tier A (score ≥ 65) | 4 | 3 | 0.75 | 0.375 |
| Tier A or B (≥ 40) | 27 | 8 | 0.296 | 1.0 |

Precision@10 = 0.40 · ranking AUC = 0.809. **Limitations:** tiny sample; labels come from a rubric written by the same
author (AI-assisted) who wrote the scorer, so agreement is partly by construction; no confidence intervals are claimed
with n = 40. Not evidence of real-world performance.

## Cost per lead (estimate)
`(monthly tooling 300 + drafts × 3 min ÷ 60 × 45/h + drafts × model cost 0) ÷ valid leads`. With 84 valid leads and one
draft: 3.60 (currency units of the configured inputs). An assumption-driven estimate, not measured spend.

## Not measured
Conversion, reply rates, real SDR time savings, HubSpot latency, Docker image build/run, behaviour under concurrent load.
