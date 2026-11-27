"""Reproducible demo seed: `python -m app.seed` (run from backend/).

Resets the configured database, loads sample-data/leads_100.csv and scores every valid lead.
Refuses to run unless APP_MODE=demo.
"""
import csv
import sys

from .config import get_settings
from .db import Base, get_engine, init_db, session_factory
from .routers.api import sample_dir
from .services import workflow as wf


def main() -> int:
    settings = get_settings()
    if settings.app_mode != "demo":
        print("Refusing to seed: APP_MODE must be 'demo'", file=sys.stderr)
        return 1
    init_db()
    with get_engine().begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    session = session_factory()()
    with (sample_dir(settings) / "leads_100.csv").open(encoding="utf-8") as f:
        batch = wf.import_rows(session, list(csv.DictReader(f)), source="csv", idempotency_key="demo-leads-100")
    scored = wf.score_all(session)
    print(f"Imported {batch.rows_received} rows: {batch.leads_created} leads, {batch.duplicates} duplicates merged, "
          f"{batch.invalid} invalid. Scored {scored} leads.")
    session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
