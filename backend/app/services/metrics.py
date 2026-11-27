"""Pipeline metrics. Every number is computed from database records with plain arithmetic.

Cost per lead is an *estimate* from configured assumptions (tooling, reviewer time, model cost);
it is not an invoice. Conversion is intentionally not reported: it can only be measured from
real, authorised sales outcomes, which this demo does not have.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import LEAD_STATUSES, Approval, CRMEvent, Draft, ImportBatch, Lead, Score
from .scoring import TIER_A_MIN, TIER_B_MIN, score_lead
from .validation import normalize_row


def _latest_scores(session: Session):
    sub = select(Score.lead_id, func.max(Score.created_at).label("mx")).group_by(Score.lead_id).subquery()
    return session.scalars(select(Score).join(sub, (Score.lead_id == sub.c.lead_id) & (Score.created_at == sub.c.mx))).all()


def pipeline(session: Session, settings: Settings) -> dict:
    status_counts = dict(session.execute(select(Lead.status, func.count()).group_by(Lead.status)).all())
    total = sum(status_counts.values())
    scores = _latest_scores(session)
    tiers = {"A": 0, "B": 0, "C": 0}
    hist = [0] * 10
    for s in scores:
        tiers[s.tier] += 1
        hist[min(int(s.total // 10), 9)] += 1
    batches = session.scalars(select(ImportBatch)).all()
    rows = sum(b.rows_received for b in batches)
    dups = sum(b.duplicates for b in batches)
    invalid = sum(b.invalid for b in batches)
    missing = sum(b.with_missing_fields for b in batches)
    dur = sum(b.duration_ms for b in batches)
    drafts_total = session.scalar(select(func.count()).select_from(Draft)) or 0
    pending = session.scalar(select(func.count()).select_from(Draft).where(Draft.status == "pending_approval")) or 0
    decisions = dict(session.execute(select(Approval.decision, func.count()).group_by(Approval.decision)).all())
    crm = dict(session.execute(select(CRMEvent.status, func.count()).group_by(CRMEvent.status)).all())
    now = datetime.now(timezone.utc)
    follow_due = session.scalar(select(func.count()).select_from(Lead).where(Lead.follow_up_at.is_not(None), Lead.follow_up_at <= now)) or 0
    follow_sched = session.scalar(select(func.count()).select_from(Lead).where(Lead.follow_up_at.is_not(None))) or 0
    consent = {"granted": 0, "withdrawn": 0, "unknown": 0}
    for lead in session.scalars(select(Lead)).all():
        consent[lead.consent_status] += 1
    sources = dict(session.execute(select(Lead.source, func.count()).group_by(Lead.source)).all())

    valid_leads = total - status_counts.get("invalid", 0)
    reviewer_cost = drafts_total * settings.reviewer_minutes_per_draft / 60 * settings.reviewer_hourly_cost
    model_cost = drafts_total * settings.llm_cost_per_draft
    cost_total = settings.monthly_tooling_cost + reviewer_cost + model_cost
    return {
        "generated_at": now.isoformat(),
        "data_label": "synthetic demo data" if session.scalar(select(func.count()).select_from(Lead).where(Lead.is_synthetic.is_(False))) == 0 else "contains non-synthetic records",
        "totals": {"leads": total, "valid_leads": valid_leads, "rows_received": rows, "duplicates_merged": dups, "invalid_rows": invalid,
                   "rows_with_missing_fields": missing,
                   "duplicate_rate": round(dups / rows, 4) if rows else None,
                   "invalid_rate": round(invalid / rows, 4) if rows else None},
        "stages": [{"stage": s, "count": status_counts.get(s, 0)} for s in LEAD_STATUSES],
        "tiers": tiers,
        "score_histogram": [{"bucket": f"{i * 10}-{i * 10 + 9}", "count": c} for i, c in enumerate(hist)],
        "average_score": round(sum(s.total for s in scores) / len(scores), 1) if scores else None,
        "drafts": {"total": drafts_total, "pending_approval": pending, "approved": decisions.get("approved", 0), "rejected": decisions.get("rejected", 0),
                   "approval_rate": round(decisions.get("approved", 0) / sum(decisions.values()), 4) if decisions else None},
        "crm": {k: crm.get(k, 0) for k in ("pending", "succeeded", "failed", "cancelled")},
        "follow_ups": {"scheduled": follow_sched, "due_now": follow_due},
        "consent": consent,
        "sources": sources,
        "processing": {
            "import_ms_total": round(dur, 2),
            "import_ms_per_row": round(dur / rows, 3) if rows else None,
            "method": "Server-side wall-clock time of import batches (validation + dedupe + DB writes), divided by rows received.",
        },
        "cost_per_lead": {
            "value": round(cost_total / valid_leads, 2) if valid_leads else None,
            "is_estimate": True,
            "formula": "(monthly tooling cost + drafts x reviewer minutes / 60 x reviewer hourly cost + drafts x model cost per draft) / valid leads",
            "inputs": {"monthly_tooling_cost": settings.monthly_tooling_cost, "reviewer_minutes_per_draft": settings.reviewer_minutes_per_draft,
                       "reviewer_hourly_cost": settings.reviewer_hourly_cost, "llm_cost_per_draft": settings.llm_cost_per_draft,
                       "drafts": drafts_total, "valid_leads": valid_leads},
            "note": "Estimated capacity cost, not realised cash spend. Assumes all leads fall in one monthly period.",
        },
        "conversion": {"value": None, "note": "Not measured. Conversion requires observed outcomes from real, authorised sales trials."},
    }


def evaluate_labeled(path: Path) -> dict:
    """Rank a labelled synthetic set with the scorer and report precision/recall at tier thresholds."""
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    items = []
    for r in rows:
        n = normalize_row(r)
        s = score_lead(industry=n.industry, employees=n.employees, title=n.title, country=n.country, email=n.email,
                       demo_requested=n.demo_requested, pages_visited=n.pages_visited, interest_text=n.interest_text)
        items.append({"ref": r.get("external_ref"), "company": n.company, "title": n.title, "score": s.total, "tier": s.tier,
                      "label": int(r["label_qualified"]), "rationale": r.get("label_rationale", "")})
    items.sort(key=lambda x: -x["score"])
    positives = sum(i["label"] for i in items)

    def at(threshold: float) -> dict:
        pred = [i for i in items if i["score"] >= threshold]
        tp = sum(i["label"] for i in pred)
        return {"threshold": threshold, "predicted_positive": len(pred), "true_positive": tp,
                "precision": round(tp / len(pred), 4) if pred else None, "recall": round(tp / positives, 4) if positives else None}

    k = min(10, len(items))
    top = items[:k]
    # Pairwise ranking accuracy (equivalent to ROC AUC with ties counted as 0.5).
    pos = [i["score"] for i in items if i["label"]]
    neg = [i["score"] for i in items if not i["label"]]
    pairs = len(pos) * len(neg)
    auc = sum(1.0 if p > q else 0.5 if p == q else 0.0 for p in pos for q in neg) / pairs if pairs else None
    return {
        "dataset": path.name, "sample_size": len(items), "positives": positives,
        "tier_a": at(TIER_A_MIN), "tier_a_or_b": at(TIER_B_MIN),
        "precision_at_10": round(sum(i["label"] for i in top) / k, 4) if k else None,
        "ranking_auc": round(auc, 4) if auc is not None else None,
        "items": items,
        "caveat": "Labels are synthetic and were assigned with a written rubric by the project author (AI-assisted), "
                  "not by real sales outcomes. Results show the scorer agrees with that rubric; they are not evidence of real-world precision.",
    }
