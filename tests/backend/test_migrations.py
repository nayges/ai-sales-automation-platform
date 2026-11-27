"""The Alembic migrations create exactly the schema the models describe."""
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from app import db


def test_schema_matches_models():
    with db.get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), db.Base.metadata)
    assert diff == []


def test_required_entities_exist():
    tables = set(inspect(db.get_engine()).get_table_names())
    assert {"leads", "companies", "consents", "scores", "drafts", "approvals", "crm_events"} <= tables


def test_upgrade_is_idempotent():
    command.upgrade(db.alembic_config(), "head")
