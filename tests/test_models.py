"""Data tests for the star schema: unique, not null, relationships, allowed values, known totals."""
import pytest

from db import sql

KEYS = {
    "dim_city": ["city"],
    "dim_date": ["date"],
    "dim_restaurant": ["restaurant_id"],
    "dim_campaign": ["campaign_id"],
    "city_calendar": ["city", "date"],
    "fct_orders": ["order_id"],
    "fct_clicks": ["click_id"],
    "fct_impressions": ["campaign_id", "date"],
    "fct_sessions": ["city", "date", "platform", "app_version"],
    "restaurant_week": ["restaurant_id", "week_no"],
    "boost_incrementality": ["metric"],
}

NOT_NULL = {
    "dim_restaurant": ["restaurant_name", "city", "cuisine", "ran_boost"],
    "dim_campaign": ["restaurant_id", "start_date", "end_date"],
    # customer_id is missing on 397 real orders, so it is not tested here.
    "fct_orders": ["restaurant_id", "city", "order_ts", "week_no", "items_value_inr", "status"],
    "fct_clicks": ["campaign_id", "restaurant_id", "customer_id", "click_ts", "cost_inr", "led_to_order"],
    "fct_impressions": ["restaurant_id", "impressions", "viewable_impressions"],
    "fct_sessions": ["sessions", "week_no"],
}

RELATIONSHIPS = [
    ("dim_restaurant", "city", "dim_city", "city"),
    ("dim_campaign", "restaurant_id", "dim_restaurant", "restaurant_id"),
    ("fct_orders", "restaurant_id", "dim_restaurant", "restaurant_id"),
    ("fct_orders", "city", "dim_city", "city"),
    ("fct_orders", "order_date", "dim_date", "date"),
    ("fct_clicks", "campaign_id", "dim_campaign", "campaign_id"),
    ("fct_clicks", "restaurant_id", "dim_restaurant", "restaurant_id"),
    ("fct_clicks", "click_date", "dim_date", "date"),
    ("fct_impressions", "campaign_id", "dim_campaign", "campaign_id"),
    ("fct_impressions", "date", "dim_date", "date"),
    ("fct_sessions", "city", "dim_city", "city"),
    ("city_calendar", "city", "dim_city", "city"),
]


def one(query):
    return sql(query).iloc[0, 0]


@pytest.mark.parametrize("table,key", KEYS.items())
def test_unique_key(table, key):
    cols = ", ".join(key)
    assert one(f"select count(*) from (select {cols} from mart.{table} group by {cols} having count(*) > 1) d") == 0
    assert one(f"select count(*) from mart.{table}") > 0


@pytest.mark.parametrize("table,column", [(t, c) for t, cols in NOT_NULL.items() for c in cols])
def test_not_null(table, column):
    assert one(f"select count(*) from mart.{table} where {column} is null") == 0


@pytest.mark.parametrize("child,column,parent,parent_column", RELATIONSHIPS)
def test_relationship(child, column, parent, parent_column):
    assert one(f"""
        select count(*) from mart.{child} c
        where not exists (select 1 from mart.{parent} p where p.{parent_column} = c.{column})
    """) == 0


def test_allowed_values():
    assert set(sql("select distinct status from mart.fct_orders")["status"]) == {
        "delivered", "cancelled", "payment_failed"}
    assert one("select count(*) from mart.fct_orders where week_no not between 1 and 26") == 0
    assert one("select count(*) from mart.fct_clicks where cost_inr <= 0") == 0
    assert one("select count(*) from mart.fct_impressions where viewable_impressions > impressions") == 0


@pytest.mark.parametrize("name,query,expected", [
    ("orders", "select count(*) from mart.fct_orders", 811935),
    ("clicks", "select count(*) from mart.fct_clicks", 804876),
    ("Q1 GMV", "select sum(items_value_inr) from mart.fct_orders where is_delivered", 440228493),
    ("Q4 converted clicks", "select count(*) from mart.fct_clicks where led_to_order", 42243),
    ("Q5 spend", "select sum(cost_inr) from mart.fct_clicks", 7774394.02),
    ("Q6 orders after a click",
     "select count(*) from mart.fct_orders where is_delivered and after_boost_click", 42176),
    ("summary GMV", "select sum(gmv) from mart.restaurant_week", 440228493),
    ("summary spend", "select sum(spend) from mart.restaurant_week", 7774394.02),
    ("summary impressions", "select sum(impressions) from mart.restaurant_week", 35090638),
    ("summary orders after a click", "select sum(credited_orders) from mart.restaurant_week", 42176),
    ("Q15 customers", "select count(distinct customer_id) from mart.fct_clicks where ordered_any_time_later", 43177),
])
def test_matches_notebook(name, query, expected):
    assert float(one(query)) == pytest.approx(expected, abs=0.01)
