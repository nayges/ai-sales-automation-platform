"""Typed request/response schemas (Pydantic v2). These define the OpenAPI contract at /docs."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LeadIn(BaseModel):
    """One inbound lead (webhook / JSON import). Validation problems are reported, not silently fixed."""
    model_config = ConfigDict(extra="forbid")
    email: str | None = Field(default=None, max_length=320)
    first_name: str | None = Field(default=None, max_length=200)
    last_name: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=300)
    company: str | None = Field(default=None, max_length=400)
    domain: str | None = Field(default=None, max_length=300)
    industry: str | None = Field(default=None, max_length=100)
    employees: int | str | None = None
    country: str | None = Field(default=None, max_length=20)
    interest: str | None = Field(default=None, max_length=10_000)
    pages_visited: int | str | None = None
    demo_requested: bool | str | None = None
    consent: bool | str | None = None
    external_ref: str | None = Field(default=None, max_length=100)


class JsonImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    leads: list[LeadIn] = Field(min_length=1, max_length=5000)
    is_synthetic: bool = True


class BatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    source: str
    rows_received: int
    leads_created: int
    duplicates: int
    invalid: int
    with_missing_fields: int
    duration_ms: float
    created_at: datetime


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    domain: str | None
    industry: str | None
    employee_count: int | None
    country: str | None


class ConsentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    channel: str
    status: str
    basis: str
    evidence: str | None
    created_at: datetime


class ScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    total: float
    fit_score: float
    interest_score: float
    tier: str
    components: list[dict]
    model_version: str
    created_at: datetime


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    decision: str
    reviewer: str
    comment: str | None
    edited: bool
    created_at: datetime


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    lead_id: str
    subject: str
    body: str
    generator: str
    status: str
    created_at: datetime
    approval: ApprovalOut | None = None


class CRMEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    lead_id: str
    draft_id: str | None
    event_type: str
    status: str
    attempts: int
    last_error: str | None
    external_id: str | None
    adapter: str
    next_attempt_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LeadSummary(BaseModel):
    id: str
    email: str | None
    name: str
    title: str | None
    company: str | None
    industry: str | None
    source: str
    status: str
    consent: str
    score: float | None
    tier: str | None
    issues: int
    duplicate_count: int
    follow_up_at: datetime | None
    created_at: datetime


class LeadDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str | None
    first_name: str | None
    last_name: str | None
    title: str | None
    source: str
    interest_text: str | None
    pages_visited: int
    demo_requested: bool
    status: str
    consent_status: str
    validation_issues: list[dict]
    duplicate_count: int
    follow_up_at: datetime | None
    is_synthetic: bool
    created_at: datetime
    company: CompanyOut | None
    consents: list[ConsentOut]
    scores: list[ScoreOut]
    drafts: list[DraftOut]
    crm_events: list[CRMEventOut]


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(min_length=2, max_length=120, pattern=r"^[\w .'@-]+$")
    comment: str | None = Field(default=None, max_length=1000)
    subject: str | None = Field(default=None, min_length=5, max_length=200)
    body: str | None = Field(default=None, min_length=40, max_length=4000)


class RejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(min_length=2, max_length=120, pattern=r"^[\w .'@-]+$")
    comment: str = Field(min_length=3, max_length=1000)


class ConsentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence: str = Field(min_length=5, max_length=300)


class SyncIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    force: bool = False


class FaultIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    failures: int = Field(ge=0, le=20)


class FollowUpOut(BaseModel):
    lead_id: str
    name: str
    company: str | None
    tier: str | None
    follow_up_at: datetime
    due: bool
    crm_task_status: str | None


class Meta(BaseModel):
    app_name: str
    mode: Literal["demo", "production"]
    draft_generator: str
    ai_enabled: bool
    crm_adapter: str
    crm_label: str
    external_writes: str
    version: str
