"""ORM models: Company, Lead, Consent, Score, Draft, Approval, CRMEvent (+ ImportBatch for metrics).

All tables use UUID string identifiers and timezone-aware created/updated timestamps.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


LEAD_STATUSES = ("new", "scored", "drafted", "approved", "synced", "unsubscribed", "invalid")


class ImportBatch(TimestampMixin, Base):
    __tablename__ = "import_batches"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    rows_received: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    leads_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicates: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    invalid: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    with_missing_fields: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    __table_args__ = (
        CheckConstraint("source in ('csv','webhook','json')", name="ck_batch_source"),
        CheckConstraint("rows_received >= 0 and leads_created >= 0 and duplicates >= 0 and invalid >= 0", name="ck_batch_counts"),
    )


class Company(TimestampMixin, Base):
    __tablename__ = "companies"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    domain: Mapped[str | None] = mapped_column(String(253), unique=True, index=True)
    industry: Mapped[str | None] = mapped_column(String(80))
    employee_count: Mapped[int | None] = mapped_column(Integer)
    country: Mapped[str | None] = mapped_column(String(2))
    leads: Mapped[list[Lead]] = relationship(back_populates="company")
    __table_args__ = (CheckConstraint("employee_count is null or employee_count >= 0", name="ck_company_employees"),)


class Lead(TimestampMixin, Base):
    __tablename__ = "leads"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    company_id: Mapped[str | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    batch_id: Mapped[str | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))
    external_ref: Mapped[str | None] = mapped_column(String(64))
    email: Mapped[str | None] = mapped_column(String(254), unique=True, index=True)
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str | None] = mapped_column(String(150))
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    interest_text: Mapped[str | None] = mapped_column(Text)
    pages_visited: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    demo_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="new", nullable=False, index=True)
    validation_issues: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    company: Mapped[Company | None] = relationship(back_populates="leads")
    consents: Mapped[list[Consent]] = relationship(back_populates="lead", cascade="all, delete-orphan", order_by="Consent.created_at")
    scores: Mapped[list[Score]] = relationship(back_populates="lead", cascade="all, delete-orphan", order_by="Score.created_at")
    drafts: Mapped[list[Draft]] = relationship(back_populates="lead", cascade="all, delete-orphan", order_by="Draft.created_at")
    crm_events: Mapped[list[CRMEvent]] = relationship(back_populates="lead", cascade="all, delete-orphan", order_by="CRMEvent.created_at")

    __table_args__ = (
        CheckConstraint("status in ('new','scored','drafted','approved','synced','unsubscribed','invalid')", name="ck_lead_status"),
        CheckConstraint("source in ('csv','webhook','json')", name="ck_lead_source"),
        CheckConstraint("pages_visited >= 0", name="ck_lead_pages"),
    )

    @property
    def consent_status(self) -> str:
        return self.consents[-1].status if self.consents else "unknown"

    @property
    def latest_score(self) -> Score | None:
        return self.scores[-1] if self.scores else None


class Consent(TimestampMixin, Base):
    """Append-only consent ledger. The latest row is the current state."""
    __tablename__ = "consents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True, nullable=False)
    channel: Mapped[str] = mapped_column(String(20), default="email", nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    basis: Mapped[str] = mapped_column(String(40), nullable=False)
    evidence: Mapped[str | None] = mapped_column(String(300))
    lead: Mapped[Lead] = relationship(back_populates="consents")
    __table_args__ = (
        CheckConstraint("status in ('granted','withdrawn','unknown')", name="ck_consent_status"),
        CheckConstraint("channel in ('email')", name="ck_consent_channel"),
    )


class Score(TimestampMixin, Base):
    __tablename__ = "scores"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True, nullable=False)
    total: Mapped[float] = mapped_column(Float, nullable=False)
    fit_score: Mapped[float] = mapped_column(Float, nullable=False)
    interest_score: Mapped[float] = mapped_column(Float, nullable=False)
    tier: Mapped[str] = mapped_column(String(1), nullable=False)
    components: Mapped[list] = mapped_column(JSON, nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    lead: Mapped[Lead] = relationship(back_populates="scores")
    __table_args__ = (
        CheckConstraint("total >= 0 and total <= 100", name="ck_score_total"),
        CheckConstraint("tier in ('A','B','C')", name="ck_score_tier"),
    )


class Draft(TimestampMixin, Base):
    __tablename__ = "drafts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True, nullable=False)
    score_id: Mapped[str | None] = mapped_column(ForeignKey("scores.id", ondelete="SET NULL"))
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    generator: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending_approval", nullable=False, index=True)
    lead: Mapped[Lead] = relationship(back_populates="drafts")
    approval: Mapped[Approval | None] = relationship(back_populates="draft", uselist=False, cascade="all, delete-orphan")
    __table_args__ = (
        CheckConstraint("status in ('pending_approval','approved','rejected','cancelled')", name="ck_draft_status"),
    )


class Approval(TimestampMixin, Base):
    __tablename__ = "approvals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    draft_id: Mapped[str] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"), unique=True, nullable=False)
    decision: Mapped[str] = mapped_column(String(10), nullable=False)
    reviewer: Mapped[str] = mapped_column(String(120), nullable=False)
    comment: Mapped[str | None] = mapped_column(String(1000))
    edited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    draft: Mapped[Draft] = relationship(back_populates="approval")
    __table_args__ = (CheckConstraint("decision in ('approved','rejected')", name="ck_approval_decision"),)


class CRMEvent(TimestampMixin, Base):
    """Outbox row for one CRM write. `idempotency_key` guarantees each logical write happens once."""
    __tablename__ = "crm_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    lead_id: Mapped[str] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True, nullable=False)
    draft_id: Mapped[str | None] = mapped_column(ForeignKey("drafts.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(500))
    external_id: Mapped[str | None] = mapped_column(String(100))
    adapter: Mapped[str] = mapped_column(String(20), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lead: Mapped[Lead] = relationship(back_populates="crm_events")
    __table_args__ = (
        CheckConstraint("event_type in ('upsert_contact','log_outreach','schedule_follow_up','update_consent')", name="ck_crm_type"),
        CheckConstraint("status in ('pending','succeeded','failed','cancelled')", name="ck_crm_status"),
        CheckConstraint("attempts >= 0", name="ck_crm_attempts"),
    )


class MockCRMRecord(TimestampMixin, Base):
    """State of the simulated CRM (demo adapter). Keyed by idempotency key so replays do not duplicate."""
    __tablename__ = "mock_crm_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    object_type: Mapped[str] = mapped_column(String(30), nullable=False)
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)
    data: Mapped[dict] = mapped_column(JSON, nullable=False)
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_mock_crm_idem"),)


class MockCRMFault(Base):
    """Demo-only fault injection: fail the next N write attempts to exercise retries."""
    __tablename__ = "mock_crm_faults"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    remaining_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    __table_args__ = (CheckConstraint("remaining_failures >= 0", name="ck_fault_nonneg"),)
