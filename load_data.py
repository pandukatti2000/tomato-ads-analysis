"""Create the project database and load the 7 CSVs into the "raw" schema.

    python load_data.py

The data is loaded exactly as exported: nothing is cleaned, and there are no
primary keys, so any problems in the files are still there for you to find.
Safe to re-run: it only empties and reloads the raw tables.
"""
import csv
from pathlib import Path

from sqlalchemy import text

from db import DB_NAME, engine, make_engine

HERE = Path(__file__).parent

TABLES = {
    "restaurants": """
        restaurant_id text, name text, city text, cuisine text,
        rating numeric, avg_item_price integer, onboarded_at date""",
    "campaigns": """
        campaign_id text, restaurant_id text, start_date date, end_date date,
        cpc_bid_inr numeric, daily_budget_inr integer, objective text""",
    "calendar": """
        date date, city text, rain_mm numeric, is_festival boolean, festival_name text""",
    "sessions": """
        city text, date date, platform text, app_version text, sessions integer""",
    "ad_impressions": """
        campaign_id text, date date, impressions integer, viewable_impressions integer""",
    "ad_clicks": """
        click_id text, restaurant_id text, customer_id text, click_ts timestamp,
        campaign_id text, cost_inr numeric, platform text""",
    "orders": """
        order_id text, restaurant_id text, customer_id text, city text, order_ts timestamp,
        platform text, app_version text, payment_method text, items_value_inr numeric,
        delivery_fee_inr numeric, discount_inr numeric, status text""",
}


def create_database():
    admin = make_engine("postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(
            text("select 1 from pg_database where datname = :d"), {"d": DB_NAME}
        ).scalar()
        if not exists:
            conn.execute(text(f'create database "{DB_NAME}"'))
            print(f"created database {DB_NAME}")
    admin.dispose()


def load_tables():
    # One transaction: if any file fails, nothing is changed.
    conn = engine.raw_connection()
    try:
        cur = conn.cursor()
        cur.execute("create schema if not exists raw")
        for table, cols in TABLES.items():
            path = HERE / f"{table}.csv"
            cur.execute(f"create table if not exists raw.{table} ({cols})")
            cur.execute(f"truncate raw.{table}")
            with open(path, encoding="utf-8", newline="") as f:
                header = ", ".join(next(csv.reader([f.readline()])))
                f.seek(0)
                cur.copy_expert(
                    f"copy raw.{table} ({header}) from stdin with (format csv, header true)", f
                )
            print(f"raw.{table:<15} {cur.rowcount:>9,} rows")
        conn.commit()
        cur.execute("analyze")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    create_database()
    load_tables()
    print("done")
