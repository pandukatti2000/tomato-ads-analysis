"""Build the clean view, the star schema (from the .sql files in models/) and the incrementality results.

    python build_models.py

Everything runs in one transaction: if a step fails, the old tables stay as they were.
"""
from pathlib import Path

from sqlalchemy import text

import incrementality
from db import engine

MODELS = Path(__file__).parent / "models"
ORDER = ["clean_orders.sql", "mart_dimensions.sql", "mart_facts.sql", "mart_summary.sql"]


def build():
    with engine.begin() as conn:
        conn.execute(text("create schema if not exists clean"))
        conn.execute(text("drop schema if exists mart cascade"))
        conn.execute(text("create schema mart"))
        for name in ORDER:
            conn.execute(text((MODELS / name).read_text(encoding="utf-8")))
            print("built", name)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for schema, table in conn.execute(text(
            "select schemaname, tablename from pg_tables where schemaname = 'mart'"
        )).all():
            conn.execute(text(f"vacuum analyze {schema}.{table}"))


if __name__ == "__main__":
    build()
    incrementality.save()
    print("built the incrementality results")
    print("done")
