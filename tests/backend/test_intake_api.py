"""API integration tests: CSV/JSON/webhook intake with the 100-row synthetic dataset."""
from pathlib import Path

from conftest import lead_payload

ROOT = Path(__file__).resolve().parents[2]


def test_demo_dataset_counts(demo):
    p = demo.get("/api/pipeline").json()
    t = p["totals"]
    assert t["rows_received"] == 100 and t["duplicates_merged"] == 12 and t["invalid_rows"] == 4
    assert t["valid_leads"] == 84 and t["leads"] == 88
    assert t["duplicate_rate"] == 0.12 and t["rows_with_missing_fields"] >= 14
    assert sum(p["tiers"].values()) == 84


def test_csv_upload_and_idempotency_key(client):
    data = (ROOT / "sample-data" / "leads_100.csv").read_bytes()
    r1 = client.post("/api/leads/import", files={"file": ("leads.csv", data, "text/csv")}, headers={"Idempotency-Key": "batch-1"})
    r2 = client.post("/api/leads/import", files={"file": ("leads.csv", data, "text/csv")}, headers={"Idempotency-Key": "batch-1"})
    assert r1.status_code == r2.status_code == 201 and r1.json()["id"] == r2.json()["id"]
    assert len(client.get("/api/batches").json()) == 1


def test_reimport_without_key_creates_no_new_leads(client):
    data = (ROOT / "sample-data" / "leads_100.csv").read_bytes()
    client.post("/api/leads/import", files={"file": ("l.csv", data, "text/csv")})
    again = client.post("/api/leads/import", files={"file": ("l.csv", data, "text/csv")}).json()
    assert again["leads_created"] == 0 and again["duplicates"] == 96 and again["invalid"] == 4
    assert len([x for x in client.get("/api/leads").json() if x["status"] != "invalid"]) == 84


def test_duplicate_fills_missing_fields(client):
    client.post("/api/leads/webhook", json=lead_payload(title=None, industry=None))
    client.post("/api/leads/webhook", json=lead_payload(email="PAT.LEE@quillon-labs.example ", title="COO", industry="logistics"))
    leads = client.get("/api/leads").json()
    assert len(leads) == 1 and leads[0]["title"] == "COO" and leads[0]["industry"] == "logistics" and leads[0]["duplicate_count"] == 1


def test_near_duplicate_same_name_and_domain(client):
    client.post("/api/leads/webhook", json=lead_payload())
    r = client.post("/api/leads/webhook", json=lead_payload(email="plee@quillon-labs.example")).json()
    assert r["duplicates"] == 1 and len(client.get("/api/leads").json()) == 1


def test_csv_errors_are_visible(client):
    assert client.post("/api/leads/import", files={"file": ("x.csv", b"name,phone\nA,1\n", "text/csv")}).status_code == 422
    assert client.post("/api/leads/import", files={"file": ("x.csv", b"email\n", "text/csv")}).status_code == 422
    assert client.post("/api/leads/import", files={"file": ("x.csv", b"\xff\xfe\x00bad", "text/csv")}).status_code == 422


def test_json_import_validation(client):
    assert client.post("/api/leads/import/json", json={"leads": []}).status_code == 422
    assert client.post("/api/leads/import/json", json={"leads": [{"email": "a@b.example", "unexpected": 1}]}).status_code == 422
    r = client.post("/api/leads/import/json", json={"leads": [{"email": "a@b.example"}, {"email": "broken"}]})
    assert r.status_code == 201 and r.json()["leads_created"] == 1 and r.json()["invalid"] == 1


def test_invalid_lead_cannot_be_scored(client):
    client.post("/api/leads/webhook", json={"email": "broken"})
    lead = client.get("/api/leads").json()[0]
    assert lead["status"] == "invalid"
    r = client.post(f"/api/leads/{lead['id']}/score")
    assert r.status_code == 422 and "invalid" in r.json()["detail"].lower()


def test_lead_detail_and_filters(demo):
    leads = demo.get("/api/leads").json()
    detail = demo.get(f"/api/leads/{leads[0]['id']}").json()
    assert detail["scores"][0]["components"] and detail["consents"]
    assert all(x["tier"] == "A" for x in demo.get("/api/leads?tier=A").json())
    assert all(x["consent"] == "withdrawn" for x in demo.get("/api/leads?consent=withdrawn").json())
    assert demo.get("/api/leads?tier=Z").status_code == 422
    assert demo.get("/api/leads/nope").status_code == 404
    scores = [x["score"] for x in leads if x["score"] is not None]
    assert scores == sorted(scores, reverse=True)


def test_rescore_appends_history(client, contactable):
    client.post(f"/api/leads/{contactable}/score")
    assert len(client.get(f"/api/leads/{contactable}").json()["scores"]) == 2


def test_scoring_model_and_evaluation_endpoints(client):
    assert client.get("/api/scoring/model").json()["type"].startswith("deterministic")
    ev = client.get("/api/scoring/evaluation").json()
    assert ev["sample_size"] == 40 and "caveat" in ev
