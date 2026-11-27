"""API integration tests: drafts, human approval, follow-up scheduling."""
from datetime import datetime, timezone

from app.services.workflow import add_business_days
from conftest import lead_payload


def test_draft_is_personalised_and_labelled(client, contactable):
    r = client.post(f"/api/leads/{contactable}/drafts")
    assert r.status_code == 201
    d = r.json()
    assert d["status"] == "pending_approval" and "deterministic, no AI" in d["generator"]
    assert "Pat" in d["body"] and "Quillon Labs" in d["body"] and "pricing" in d["body"]
    assert "/api/unsubscribe?lead=" in d["body"] and "opt out" in d["body"]


def test_draft_is_idempotent(client, contactable):
    a = client.post(f"/api/leads/{contactable}/drafts").json()
    b = client.post(f"/api/leads/{contactable}/drafts").json()
    assert a["id"] == b["id"] and len(client.get("/api/drafts").json()) == 1


def test_no_draft_without_consent(client):
    for consent in (None, False):
        client.post("/api/leads/webhook", json=lead_payload(email=f"c{consent}@x.example", first_name=str(consent), consent=consent))
    for lead in client.get("/api/leads").json():
        r = client.post(f"/api/leads/{lead['id']}/drafts")
        assert r.status_code == 409, r.text
        assert "consent" in r.json()["detail"] or "unsubscribed" in r.json()["detail"]


def test_approval_queues_crm_writes_and_follow_up(client, approved):
    lead_id, draft_id = approved
    lead = client.get(f"/api/leads/{lead_id}").json()
    assert lead["status"] == "approved" and lead["follow_up_at"]
    assert lead["drafts"][0]["approval"]["reviewer"] == "Sam Reviewer"
    types = sorted(e["event_type"] for e in lead["crm_events"])
    assert types == ["log_outreach", "schedule_follow_up", "upsert_contact"]
    assert all(e["status"] == "pending" for e in lead["crm_events"])
    fu = client.get("/api/follow-ups").json()
    assert len(fu) == 1 and fu[0]["tier"] == "A" and fu[0]["due"] is False


def test_nothing_reaches_crm_before_approval(client, contactable):
    client.post(f"/api/leads/{contactable}/drafts")
    assert client.get("/api/crm/events").json() == []
    assert client.post("/api/crm/sync").json()["attempted"] == 0
    assert client.get("/api/crm/mock-records").json() == []


def test_decisions_are_final(client, approved):
    _, draft_id = approved
    r = client.post(f"/api/drafts/{draft_id}/approve", json={"reviewer": "Sam Reviewer"})
    assert r.status_code == 409
    assert client.post(f"/api/drafts/{draft_id}/reject", json={"reviewer": "Sam", "comment": "late"}).status_code == 409


def test_reject_requires_comment_and_creates_no_crm_events(client, contactable):
    d = client.post(f"/api/leads/{contactable}/drafts").json()
    assert client.post(f"/api/drafts/{d['id']}/reject", json={"reviewer": "Sam"}).status_code == 422
    r = client.post(f"/api/drafts/{d['id']}/reject", json={"reviewer": "Sam", "comment": "Tone too pushy"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert client.get("/api/crm/events").json() == []
    assert client.get(f"/api/leads/{contactable}").json()["status"] == "scored"


def test_reviewer_edits_are_recorded_but_footer_required(client, contactable):
    d = client.post(f"/api/leads/{contactable}/drafts").json()
    bad = client.post(f"/api/drafts/{d['id']}/approve", json={"reviewer": "Sam", "body": "Short edited body without the required footer text."})
    assert bad.status_code == 422
    body = d["body"].replace("Would a short call next week work?", "Could we talk on Tuesday?")
    ok = client.post(f"/api/drafts/{d['id']}/approve", json={"reviewer": "Sam", "subject": "Quick question, Pat", "body": body})
    assert ok.status_code == 200 and ok.json()["approval"]["edited"] is True and ok.json()["subject"] == "Quick question, Pat"


def test_reviewer_name_validation(client, contactable):
    d = client.post(f"/api/leads/{contactable}/drafts").json()
    for bad in ("", "x", "<script>"):
        assert client.post(f"/api/drafts/{d['id']}/approve", json={"reviewer": bad}).status_code == 422


def test_business_days_skip_weekends():
    fri = datetime(2026, 11, 27, 10, tzinfo=timezone.utc)  # Friday
    assert add_business_days(fri, 1).weekday() == 0 and add_business_days(fri, 1).day == 30
    assert add_business_days(fri, 3).day == 2  # Wednesday Dec 2
    wed = datetime(2026, 11, 25, tzinfo=timezone.utc)
    assert add_business_days(wed, 2).day == 27


def test_end_to_end_seeded_scenario(demo):
    """Seeded scenario: every consented top lead can be drafted, approved and synced."""
    leads = [x for x in demo.get("/api/leads").json() if x["consent"] == "granted" and x["status"] == "scored"][:5]
    assert len(leads) == 5
    for lead in leads:
        d = demo.post(f"/api/leads/{lead['id']}/drafts").json()
        assert demo.post(f"/api/drafts/{d['id']}/approve", json={"reviewer": "Demo Reviewer"}).status_code == 200
    res = demo.post("/api/crm/sync").json()
    assert res["succeeded"] == 15 and res["failed"] == 0
    p = demo.get("/api/pipeline").json()
    assert p["crm"]["succeeded"] == 15 and p["drafts"]["approved"] == 5 and p["drafts"]["approval_rate"] == 1.0
    assert {s["stage"]: s["count"] for s in p["stages"]}["synced"] == 5
