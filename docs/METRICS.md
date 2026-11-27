# Metric definitions

| Metric | Definition | Source |
| --- | --- | --- |
| Valid leads | Lead rows with status ≠ `invalid` | `leads` |
| Duplicate rate | Σ duplicates merged ÷ Σ rows received (all import batches) | `import_batches` |
| Invalid rate | Σ invalid rows ÷ Σ rows received | `import_batches` |
| Import time per row | Σ batch `duration_ms` ÷ Σ rows received; server wall clock around validation, dedupe and writes | `import_batches` |
| Average score | Mean of each lead's latest score | `scores` |
| Approval rate | approved ÷ (approved + rejected) decisions | `approvals` |
| CRM status | Count of outbox events by status | `crm_events` |
| Follow-ups due | Leads with `follow_up_at ≤ now` | `leads` |
| Cost per lead (**estimate**) | (MONTHLY_TOOLING_COST + drafts × REVIEWER_MINUTES_PER_DRAFT ÷ 60 × REVIEWER_HOURLY_COST + drafts × LLM_COST_PER_DRAFT) ÷ valid leads | settings + counts |
| Scoring precision / recall | On `labeled_leads.csv`: TP ÷ predicted positive, TP ÷ actual positive at Tier A (≥ 65) and A-or-B (≥ 40); AUC = pairwise ranking accuracy | `metrics.evaluate_labeled` |
| Conversion | **Not computed.** Requires real, authorised outcomes | — |

## Capacity value vs. cash savings
Reviewer minutes saved are *capacity* that could be redirected, not money saved. Cash savings only occur if spend actually
changes (fewer contractor hours, cancelled tools). This app reports neither as realised; the cost-per-lead figure is an
assumption-driven estimate and is labelled as such everywhere it appears.

All arithmetic is plain Python on stored integers/floats, rounded only for display; there is no randomness.
