# Case study: first-touch automation for a fictional B2B seller

> **Fictional scenario.** "Northwind Flow", its sales team and all 100 leads are invented for this portfolio project.
> No real company, customer or outcome is described. Numbers below are either measured on the synthetic data in this
> repository or clearly marked as assumptions.

## Context
Northwind Flow (fictional) sells workflow-automation software to mid-market companies in Canada, the US and the UK.
Leads arrive from a website form, trade-show CSV exports and paid campaigns. Two sales development reps (SDRs) clean the
lists, decide whom to contact, write a first email and log everything in the CRM.

## Problem
* Lists contain duplicates and partial rows; reps merge them by hand.
* Prioritisation is subjective and cannot be explained to sales leadership.
* Consent is tracked in spreadsheets; contacting someone who opted out is a legal and reputational risk.
* CRM updates are retyped and sometimes duplicated when the CRM is slow.

## Solution design
1. **Intake** accepts CSV and webhook data and records problems per row instead of rejecting whole files.
2. **Deduplication** by normalised email and by name + company domain; later rows fill gaps.
3. **Explainable scoring** with written rules (fit 60 + interest 40) so every rank can be justified.
4. **Drafting** only for leads with recorded consent; a deterministic template in demo mode, an optional LLM later.
5. **Human approval** by a named reviewer before any external write.
6. **CRM outbox** with idempotency keys and bounded retries so outages neither lose nor duplicate writes.
7. **Follow-ups** scheduled in business days by tier.
8. **Dashboard** built only from stored records; conversion deliberately omitted until real outcomes exist.

## Implementation approach
Vertical slice first (import → score → draft → approve → mock CRM), then hardening: consent ledger and signed unsubscribe
links, fault injection for the mock CRM, HubSpot adapter contract tests, production-mode roles, n8n workflows checked
against a live n8n, Playwright tests of the main workflow, CI with secret scanning.

## Results on synthetic data (measured)
| Metric | Value | Method |
| --- | --- | --- |
| Rows processed | 100 → 84 valid leads, 12 duplicates merged, 4 invalid | Seed import of `leads_100.csv` |
| Processing time | 2.39 ms per row (server, median of 10) | `backend/scripts/benchmark.py` |
| Scoring vs synthetic rubric | Tier A precision 0.75, recall 0.375; A-or-B recall 1.0, precision 0.30; AUC 0.81 (n = 40, 8 positives) | `/api/scoring/evaluation` |
| CRM outage handling | Simulated 503 → retried; after recovery exactly 3 records, no duplicates | `test_crm.py`, e2e test |
| Consent | 0 drafts or CRM writes for unknown/withdrawn consent across all tests | `test_consent.py` |

## Expected benefits (assumptions, not results)
If an SDR spends ~3 minutes reviewing a generated draft instead of, say, ~10 minutes cleaning a row and writing an email
from scratch, the *capacity* released would be about 7 minutes per contacted lead. That is an estimate of time that could be
redirected, **not** a cash saving, and it has not been measured with real users. Conversion impact is unknown and can only be
established with an authorised trial (e.g. A/B against the manual process) and real outcome data.

## Risks
* Rule weights are uncalibrated; Tier A recall on the rubric is low (0.375), so good leads can land in Tier B.
* Consent rules are conservative technical checks, not legal advice.
* An LLM path, if enabled, could produce inappropriate text; mitigated by validation and mandatory human approval.
* HubSpot integration is untested against a live account.

## Validation methodology for a real pilot
1. Shadow mode: score real (consented) leads without acting; compare with SDR judgement for 4 weeks.
2. Calibrate weights on outcomes; report precision/recall with confidence intervals and sample sizes.
3. Run a time-and-motion sample of SDR minutes per lead before and after.
4. Only then measure conversion in a controlled, authorised trial.
