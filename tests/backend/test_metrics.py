"""Pipeline metrics are derived from records with deterministic arithmetic."""


def test_empty_pipeline_has_no_fake_numbers(client):
    p = client.get("/api/pipeline").json()
    assert p["totals"]["leads"] == 0 and p["totals"]["duplicate_rate"] is None
    assert p["average_score"] is None and p["cost_per_lead"]["value"] is None and p["drafts"]["approval_rate"] is None
    assert p["conversion"]["value"] is None and "Not measured" in p["conversion"]["note"]


def test_cost_per_lead_formula(demo):
    leads = [x for x in demo.get("/api/leads").json() if x["consent"] == "granted" and x["status"] == "scored"][:2]
    for lead in leads:
        demo.post(f"/api/leads/{lead['id']}/drafts")
    c = demo.get("/api/pipeline").json()["cost_per_lead"]
    # (300 + 2 drafts * 3 min / 60 * 45) / 84 valid leads
    assert c["value"] == round((300 + 2 * 3 / 60 * 45) / 84, 2) and c["is_estimate"] is True


def test_stage_and_tier_counts_match_records(demo):
    p = demo.get("/api/pipeline").json()
    leads = demo.get("/api/leads").json()
    stages = {s["stage"]: s["count"] for s in p["stages"]}
    for status in ("scored", "invalid", "unsubscribed"):
        assert stages[status] == len([x for x in leads if x["status"] == status])
    for tier in "ABC":
        assert p["tiers"][tier] == len([x for x in leads if x["tier"] == tier])
    assert sum(h["count"] for h in p["score_histogram"]) == 84
    assert p["consent"]["granted"] + p["consent"]["withdrawn"] + p["consent"]["unknown"] == 88
    assert p["processing"]["import_ms_per_row"] > 0 and p["data_label"] == "synthetic demo data"


def test_meta_labels_demo_adapters(client):
    m = client.get("/api/meta").json()
    assert m["mode"] == "demo" and "no AI" in m["draft_generator"] and "Simulated" in m["crm_label"] and not m["ai_enabled"]


def test_demo_reset(demo):
    assert demo.post("/api/demo/reset").json()["status"] == "reset"
    assert demo.get("/api/leads").json() == []
