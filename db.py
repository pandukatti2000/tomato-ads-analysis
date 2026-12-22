"""Database helpers for the Tomato Ads project.

    from db import *

    sql("select count(*) from orders")
    peek("raw", "orders")
"""
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

__all__ = [
    "pd", "text", "engine",
    "sql", "sql_with_print", "run",
    "tables", "peek", "columns", "common_columns",
]

load_dotenv(Path(__file__).with_name(".env"))

DB_NAME = os.getenv("DB_NAME", "tomato_ads_db")


def make_engine(database=DB_NAME, **kwargs):
    password = os.getenv("DB_PASSWORD")
    if not password:
        raise RuntimeError("DB_PASSWORD is empty. Put your postgres password in the .env file.")
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("DB_USER", "postgres"),
        password=password,
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=database,
    )
    # With this search_path, "orders" finds raw.orders, and anything you create
    # without naming a schema goes to public, not raw.
    return create_engine(url, connect_args={"options": "-csearch_path=public,raw"}, **kwargs)


engine = make_engine()


def sql(query, **params):
    """Run a SELECT, get a DataFrame. Optional params: sql("... where city = :c", c="Pune")"""
    with engine.connect() as conn:
        return pd.read_sql(text(query), conn, params=params or None)


def sql_with_print(query, **params):
    print(query)
    return sql(query, **params)


def run(query):
    """Run and commit something that returns no rows: create view, create table, ..."""
    with engine.begin() as conn:
        conn.execute(text(query))


def tables():
    """Every table and view in the project database."""
    return sql("""
        select table_schema, table_name, table_type
        from information_schema.tables
        where table_schema not in ('pg_catalog', 'information_schema')
        order by 1, 2
    """)


def peek(schema, table, n=5):
    return sql(f"select * from {schema}.{table} limit {n}")


def columns(schema, table):
    return set(peek(schema, table, 0).columns)


def common_columns(s1, t1, s2, t2):
    return columns(s1, t1) & columns(s2, t2)
