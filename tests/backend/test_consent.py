"""Consent ledger and unsubscribe handling."""
import re

from conftest import lead_payload


def link(body):
    m = re.search(r"/api/unsubscribe\?lead=([\w-]+)&token=(\w+)", body)
    return m.group(1), m.group(2)


def test_signed_unsubscribe_link(client, contactable):
    d = client.post(f"/api/leads/{contactable}/drafts").json()
    lead, token = link(d["body"])
    page = client.get(f"/api/unsubscribe?lead={lead}&token={token}")
    assert page.status_code == 200 and "<form method=post" in page.text
    assert client.get(f"/api/leads/{contactable}").json()["consent_status"] == "granted"  # GET changes nothing
    assert client.post(f"/api/unsubscribe?lead={lead}&token={'0' * 32}").status_code == 403
    r = client.post(f"/api/unsubscribe?lead={lead}&token={token}")
    assert r.status_code == 200 and "unsubscribed" in r.text
    detail = client.get(f"/api/leads/{contactable}").json()
    assert detail["status"] == "unsubscribed" and detail["consent_status"] == "withdrawn"
    assert detail["consents"][-1]["basis"] == "recipient_unsubscribe_link"
    assert detail["drafts"][0]["status"] == "cancelled"


def test_unsubscribe_blocks_draft_approval_and_crm(client, contactable):
    d = client.post(f"/api/leads/{contactable}/drafts").json()
    client.post(f"/api/leads/{contactable}/unsubscribe")
    assert client.post(f"/api/drafts/{d['id']}/approve", json={"reviewer": "Sam"}).status_code == 409
    assert client.post(f"/api/leads/{contactable}/drafts").status_code == 409


def test_unsubscribe_after_approval_cancels_pending_crm_writes(client, approved):
    client.post(f"/api/leads/{approved[0]}/unsubscribe")
    evs = client.get("/api/crm/events").json()
    assert {e["status"] for e in evs} == {"cancelled"}
    assert client.post("/api/crm/sync").json()["attempted"] == 0
    assert client.get("/api/follow-ups").json() == []


def test_unsubscribe_after_sync_pushes_consent_update(client, approved):
    client.post("/api/crm/sync")
    client.post(f"/api/leads/{approved[0]}/unsubscribe")
    pending = client.get("/api/crm/events?status=pending").json()
    assert [e["event_type"] for e in pending] == ["update_consent"]
    assert client.post("/api/crm/sync").json()["succeeded"] == 1


def test_consent_withdrawn_between_approval_and_sync(client, session, approved):
    from app.models import Consent, Lead

    lead = session.get(Lead, approved[0])
    lead.consents.append(Consent(status="withdrawn", basis="test", evidence="direct db change"))
    session.commit()
    r = client.post("/api/crm/sync").json()
    assert r["cancelled"] == 3 and r["succeeded"] == 0


def test_duplicate_import_with_opt_out_wins(client, contactable):
    client.post("/api/leads/webhook", json=lead_payload(consent=False))
    detail = client.get(f"/api/leads/{contactable}").json()
    assert detail["consent_status"] == "withdrawn" and detail["status"] == "unsubscribed"
    # A later "yes" in another import does not silently re-grant consent.
    client.post("/api/leads/webhook", json=lead_payload(consent=True))
    assert client.get(f"/api/leads/{contactable}").json()["consent_status"] == "withdrawn"


def test_manual_consent_grant_needs_evidence_and_not_after_withdrawal(client):
    client.post("/api/leads/webhook", json=lead_payload(consent=None))
    lead = client.get("/api/leads").json()[0]
    assert client.post(f"/api/leads/{lead['id']}/consent", json={"evidence": ""}).status_code == 422
    r = client.post(f"/api/leads/{lead['id']}/consent", json={"evidence": "Signed form at trade show booth, ref TS-12"})
    assert r.status_code == 200 and r.json()["consent_status"] == "granted"
    client.post(f"/api/leads/{lead['id']}/unsubscribe")
    assert client.post(f"/api/leads/{lead['id']}/consent", json={"evidence": "Second try please"}).status_code == 409


def test_demo_dataset_withdrawn_leads_are_unsubscribed(demo):
    withdrawn = demo.get("/api/leads?consent=withdrawn").json()
    assert withdrawn and all(x["status"] == "unsubscribed" for x in withdrawn if x["status"] != "invalid")
