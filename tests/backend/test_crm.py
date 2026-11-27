"""CRM synchronisation: retries with backoff, bounded attempts, idempotency, HubSpot adapter contract."""
import json

import httpx
import pytest
from pydantic import SecretStr

from app.adapters.crm import CRMError, HubSpotAdapter, MockCRMAdapter
from app.config import Settings
from app.models import CRMEvent


def events(client):
    return client.get("/api/crm/events").json()


def test_sync_writes_each_event_once(client, approved):
    r = client.post("/api/crm/sync").json()
    assert r["succeeded"] == 3
    again = client.post("/api/crm/sync").json()
    assert again["attempted"] == 0
    assert len(client.get("/api/crm/mock-records").json()) == 3
    lead = client.get(f"/api/leads/{approved[0]}").json()
    assert lead["status"] == "synced" and all(e["external_id"] for e in lead["crm_events"])


def test_transient_failure_is_retried_with_backoff(client, approved):
    client.post("/api/demo/crm-faults", json={"failures": 1})
    r1 = client.post("/api/crm/sync").json()
    # The contact write fails; the two tasks wait for it instead of being attached to a missing contact.
    assert r1["retry_scheduled"] == 1 and r1["succeeded"] == 0 and r1["waiting_for_contact"] == 2
    failed = [e for e in events(client) if e["last_error"]][0]
    assert failed["event_type"] == "upsert_contact"
    assert failed["status"] == "pending" and failed["attempts"] == 1 and failed["next_attempt_at"]
    assert "Simulated CRM outage" in failed["last_error"]
    r2 = client.post("/api/crm/sync").json()  # still inside the backoff window
    assert r2["skipped_backoff"] == 1 and r2["attempted"] == 0
    r3 = client.post("/api/crm/sync", json={"force": True}).json()
    assert r3["succeeded"] == 3
    assert all(e["status"] == "succeeded" for e in events(client))
    assert len(client.get("/api/crm/mock-records").json()) == 3  # no duplicates after retry


def test_retries_are_bounded_then_manual_retry(client, approved):
    client.post("/api/demo/crm-faults", json={"failures": 20})
    for _ in range(4):
        client.post("/api/crm/sync", json={"force": True})
    evs = {e["event_type"]: e for e in events(client)}
    assert evs["upsert_contact"]["status"] == "failed" and evs["upsert_contact"]["attempts"] == 3
    assert evs["log_outreach"]["status"] == "pending" and evs["log_outreach"]["attempts"] == 0
    client.post("/api/demo/crm-faults", json={"failures": 0})
    eid = evs["upsert_contact"]["id"]
    assert client.post(f"/api/crm/events/{eid}/retry").json()["status"] == "pending"
    assert client.post(f"/api/crm/events/{eid}/retry").status_code == 409
    assert client.post("/api/crm/sync").json()["succeeded"] == 3
    assert client.post("/api/crm/events/missing/retry").status_code == 404


def test_mock_adapter_replay_is_idempotent(session):
    a = MockCRMAdapter(session)
    first = a.write("log_outreach", "k" * 64, {"email": "a@b.example", "subject": "s"})
    second = a.write("log_outreach", "k" * 64, {"email": "a@b.example", "subject": "s"})
    assert first.external_id == second.external_id and second.replayed and not first.replayed
    c1 = a.write("upsert_contact", "c1" * 32, {"email": "a@b.example"})
    c2 = a.write("upsert_contact", "c2" * 32, {"email": "a@b.example"})
    assert c1.external_id == c2.external_id  # contacts are upserted by email


def test_enqueue_same_logical_write_twice_creates_one_event(client, session, approved):
    from app.models import Lead
    from app.services import workflow as wf

    lead = session.get(Lead, approved[0])
    before = session.query(CRMEvent).count()
    wf._enqueue(session, Settings(), lead, "upsert_contact", {"email": lead.email}, "contact")
    session.commit()
    assert session.query(CRMEvent).count() == before


def hubspot(handler):
    s = Settings(crm_adapter="hubspot", hubspot_token=SecretStr("test-token"))
    return HubSpotAdapter(s, client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_hubspot_upsert_request_shape():
    seen = {}

    def handler(req: httpx.Request):
        seen["url"], seen["auth"], seen["body"] = str(req.url), req.headers["authorization"], json.loads(req.content)
        return httpx.Response(200, json={"results": [{"id": "901"}]})

    res = hubspot(handler).write("upsert_contact", "k", {"email": "a@b.example", "first_name": "A", "title": "CEO"})
    assert res.external_id == "901" and seen["url"].endswith("/crm/v3/objects/contacts/batch/upsert")
    assert seen["auth"] == "Bearer test-token"
    inp = seen["body"]["inputs"][0]
    assert inp["idProperty"] == "email" and inp["properties"] == {"email": "a@b.example", "firstname": "A", "jobtitle": "CEO"}


def test_hubspot_task_and_error_classification():
    ok = hubspot(lambda r: httpx.Response(201, json={"id": "t1"}))
    assert ok.write("schedule_follow_up", "k", {"email": "a@b.example", "subject": "Follow", "due_at": "2026-12-01T00:00:00Z"}).external_id == "t1"
    for status, retryable in ((429, True), (503, True), (400, False), (401, False)):
        with pytest.raises(CRMError) as e:
            hubspot(lambda r, s=status: httpx.Response(s)).write("log_outreach", "k", {"email": "x"})
        assert e.value.retryable is retryable

    def boom(r):
        raise httpx.ReadTimeout("slow", request=r)

    with pytest.raises(CRMError) as e:
        hubspot(boom).write("log_outreach", "k", {"email": "x"})
    assert e.value.retryable


def test_hubspot_requires_token():
    with pytest.raises(CRMError):
        HubSpotAdapter(Settings(crm_adapter="hubspot"))


def test_fault_injection_validation(client):
    assert client.post("/api/demo/crm-faults", json={"failures": -1}).status_code == 422
    assert client.post("/api/demo/crm-faults", json={"failures": 99}).status_code == 422
