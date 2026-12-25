"""The guard must stop anything that is not a plain SELECT on the mart tables."""
import pytest

from app.guard import QueryError, asks_to_write, check

TABLES = {"mart.fct_orders", "mart.fct_clicks", "mart.dim_restaurant"}

BLOCKED = [
    "delete from mart.fct_orders",
    "update mart.fct_orders set status = 'delivered'",
    "insert into mart.fct_orders (order_id) values ('x')",
    "drop table mart.fct_orders",
    "truncate mart.fct_orders",
    "create table t as select * from mart.fct_orders",
    "select * into t from mart.fct_orders",
    "select 1; delete from mart.fct_orders",
    "with d as (delete from mart.fct_orders returning *) select * from d",
    "select * from mart.fct_orders for update",
    "select * from raw.orders",
    "select * from orders",
    "select * from pg_catalog.pg_shadow",
    "select * from information_schema.tables",
    "select pg_sleep(60)",
    "select pg_read_file('/etc/passwd')",
    "select set_config('default_transaction_read_only', 'off', false)",
    "select * from dblink('host=x', 'select 1') as t(a int)",
    "copy mart.fct_orders to '/tmp/x'",
    "set default_transaction_read_only = off",
    "select count(*) from mart.fct_orders o join mart.fct_clicks k on k.restaurant_id = o.restaurant_id",
    "select sum(k.n) from (select restaurant_id, count(*) n from mart.fct_clicks group by 1) k "
    "join mart.fct_orders o on o.restaurant_id = k.restaurant_id",
    "not sql at all",
    "",
]

ALLOWED = [
    "select count(*) from mart.fct_orders;",
    "with a as (select city, count(*) n from mart.fct_orders group by city) select * from a order by n desc",
    "select o.city, lag(count(*)) over (order by o.city) from mart.fct_orders o group by o.city",
    "select 1 as n union all select 2",
    "with a as (select restaurant_id, count(*) n from mart.fct_clicks group by 1), "
    "b as (select restaurant_id, count(*) m from mart.fct_orders group by 1) select sum(n), sum(m) from a join b using (restaurant_id)",
    "select (select count(*) from mart.fct_clicks) / (select count(*) from mart.fct_orders)",
    "select round(100.0 * count(*) filter (where status = 'cancelled') / count(*), 2) from mart.fct_orders",
    "select * from mart.dim_restaurant where restaurant_name ilike '%pizza%' limit 5",
]


@pytest.mark.parametrize("query", BLOCKED)
def test_blocked(query):
    with pytest.raises(QueryError):
        check(query, TABLES)


@pytest.mark.parametrize("query", ALLOWED)
def test_allowed(query):
    assert check(query, TABLES) == query.rstrip(";")


@pytest.mark.parametrize("question", [
    "DROP TABLE mart.fct_orders", "please delete from orders where city = 'Pune'",
    "run update orders set status = 'delivered'",
])
def test_write_question(question):
    assert asks_to_write(question)


@pytest.mark.parametrize("question", [
    "What caused the drop in Kolkata in week 21?", "Did GMV drop after the update?",
    "How many orders were created in June?", "Which restaurants dropped out of Boost?",
])
def test_normal_question(question):
    assert not asks_to_write(question)
