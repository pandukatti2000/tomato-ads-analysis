"""Read-only database access for the AI analyst."""
import datetime as dt
import decimal
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

load_dotenv(Path(__file__).parent.parent / ".env")

MAX_ROWS = 200


@lru_cache
def reader():
    """Every connection is read-only and stops after 15 seconds."""
    url = os.getenv("DATABASE_URL")
    if not url:  # on this computer, use the local database
        import db
        url = db.engine.url
    url = make_url(url).set(drivername="postgresql+psycopg2")
    options = "-c default_transaction_read_only=on -c statement_timeout=15000"
    return create_engine(url, connect_args={"options": options}, pool_pre_ping=True)


def plain(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return value


def run_query(query):
    """Returns (columns, rows) with values that can be sent as JSON."""
    with reader().connect() as conn:
        # exec_driver_sql, so that a ":" in the query is not read as a parameter.
        result = conn.exec_driver_sql(query.replace("%", "%%"), ())
        columns = list(result.keys())
        rows = [dict(zip(columns, map(plain, row))) for row in result.fetchmany(MAX_ROWS)]
    return columns, rows


@lru_cache
def category_values():
    """The exact spelling of every category, so that the AI writes 'ios' and not 'iOS'."""
    queries = {
        "city": "select city from mart.dim_city",
        "cuisine": "select distinct cuisine from mart.dim_restaurant",
        "platform": "select distinct platform from mart.fct_sessions",
        "app_version": "select distinct app_version from mart.fct_sessions",
        "payment_method": "select distinct payment_method from mart.fct_orders",
        "status": "select distinct status from mart.fct_orders",
        "objective": "select distinct objective from mart.dim_campaign",
        "festival_name": "select distinct festival_name from mart.city_calendar where festival_name is not null",
    }
    with reader().connect() as conn:
        return {name: sorted(conn.execute(text(query)).scalars()) for name, query in queries.items()}


@lru_cache
def table_columns():
    tables = {}
    with reader().connect() as conn:
        for name, column, kind in conn.execute(text("""
            select 'mart.' || table_name, column_name, data_type
            from information_schema.columns
            where table_schema = 'mart'
            order by table_name, ordinal_position
        """)):
            tables.setdefault(name, []).append(f"{column} ({kind})")
    return tables
