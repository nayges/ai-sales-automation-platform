"""Lead workflow: intake -> validation/dedupe -> scoring -> draft -> approval -> CRM outbox -> follow-up.

Business rules enforced here (not in the UI):
* Outreach drafts require current consent == granted; unsubscribed/invalid leads are blocked.
* Consent is re-checked at approval time and again immediately before each CRM write.
* CRM writes happen only for drafts a named human reviewer approved, through an outbox with
  unique idempotency keys and bounded retries with exponential backoff.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..adapters.crm import CRMError, get_adapter
from ..config import Settings
from ..models import Approval, Company, Consent, CRMEvent, Draft, ImportBatch, Lead, Score
from . import drafts as draft_service
from .scoring import score_lead
from .validation import normalize_row

log = logging.getLogger("sales.workflow")
FOLLOW_UP_DAYS_BY_TIER = {"A": 2, "B": 3, "C": 5}


class WorkflowError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.status_code = status_code


def now() -> datetime:
    return datetime.now(timezone.utc)


def add_business_days(start: datetime, days: int) -> datetime:
    """Add business days (Mon-Fri). Public holidays are not modelled (documented limitation)."""
    d = start
    added = 0
    while added < days:
        d += timedelta(days=1)
        if d.weekday() < 5:
            added += 1
    return d


# --------------------------------------------------------------------------- intake
def _fill_blanks(target, values: dict) -> bool:
    changed = False
    for k, v in values.items():
        if v not in (None, "", 0, False) and getattr(target, k) in (None, "", 0, False):
            setattr(target, k, v)
            changed = True
    return changed


def _company_for(session: Session, n) -> Company | None:
    if not (n.domain or n.company):
        return None
    company = session.scalar(select(Company).where(Company.domain == n.domain)) if n.domain else None
    if company is None and not n.domain:
        company = session.scalar(select(Company).where(func.lower(Company.name) == n.company.lower(), Company.domain.is_(None)))
    if company is None:
        company = Company(name=n.company or n.domain, domain=n.domain, industry=n.industry, employee_count=n.employees, country=n.country)
        session.add(company)
        session.flush()
    else:
        _fill_blanks(company, {"industry": n.industry, "employee_count": n.employees, "country": n.country})
    return company


def import_rows(session: Session, rows: list[dict], *, source: str, idempotency_key: str | None = None,
                is_synthetic: bool = True) -> ImportBatch:
    """Validate, deduplicate and store a batch. Returns the (possibly replayed) ImportBatch."""
    if idempotency_key:
        existing = session.scalar(select(ImportBatch).where(ImportBatch.idempotency_key == idempotency_key))
        if existing:
            return existing
    started = time.perf_counter()
    batch = ImportBatch(source=source, rows_received=len(rows), idempotency_key=idempotency_key, is_synthetic=is_synthetic)
    session.add(batch)
    session.flush()
    by_email: dict[str, Lead] = {}
    by_name: dict[tuple, Lead] = {}
    for raw in rows:
        n = normalize_row(raw)
        if any(i["code"] == "missing_fields" for i in n.issues):
            batch.with_missing_fields += 1
        existing = None
        if n.email:
            existing = by_email.get(n.email) or session.scalar(select(Lead).where(Lead.email == n.email))
        if existing is None and n.dedupe_name_key:
            existing = by_name.get(n.dedupe_name_key)
            if existing is None:
                fn, ln = n.first_name.lower(), n.last_name.lower()
                existing = session.scalar(
                    select(Lead).join(Company).where(func.lower(Lead.first_name) == fn, func.lower(Lead.last_name) == ln,
                                                     Company.domain == n.dedupe_name_key[1]))
        if existing is not None and n.valid:
            batch.duplicates += 1
            existing.duplicate_count += 1
            _fill_blanks(existing, {"first_name": n.first_name, "last_name": n.last_name, "title": n.title,
                                    "interest_text": n.interest_text, "pages_visited": n.pages_visited, "demo_requested": n.demo_requested})
            if existing.company is None:
                existing.company = _company_for(session, n)
            elif existing.company:
                _fill_blanks(existing.company, {"industry": n.industry, "employee_count": n.employees, "country": n.country})
            # A withdrawal always wins; a new grant only applies if nothing was recorded before.
            current = existing.consent_status
            if n.consent == "withdrawn" and current != "withdrawn":
                existing.consents.append(Consent(status="withdrawn", basis="duplicate_import", evidence=f"{source} batch {batch.id}"))
                _suppress(session, existing, reason="withdrawn in duplicate import")
            elif n.consent == "granted" and current == "unknown":
                existing.consents.append(Consent(status="granted", basis="form_opt_in", evidence=f"{source} batch {batch.id}"))
            existing.validation_issues = existing.validation_issues + [
                {"field": "record", "code": "duplicate_merged", "message": f"Duplicate row merged from {source} batch", "severity": "info"}]
            if n.email:
                by_email[n.email] = existing
            continue
        lead = Lead(
            batch_id=batch.id, source=source, email=n.email, first_name=n.first_name, last_name=n.last_name, title=n.title,
            interest_text=n.interest_text, pages_visited=n.pages_visited, demo_requested=n.demo_requested,
            external_ref=n.external_ref, validation_issues=n.issues, status="new" if n.valid else "invalid", is_synthetic=is_synthetic,
        )
        lead.company = _company_for(session, n)
        lead.consents.append(Consent(status=n.consent, basis="form_opt_in" if n.consent == "granted" else ("form_opt_out" if n.consent == "withdrawn" else "not_provided"),
                                     evidence=f"{source} batch {batch.id}"))
        if n.consent == "withdrawn" and n.valid:
            lead.status = "unsubscribed"
        session.add(lead)
        session.flush()
        if not n.valid:
            batch.invalid += 1
        else:
            batch.leads_created += 1
            if n.email:
                by_email[n.email] = lead
            if n.dedupe_name_key:
                by_name[n.dedupe_name_key] = lead
    batch.duration_ms = round((time.perf_counter() - started) * 1000, 2)
    session.commit()
    log.info("import batch processed", extra={"batch_id": batch.id, "rows": batch.rows_received, "leads_created": batch.leads_created,
                                              "duplicates": batch.duplicates, "invalid": batch.invalid, "duration_ms": batch.duration_ms})
    return batch


# --------------------------------------------------------------------------- scoring
def score(session: Session, lead: Lead) -> Score:
    if lead.status == "invalid":
        raise WorkflowError("Invalid leads cannot be scored; fix the email address and re-import", 422)
    c = lead.company
    result = score_lead(industry=c.industry if c else None, employees=c.employee_count if c else None, title=lead.title,
                        country=c.country if c else None, email=lead.email, demo_requested=lead.demo_requested,
                        pages_visited=lead.pages_visited, interest_text=lead.interest_text)
    s = Score(lead_id=lead.id, total=result.total, fit_score=result.fit_score, interest_score=result.interest_score,
              tier=result.tier, components=result.components, model_version=result.model_version)
    lead.scores.append(s)
    if lead.status == "new":
        lead.status = "scored"
    session.commit()
    return s


def score_all(session: Session) -> int:
    leads = session.scalars(select(Lead).options(selectinload(Lead.company), selectinload(Lead.scores))
                            .where(Lead.status.notin_(["invalid"]))).all()
    n = 0
    for lead in leads:
        if not lead.scores:
            score(session, lead)
            n += 1
    return n


# --------------------------------------------------------------------------- drafts & approvals
def unsubscribe_token(settings: Settings, lead_id: str) -> str:
    return hmac.new(settings.unsubscribe_secret.get_secret_value().encode(), lead_id.encode(), hashlib.sha256).hexdigest()[:32]


def verify_unsubscribe_token(settings: Settings, lead_id: str, token: str) -> bool:
    return hmac.compare_digest(unsubscribe_token(settings, lead_id), token or "")


def _require_contactable(lead: Lead, action: str) -> None:
    if lead.status == "invalid":
        raise WorkflowError(f"Cannot {action}: lead record is invalid", 422)
    if lead.status == "unsubscribed" or lead.consent_status == "withdrawn":
        raise WorkflowError(f"Cannot {action}: the lead has unsubscribed / withdrawn consent")
    if lead.consent_status != "granted":
        raise WorkflowError(f"Cannot {action}: no recorded consent to contact this lead (consent is '{lead.consent_status}')")


def create_draft(session: Session, settings: Settings, lead: Lead, base_url: str, client=None) -> Draft:
    _require_contactable(lead, "draft outreach")
    pending = next((d for d in lead.drafts if d.status == "pending_approval"), None)
    if pending:
        return pending  # idempotent: one open draft per lead
    s = lead.latest_score or score(session, lead)
    c = lead.company
    facts = {"first_name": lead.first_name, "title": lead.title, "company": c.name if c else None, "industry": c.industry if c else None,
             "demo_requested": lead.demo_requested, "interest_text": (lead.interest_text or "")[:500],
             "intent_signals": [x["reason"] for x in s.components if x["factor"] == "stated_intent"]}
    out, generator = draft_service.generate(settings, lead_facts=facts, components=s.components, client=client)
    url = f"{base_url.rstrip('/')}/api/unsubscribe?lead={lead.id}&token={unsubscribe_token(settings, lead.id)}"
    d = Draft(lead_id=lead.id, score_id=s.id, subject=out.subject, body=draft_service.with_footer(out.body, url), generator=generator)
    lead.drafts.append(d)
    if lead.status in ("new", "scored"):
        lead.status = "drafted"
    session.commit()
    return d


def _idem(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _enqueue(session: Session, settings: Settings, lead: Lead, event_type: str, payload: dict, *key_parts: str, draft: Draft | None = None) -> CRMEvent:
    key = _idem(lead.id, event_type, *key_parts)
    ev = session.scalar(select(CRMEvent).where(CRMEvent.idempotency_key == key))
    if ev:
        return ev
    ev = CRMEvent(lead_id=lead.id, draft_id=draft.id if draft else None, event_type=event_type, idempotency_key=key,
                  adapter=settings.crm_adapter, payload=payload)
    lead.crm_events.append(ev)
    return ev


def decide(session: Session, settings: Settings, draft: Draft, *, decision: str, reviewer: str, comment: str | None,
           subject: str | None = None, body: str | None = None) -> Approval:
    if draft.status != "pending_approval":
        raise WorkflowError(f"Draft already {draft.status}; decisions are final")
    lead = draft.lead
    edited = False
    if decision == "approved":
        _require_contactable(lead, "approve outreach")
        if subject is not None and subject.strip() != draft.subject:
            draft.subject, edited = subject.strip(), True
        if body is not None and body.strip() != draft.body.strip():
            if "opt out" not in body.lower():
                raise WorkflowError("Edited body must keep the unsubscribe footer", 422)
            draft.body, edited = body.strip(), True
    approval = Approval(draft_id=draft.id, decision=decision, reviewer=reviewer, comment=comment, edited=edited)
    draft.approval = approval
    draft.status = decision
    if decision == "approved":
        s = lead.latest_score
        due = add_business_days(now(), FOLLOW_UP_DAYS_BY_TIER.get(s.tier if s else "C", settings.follow_up_business_days))
        lead.follow_up_at = due
        lead.status = "approved"
        c = lead.company
        contact = {"email": lead.email, "first_name": lead.first_name, "last_name": lead.last_name, "title": lead.title,
                   "company": c.name if c else None, "score": s.total if s else None, "tier": s.tier if s else None}
        _enqueue(session, settings, lead, "upsert_contact", contact, "contact", draft=draft)
        _enqueue(session, settings, lead, "log_outreach", {"email": lead.email, "subject": draft.subject, "body": draft.body,
                                                            "approved_by": reviewer}, draft.id, draft=draft)
        _enqueue(session, settings, lead, "schedule_follow_up", {"email": lead.email, "subject": f"Follow up: {draft.subject}"[:200],
                                                                  "due_at": due.isoformat()}, draft.id, draft=draft)
    elif lead.status == "drafted":
        lead.status = "scored"
    session.commit()
    log.info("draft decision recorded", extra={"draft_id": draft.id, "decision": decision, "edited": edited})
    return approval


# --------------------------------------------------------------------------- consent
def _suppress(session: Session, lead: Lead, reason: str) -> None:
    lead.status = "unsubscribed"
    lead.follow_up_at = None
    for d in lead.drafts:
        if d.status == "pending_approval":
            d.status = "cancelled"
    for ev in lead.crm_events:
        if ev.status in ("pending", "failed") and ev.event_type != "update_consent":
            ev.status, ev.last_error = "cancelled", f"Cancelled: {reason}"


def unsubscribe(session: Session, settings: Settings, lead: Lead, *, basis: str, evidence: str) -> Lead:
    if lead.consent_status != "withdrawn":
        lead.consents.append(Consent(status="withdrawn", basis=basis, evidence=evidence[:300]))
    _suppress(session, lead, reason="lead unsubscribed")
    if lead.email and any(e.status == "succeeded" and e.event_type == "upsert_contact" for e in lead.crm_events):
        _enqueue(session, settings, lead, "update_consent", {"email": lead.email, "consent": "withdrawn"}, "withdrawn")
    session.commit()
    return lead


def grant_consent(session: Session, lead: Lead, *, evidence: str) -> Lead:
    if lead.consent_status == "withdrawn":
        raise WorkflowError("Consent was withdrawn; only the contact can opt in again through a new form submission")
    lead.consents.append(Consent(status="granted", basis="manual_record", evidence=evidence[:300]))
    session.commit()
    return lead


# --------------------------------------------------------------------------- CRM sync
def set_fault_injection(session: Session, failures: int) -> None:
    from ..models import MockCRMFault

    fault = session.get(MockCRMFault, 1) or MockCRMFault(id=1, remaining_failures=0)
    fault.remaining_failures = failures
    session.merge(fault)
    session.commit()


def sync_crm(session: Session, settings: Settings, *, force: bool = False, adapter=None, limit: int = 500) -> dict:
    """Process pending outbox events once. Failed attempts back off exponentially (2^n seconds)."""
    adapter = adapter or get_adapter(settings, session)
    q = select(CRMEvent).where(CRMEvent.status == "pending").order_by(CRMEvent.created_at).limit(limit)
    summary = {"attempted": 0, "succeeded": 0, "retry_scheduled": 0, "failed": 0, "skipped_backoff": 0, "cancelled": 0, "replayed": 0, "waiting_for_contact": 0}
    order = {"upsert_contact": 0, "update_consent": 1, "log_outreach": 2, "schedule_follow_up": 3}
    events = sorted(session.scalars(q).all(), key=lambda e: (order[e.event_type], e.created_at))
    t = now()
    for ev in events:
        if not force and ev.next_attempt_at and ev.next_attempt_at > t:
            summary["skipped_backoff"] += 1
            continue
        lead = ev.lead
        if ev.event_type != "update_consent" and (lead.consent_status != "granted" or lead.status == "unsubscribed"):
            ev.status, ev.last_error = "cancelled", "Cancelled: consent no longer granted"
            summary["cancelled"] += 1
            session.commit()
            continue
        if ev.event_type in ("log_outreach", "schedule_follow_up") and any(
                e.event_type == "upsert_contact" and e.status != "succeeded" for e in lead.crm_events):
            # Tasks are attached to the CRM contact, so they wait until the contact write succeeded.
            summary["waiting_for_contact"] += 1
            continue
        summary["attempted"] += 1
        ev.attempts += 1
        try:
            res = adapter.write(ev.event_type, ev.idempotency_key, ev.payload)
            ev.status, ev.external_id, ev.last_error, ev.next_attempt_at = "succeeded", res.external_id, None, None
            summary["succeeded"] += 1
            summary["replayed"] += int(res.replayed)
            if lead.status == "approved" and all(e.status == "succeeded" for e in lead.crm_events if e.draft_id):
                lead.status = "synced"
        except CRMError as exc:
            ev.last_error = str(exc)[:500]
            if exc.retryable and ev.attempts < settings.crm_max_attempts:
                ev.next_attempt_at = now() + timedelta(seconds=2 ** ev.attempts)
                summary["retry_scheduled"] += 1
            else:
                ev.status = "failed"
                summary["failed"] += 1
        session.commit()
    log.info("crm sync run", extra=summary)
    return summary


def retry_event(session: Session, ev: CRMEvent) -> CRMEvent:
    if ev.status != "failed":
        raise WorkflowError("Only failed events can be retried")
    ev.status, ev.attempts, ev.next_attempt_at = "pending", 0, None
    session.commit()
    return ev
