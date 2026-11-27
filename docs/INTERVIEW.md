# Interview guide

How to talk about this project honestly: it was built with an AI coding assistant under my direction (see
[AI_ASSISTED_DEVELOPMENT.md](AI_ASSISTED_DEVELOPMENT.md)). I can explain the design choices and trade-offs below and
walk through the code, but I should not claim I typed every line myself.

**Why rules instead of a machine-learning model for scoring?**
There is no real outcome data to train on, and sales leadership needs to see *why* a lead ranks high. Rules give a full
per-point explanation and deterministic tests. The trade-off is accuracy: on the synthetic rubric Tier A recall is only
0.375, which the evaluation page shows openly. With real outcomes I would calibrate weights, or fit a logistic regression
and keep per-feature contributions for explainability.

**How do you prevent duplicate CRM records?**
An outbox table: each logical write gets a deterministic idempotency key (hash of lead, event type and draft) with a unique
constraint, so enqueuing twice is a no-op. The mock CRM stores records by that key and returns the existing one on replay;
for HubSpot, contacts are upserted by email. Remaining gap: HubSpot task creation is not idempotent on HubSpot's side, so a
crash between their response and our commit could duplicate a task — documented as a limitation.

**What happens when the CRM is down?**
Retryable errors (timeouts, 429, 5xx) schedule another attempt after 2ⁿ seconds, up to `CRM_MAX_ATTEMPTS`; then the event is
`failed` and visible for a human to re-queue. Tasks wait until their contact write succeeds. Non-retryable 4xx fail immediately.

**Where is the human in the loop, and why there?**
At the only external side effect: nothing reaches the CRM without a named reviewer approving a draft. Scoring and drafting
are cheap and reversible, so they are automated; the write to a system of record is not.

**How is consent handled?**
An append-only ledger per lead; current state = last row. Drafts need `granted`; consent is re-checked at approval and
before every CRM write. Unsubscribe links are HMAC-signed; GET only shows a confirmation so mail scanners cannot
unsubscribe people; POST withdraws. An opt-out in a later import always wins, and a later "yes" never overrides an opt-out.

**How do you treat prompt injection?**
Lead text is data. The scorer only matches fixed keyword lists. The template never copies free text. If the optional LLM
is enabled, facts are sent as a JSON block with an instruction to ignore embedded instructions, the lead's email is not
sent, and the output must pass a schema that rejects links, addresses and template braces — otherwise the template is
used. A human still approves.

**Why PostgreSQL and Alembic for a demo?**
Constraints (unique email, one approval per draft, unique idempotency keys) do real work in the design, and migrations make
the schema reproducible. A test compares the migrated schema with the models.

**How do you know the numbers on the dashboard are real?**
They are aggregates of stored rows; tests recompute them independently (e.g. tier counts vs. the lead list, cost-per-lead
formula). Cost per lead is labelled as an estimate with its inputs; conversion is not shown at all.

**What would you change for production?**
Per-user identity (OIDC) and audit of who approved what, a background worker instead of request-driven sync, distributed
rate limiting, HubSpot sandbox tests, data-retention jobs, legal review of consent rules, and calibration on real outcomes.
