import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://sales:sales_local_dev@localhost:5433/sales_test")
os.environ["APP_MODE"] = "demo"
os.environ["SAMPLE_DATA_DIR"] = str(ROOT / "sample-data")
os.environ["AI_API_KEY"] = ""
os.environ["DRAFT_PROVIDER"] = "template"
os.environ["CRM_ADAPTER"] = "mock"
os.environ["RATE_LIMIT_PER_MINUTE"] = "100000"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import db  # noqa: E402
from app.config import get_settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    get_settings.cache_clear()
    db.reset_engine()
    with db.get_engine().begin() as conn:  # start from an empty schema so the migrations are exercised
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    db.init_db()
    yield
    db.reset_engine()


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    with db.get_engine().begin() as conn:
        for table in reversed(db.Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def client():
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture
def session():
    s = db.session_factory()()
    yield s
    s.close()


@pytest.fixture
def demo(client):
    r = client.post("/api/demo/load")
    assert r.status_code == 201, r.text
    assert client.post("/api/leads/score-all").status_code == 200
    return client


def lead_payload(**kw):
    base = {"email": "pat.lee@quillon-labs.example", "first_name": "Pat", "last_name": "Lee", "title": "VP Operations",
            "company": "Quillon Labs", "industry": "software", "employees": 200, "country": "CA",
            "interest": "Can you send pricing? We have budget this quarter.", "pages_visited": 6, "demo_requested": True, "consent": True}
    base.update(kw)
    return base


@pytest.fixture
def contactable(client):
    """One scored, consented lead. Returns its id."""
    r = client.post("/api/leads/webhook", json=lead_payload())
    assert r.status_code == 201, r.text
    lead = client.get("/api/leads").json()[0]
    assert client.post(f"/api/leads/{lead['id']}/score").status_code == 200
    return lead["id"]


@pytest.fixture
def approved(client, contactable):
    d = client.post(f"/api/leads/{contactable}/drafts").json()
    r = client.post(f"/api/drafts/{d['id']}/approve", json={"reviewer": "Sam Reviewer"})
    assert r.status_code == 200, r.text
    return contactable, d["id"]
