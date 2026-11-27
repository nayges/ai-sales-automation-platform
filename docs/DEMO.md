# Five-minute demo script

Setup before recording: API on 127.0.0.1:8110, UI on 127.0.0.1:5210, `python -m app.seed` **not** run (start empty).

| Time | Screen | Say / do |
| --- | --- | --- |
| 0:00–0:30 | Dashboard (empty) | "This is a sales-ops automation demo. Everything is synthetic; the banner says the CRM is simulated and drafts come from a deterministic template, so no AI key and no real emails." |
| 0:30–1:15 | Leads & intake | Click **Load 100 synthetic leads**. Point at the result: 84 new, 12 duplicates merged, 4 invalid. Click **Score all**. "Rows with problems are kept with structured issues instead of failing the whole file." |
| 1:15–2:00 | Lead detail | Filter consent = granted, open the top lead. Walk through the **score explanation**: fit points for industry, size, seniority, market; interest points for demo request, pages and keywords. "Every point is traceable to a rule." |
| 2:00–2:40 | Lead detail → Approval queue | Click **Draft outreach**. In the queue, show the personalised text and the unsubscribe footer. Enter a reviewer name, tweak a sentence, **Approve**. "Nothing is sent; approval queues three CRM writes." |
| 2:40–3:40 | CRM sync | Inject **1** failure, **Run sync**: the contact write fails with a simulated 503, the two tasks wait. **Retry now** → all succeeded; the simulated CRM shows exactly three records. "Idempotency keys mean retries never duplicate." |
| 3:40–4:15 | Consent | Open a withdrawn lead: drafting is disabled. On another lead, **Record unsubscribe**: its pending draft is cancelled and the ledger shows the new row. |
| 4:15–4:45 | Follow-ups / Evaluation | Follow-up date in business days. Evaluation page: precision/recall on a labelled synthetic set and the caveat that labels are synthetic. |
| 4:45–5:00 | Dashboard | Duplicate rate, approval rate, processing time, cost-per-lead estimate; "conversion is intentionally not shown without real outcomes." |
