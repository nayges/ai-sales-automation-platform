"""HTTP API. Business rules live in services/workflow.py; routes only validate, authorise and map errors."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from ..adapters.crm import HubSpotAdapter, MockCRMAdapter
from ..config import Settings, get_settings
from ..db import Base, get_session
from ..models import CRMEvent, Draft, ImportBatch, Lead, MockCRMRecord
from ..schemas import (
    BatchOut, ConsentIn, CRMEventOut, DecisionIn, DraftOut, FaultIn, FollowUpOut, JsonImport, LeadDetail, LeadIn,
    LeadSummary, Meta, RejectIn, SyncIn,
)
from ..security import require_operator, require_reviewer, require_webhook
from ..services import workflow as wf
from ..services.drafts import TEMPLATE_GENERATOR
from ..services.metrics import evaluate_labeled, pipeline
from ..services.scoring import model_description

router = APIRouter(prefix="/api")
VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parents[3]


def sample_dir(settings: Settings) -> Path:
    return Path(settings.sample_data_dir) if settings.sample_data_dir else ROOT / "sample-data"


def _wf(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except wf.WorkflowError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


def _lead(session: Session, lead_id: str) -> Lead:
    lead = session.get(Lead, lead_id, options=[selectinload(Lead.company), selectinload(Lead.consents), selectinload(Lead.scores),
                                               selectinload(Lead.drafts).selectinload(Draft.approval), selectinload(Lead.crm_events)])
    if lead is None:
        raise HTTPException(404, "Lead not found")
    return lead


def _summary(lead: Lead) -> LeadSummary:
    s = lead.latest_score
    name = " ".join(x for x in (lead.first_name, lead.last_name) if x) or "(no name)"
    return LeadSummary(id=lead.id, email=lead.email, name=name, title=lead.title, company=lead.company.name if lead.company else None,
                       industry=lead.company.industry if lead.company else None, source=lead.source, status=lead.status,
                       consent=lead.consent_status, score=s.total if s else None, tier=s.tier if s else None,
                       issues=len([i for i in lead.validation_issues if i.get("severity") != "info"]),
                       duplicate_count=lead.duplicate_count, follow_up_at=lead.follow_up_at, created_at=lead.created_at)


# ----------------------------------------------------------------------------- system
@router.get("/health", tags=["system"])
def health(session: Session = Depends(get_session)):
    session.execute(text("select 1"))
    return {"status": "ok"}


@router.get("/meta", response_model=Meta, tags=["system"])
def meta(settings: Settings = Depends(get_settings)):
    crm_label = MockCRMAdapter.label if settings.crm_adapter == "mock" else HubSpotAdapter.label
    return Meta(app_name=settings.app_name, mode=settings.app_mode,
                draft_generator=f"openai-compatible:{settings.ai_model}" if settings.ai_enabled else TEMPLATE_GENERATOR,
                ai_enabled=settings.ai_enabled, crm_adapter=settings.crm_adapter, crm_label=crm_label,
                external_writes="none (simulated CRM)" if settings.crm_adapter == "mock" else "HubSpot, only for human-approved drafts",
                version=VERSION)


# ----------------------------------------------------------------------------- intake
@router.post("/leads/import", response_model=BatchOut, status_code=201, tags=["intake"],
             summary="Import leads from a CSV file (multipart). Duplicates are merged, problems reported.")
async def import_csv(file: UploadFile = File(...), is_synthetic: bool = Form(True), idempotency_key: str | None = Header(default=None, max_length=100),
                     session: Session = Depends(get_session), settings: Settings = Depends(get_settings), _=Depends(require_operator)):
    raw = await file.read(settings.max_request_bytes + 1)
    if len(raw) > settings.max_request_bytes:
        raise HTTPException(413, "CSV file too large")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "CSV must be UTF-8 encoded") from exc
    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames or "email" not in [h.strip().lower() for h in reader.fieldnames]:
        raise HTTPException(422, "CSV must have a header row that includes an 'email' column")
    rows = list(reader)
    if not rows:
        raise HTTPException(422, "CSV contains no data rows")
    if len(rows) > settings.max_import_rows:
        raise HTTPException(413, f"At most {settings.max_import_rows} rows per import")
    return wf.import_rows(session, rows, source="csv", idempotency_key=idempotency_key, is_synthetic=is_synthetic)


@router.post("/leads/import/json", response_model=BatchOut, status_code=201, tags=["intake"])
def import_json(body: JsonImport, idempotency_key: str | None = Header(default=None, max_length=100),
                session: Session = Depends(get_session), _=Depends(require_operator)):
    return wf.import_rows(session, [r.model_dump() for r in body.leads], source="json", idempotency_key=idempotency_key, is_synthetic=body.is_synthetic)


@router.post("/leads/webhook", response_model=BatchOut, status_code=201, tags=["intake"],
             summary="Inbound lead webhook (e.g. from a form or n8n). Requires X-Webhook-Secret outside demo mode.")
def webhook(body: LeadIn, idempotency_key: str | None = Header(default=None, max_length=100),
            session: Session = Depends(get_session), _=Depends(require_webhook)):
    return wf.import_rows(session, [body.model_dump()], source="webhook", idempotency_key=idempotency_key)


@router.get("/batches", response_model=list[BatchOut], tags=["intake"])
def batches(session: Session = Depends(get_session), _=Depends(require_operator)):
    return session.scalars(select(ImportBatch).order_by(ImportBatch.created_at.desc()).limit(100)).all()


# ----------------------------------------------------------------------------- leads & scoring
@router.get("/leads", response_model=list[LeadSummary], tags=["leads"])
def list_leads(status: str | None = None, tier: str | None = Query(default=None, pattern="^[ABC]$"), consent: str | None = None,
               q: str | None = Query(default=None, max_length=100), session: Session = Depends(get_session), _=Depends(require_operator)):
    stmt = select(Lead).options(selectinload(Lead.company), selectinload(Lead.scores), selectinload(Lead.consents)).order_by(Lead.created_at)
    if status:
        stmt = stmt.where(Lead.status == status)
    out = [_summary(lead) for lead in session.scalars(stmt).all()]
    if tier:
        out = [x for x in out if x.tier == tier]
    if consent:
        out = [x for x in out if x.consent == consent]
    if q:
        ql = q.lower()
        out = [x for x in out if ql in " ".join(filter(None, [x.email, x.name, x.company, x.title])).lower()]
    out.sort(key=lambda x: (x.score is None, -(x.score or 0)))
    return out


@router.get("/leads/{lead_id}", response_model=LeadDetail, tags=["leads"])
def get_lead(lead_id: str, session: Session = Depends(get_session), _=Depends(require_operator)):
    return _lead(session, lead_id)


@router.post("/leads/score-all", tags=["scoring"])
def score_all(session: Session = Depends(get_session), _=Depends(require_operator)):
    return {"scored": wf.score_all(session)}


@router.post("/leads/{lead_id}/score", response_model=LeadDetail, tags=["scoring"], summary="(Re)score a lead with the explainable rules model")
def score_one(lead_id: str, session: Session = Depends(get_session), _=Depends(require_operator)):
    lead = _lead(session, lead_id)
    _wf(wf.score, session, lead)
    return _lead(session, lead_id)


@router.get("/scoring/model", tags=["scoring"])
def scoring_model(_=Depends(require_operator)):
    return model_description()


@router.get("/scoring/evaluation", tags=["scoring"], summary="Rank the labelled synthetic set and report precision")
def scoring_evaluation(settings: Settings = Depends(get_settings), _=Depends(require_operator)):
    return evaluate_labeled(sample_dir(settings) / "labeled_leads.csv")


# ----------------------------------------------------------------------------- consent
@router.post("/leads/{lead_id}/unsubscribe", response_model=LeadDetail, tags=["consent"])
def unsubscribe_lead(lead_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings), role=Depends(require_operator)):
    lead = _lead(session, lead_id)
    wf.unsubscribe(session, settings, lead, basis="operator_recorded_request", evidence=f"Recorded by {role} user via API")
    return _lead(session, lead_id)


@router.post("/leads/{lead_id}/consent", response_model=LeadDetail, tags=["consent"], summary="Record documented opt-in consent")
def grant(lead_id: str, body: ConsentIn, session: Session = Depends(get_session), _=Depends(require_operator)):
    lead = _lead(session, lead_id)
    _wf(wf.grant_consent, session, lead, evidence=body.evidence)
    return _lead(session, lead_id)


def _unsub_page(message: str) -> HTMLResponse:
    return HTMLResponse(f"<!doctype html><html lang=en><meta charset=utf-8><title>Unsubscribe</title><body><p>{message}</p></body></html>")


@router.get("/unsubscribe", response_class=HTMLResponse, tags=["consent"], summary="Unsubscribe confirmation page (link in every draft)")
def unsubscribe_page(lead: str = Query(max_length=36), token: str = Query(max_length=64), settings: Settings = Depends(get_settings)):
    if not wf.verify_unsubscribe_token(settings, lead, token):
        raise HTTPException(403, "Invalid unsubscribe link")
    # GET never changes state (mail scanners prefetch links); the button POSTs.
    return HTMLResponse(
        "<!doctype html><html lang=en><meta charset=utf-8><title>Unsubscribe</title><body>"
        f"<form method=post action='/api/unsubscribe?lead={lead}&amp;token={token}'><p>Stop all sales emails from Northwind Flow (fictional)?</p>"
        "<button type=submit>Unsubscribe</button></form></body></html>")


@router.post("/unsubscribe", response_class=HTMLResponse, tags=["consent"])
def unsubscribe_public(lead: str = Query(max_length=36), token: str = Query(max_length=64), session: Session = Depends(get_session),
                       settings: Settings = Depends(get_settings)):
    if not wf.verify_unsubscribe_token(settings, lead, token):
        raise HTTPException(403, "Invalid unsubscribe link")
    obj = _lead(session, lead)
    wf.unsubscribe(session, settings, obj, basis="recipient_unsubscribe_link", evidence="Signed unsubscribe link")
    return _unsub_page("You have been unsubscribed. No further sales emails will be prepared for you.")


# ----------------------------------------------------------------------------- drafts & approvals
@router.post("/leads/{lead_id}/drafts", response_model=DraftOut, status_code=201, tags=["drafts"],
             summary="Draft personalised outreach (requires consent). Returns the open draft if one exists.")
def create_draft(lead_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings), _=Depends(require_operator)):
    lead = _lead(session, lead_id)
    return _wf(wf.create_draft, session, settings, lead, settings.public_base_url)


@router.get("/drafts", response_model=list[DraftOut], tags=["drafts"])
def list_drafts(status: str | None = None, session: Session = Depends(get_session), _=Depends(require_operator)):
    stmt = select(Draft).options(selectinload(Draft.approval)).order_by(Draft.created_at)
    if status:
        stmt = stmt.where(Draft.status == status)
    return session.scalars(stmt).all()


def _draft(session: Session, draft_id: str) -> Draft:
    d = session.get(Draft, draft_id, options=[selectinload(Draft.approval), selectinload(Draft.lead)])
    if d is None:
        raise HTTPException(404, "Draft not found")
    return d


@router.get("/drafts/{draft_id}", response_model=DraftOut, tags=["drafts"])
def get_draft(draft_id: str, session: Session = Depends(get_session), _=Depends(require_operator)):
    return _draft(session, draft_id)


@router.post("/drafts/{draft_id}/approve", response_model=DraftOut, tags=["approvals"],
             summary="Human approval. Queues CRM writes (contact, outreach task, follow-up). Nothing is emailed by this app.")
def approve(draft_id: str, body: DecisionIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings), _=Depends(require_reviewer)):
    d = _draft(session, draft_id)
    _wf(wf.decide, session, settings, d, decision="approved", reviewer=body.reviewer, comment=body.comment, subject=body.subject, body=body.body)
    return _draft(session, draft_id)


@router.post("/drafts/{draft_id}/reject", response_model=DraftOut, tags=["approvals"])
def reject(draft_id: str, body: RejectIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings), _=Depends(require_reviewer)):
    d = _draft(session, draft_id)
    _wf(wf.decide, session, settings, d, decision="rejected", reviewer=body.reviewer, comment=body.comment)
    return _draft(session, draft_id)


# ----------------------------------------------------------------------------- CRM
@router.get("/crm/events", response_model=list[CRMEventOut], tags=["crm"])
def crm_events(status: str | None = None, session: Session = Depends(get_session), _=Depends(require_operator)):
    stmt = select(CRMEvent).order_by(CRMEvent.created_at.desc())
    if status:
        stmt = stmt.where(CRMEvent.status == status)
    return session.scalars(stmt.limit(1000)).all()


@router.post("/crm/sync", tags=["crm"], summary="Process pending CRM outbox events once (bounded retries, idempotent)")
def crm_sync(body: SyncIn | None = None, session: Session = Depends(get_session), settings: Settings = Depends(get_settings), _=Depends(require_operator)):
    return wf.sync_crm(session, settings, force=bool(body and body.force))


@router.post("/crm/events/{event_id}/retry", response_model=CRMEventOut, tags=["crm"])
def crm_retry(event_id: str, session: Session = Depends(get_session), _=Depends(require_operator)):
    ev = session.get(CRMEvent, event_id)
    if ev is None:
        raise HTTPException(404, "CRM event not found")
    return _wf(wf.retry_event, session, ev)


@router.get("/crm/mock-records", tags=["crm"], summary="Records held by the simulated CRM (mock adapter only)")
def mock_records(session: Session = Depends(get_session), _=Depends(require_operator)):
    rows = session.scalars(select(MockCRMRecord).order_by(MockCRMRecord.created_at)).all()
    return [{"external_id": r.external_id, "object_type": r.object_type, "created_at": r.created_at,
             "summary": r.data.get("subject") or r.data.get("email")} for r in rows]


# ----------------------------------------------------------------------------- follow-ups & pipeline
@router.get("/follow-ups", response_model=list[FollowUpOut], tags=["follow-ups"])
def follow_ups(session: Session = Depends(get_session), _=Depends(require_operator)):
    leads = session.scalars(select(Lead).options(selectinload(Lead.company), selectinload(Lead.scores), selectinload(Lead.crm_events))
                            .where(Lead.follow_up_at.is_not(None)).order_by(Lead.follow_up_at)).all()
    now = datetime.now(timezone.utc)
    out = []
    for lead in leads:
        task = next((e for e in lead.crm_events if e.event_type == "schedule_follow_up"), None)
        out.append(FollowUpOut(lead_id=lead.id, name=" ".join(filter(None, [lead.first_name, lead.last_name])) or "(no name)",
                               company=lead.company.name if lead.company else None, tier=lead.latest_score.tier if lead.latest_score else None,
                               follow_up_at=lead.follow_up_at, due=lead.follow_up_at <= now, crm_task_status=task.status if task else None))
    return out


@router.get("/pipeline", tags=["reporting"], summary="Pipeline dashboard metrics, all derived from stored records")
def get_pipeline(session: Session = Depends(get_session), settings: Settings = Depends(get_settings), _=Depends(require_operator)):
    return pipeline(session, settings)


# ----------------------------------------------------------------------------- demo helpers
def _demo_only(settings: Settings) -> None:
    if settings.app_mode != "demo":
        raise HTTPException(404, "Not found")


@router.post("/demo/load", response_model=BatchOut, status_code=201, tags=["demo"], summary="Load the 100 synthetic demo leads (demo mode only)")
def demo_load(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    _demo_only(settings)
    with (sample_dir(settings) / "leads_100.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return wf.import_rows(session, rows, source="csv", idempotency_key="demo-leads-100")


@router.post("/demo/reset", tags=["demo"], summary="Delete all records (demo mode only)")
def demo_reset(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    _demo_only(settings)
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(table.delete())
    session.commit()
    return {"status": "reset"}


@router.post("/demo/crm-faults", tags=["demo"], summary="Make the simulated CRM fail the next N writes (demo mode only)")
def demo_faults(body: FaultIn, request: Request, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    _demo_only(settings)
    if settings.crm_adapter != "mock":
        raise HTTPException(409, "Fault injection is only available with the mock CRM adapter")
    wf.set_fault_injection(session, body.failures)
    return {"remaining_failures": body.failures}
