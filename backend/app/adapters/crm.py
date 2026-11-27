"""CRM adapters behind one interface.

* MockCRMAdapter (default): a simulated CRM stored in the app database. Clearly labelled as
  simulated; supports demo fault injection so retries can be exercised. Writes are keyed by the
  outbox idempotency key, so replaying an event never creates a second record.
* HubSpotAdapter (optional): HubSpot CRM v3 REST calls with a private-app token. Not exercised
  against a live HubSpot account in this repository (no sandbox credentials were available);
  request shapes and error classification are covered by tests with a mocked HTTP transport.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import MockCRMFault, MockCRMRecord


class CRMError(Exception):
    def __init__(self, message: str, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class CRMResult:
    external_id: str
    replayed: bool = False


class MockCRMAdapter:
    name = "mock"
    label = "Simulated CRM (mock adapter, no external calls)"

    def __init__(self, session: Session):
        self.session = session

    def _maybe_fail(self) -> None:
        fault = self.session.get(MockCRMFault, 1)
        if fault and fault.remaining_failures > 0:
            fault.remaining_failures -= 1
            self.session.flush()
            raise CRMError("Simulated CRM outage (HTTP 503, demo fault injection)", retryable=True)

    def write(self, event_type: str, idempotency_key: str, payload: dict) -> CRMResult:
        existing = self.session.scalar(select(MockCRMRecord).where(MockCRMRecord.idempotency_key == idempotency_key))
        if existing:
            return CRMResult(existing.external_id, replayed=True)
        self._maybe_fail()
        object_type = {"upsert_contact": "contact", "log_outreach": "task", "schedule_follow_up": "task", "update_consent": "contact"}[event_type]
        if object_type == "contact":
            # Contacts are upserted by email: the same person always maps to the same CRM id.
            ext = "mock-contact-" + hashlib.sha256(payload["email"].encode()).hexdigest()[:12]
        else:
            ext = f"mock-{object_type}-" + idempotency_key[:12]
        self.session.add(MockCRMRecord(idempotency_key=idempotency_key, object_type=object_type, external_id=ext, data=payload))
        self.session.flush()
        return CRMResult(ext)


class HubSpotAdapter:
    name = "hubspot"
    label = "HubSpot CRM v3 (optional live adapter)"

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        if not settings.hubspot_token or not settings.hubspot_token.get_secret_value():
            raise CRMError("HUBSPOT_TOKEN is not configured", retryable=False)
        self.base = settings.hubspot_base_url.rstrip("/")
        self.client = client or httpx.Client(timeout=settings.crm_timeout_seconds)
        self.headers = {"Authorization": f"Bearer {settings.hubspot_token.get_secret_value()}"}

    def _post(self, path: str, body: dict) -> dict:
        try:
            resp = self.client.post(self.base + path, json=body, headers=self.headers)
        except httpx.TimeoutException as exc:
            raise CRMError("HubSpot request timed out", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise CRMError(f"HubSpot connection error: {type(exc).__name__}", retryable=True) from exc
        if resp.status_code == 429 or resp.status_code >= 500:
            raise CRMError(f"HubSpot HTTP {resp.status_code}", retryable=True)
        if resp.status_code >= 400:
            raise CRMError(f"HubSpot rejected the request (HTTP {resp.status_code})", retryable=False)
        return resp.json()

    def write(self, event_type: str, idempotency_key: str, payload: dict) -> CRMResult:
        if event_type in ("upsert_contact", "update_consent"):
            props = {"email": payload["email"]}
            for src, dst in (("first_name", "firstname"), ("last_name", "lastname"), ("company", "company"), ("title", "jobtitle")):
                if payload.get(src):
                    props[dst] = payload[src]
            if event_type == "update_consent":
                props = {"email": payload["email"], "hs_lead_status": "UNQUALIFIED"}
            data = self._post("/crm/v3/objects/contacts/batch/upsert",
                              {"inputs": [{"idProperty": "email", "id": payload["email"], "properties": props}]})
            return CRMResult(str(data["results"][0]["id"]))
        due = payload.get("due_at") or datetime.now(timezone.utc).isoformat()
        subject = payload.get("subject", "Follow up")
        body = {"properties": {"hs_timestamp": due, "hs_task_subject": subject[:250], "hs_task_body": payload.get("body", "")[:5000],
                               "hs_task_status": "NOT_STARTED", "hs_task_type": "EMAIL" if event_type == "log_outreach" else "TODO"}}
        data = self._post("/crm/v3/objects/tasks", body)
        return CRMResult(str(data["id"]))


def get_adapter(settings: Settings, session: Session):
    if settings.crm_adapter == "hubspot":
        return HubSpotAdapter(settings)
    return MockCRMAdapter(session)
