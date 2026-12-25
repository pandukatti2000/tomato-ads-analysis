"""Numbers for the two dashboards. The data never changes, so every result is kept in memory."""
from functools import lru_cache

from sqlalchemy import text

from app.database import plain, reader


def rows(query, **params):
    with reader().connect() as conn:
        result = conn.execute(text(query), params)
        return [{key: plain(value) for key, value in row._mapping.items()} for row in result]


def ratio(top, bottom, scale=1):
    return scale * top / bottom if top is not None and bottom else None


def with_ratios(row):
    row["ctr"] = ratio(row["clicks"], row["impressions"], 100)
    row["conversion"] = ratio(row["converted_clicks"], row["clicks"], 100)
    row["roas"] = ratio(row["credited_gmv"], row["spend"])
    return row


def summary(group, city=None):
    """Boost totals per group. group is a fixed column name, never text from the user."""
    assert group in ("city", "cuisine", "week_no", "'all'")
    return [with_ratios(row) for row in rows(f"""
        select {group} as name, sum(impressions) as impressions, sum(clicks) as clicks, sum(spend) as spend,
               sum(converted_clicks) as converted_clicks, sum(credited_orders) as credited_orders,
               sum(credited_gmv) as credited_gmv, count(distinct restaurant_id) as advertisers
        from mart.restaurant_week
        where (clicks > 0 or impressions > 0 or credited_orders > 0)
          and (cast(:city as text) is null or city = :city)
        group by 1 having sum(clicks) > 0 order by 1
    """, city=city)]


@lru_cache
def cities():
    return [row["city"] for row in rows("select city from mart.dim_city order by city")]


@lru_cache
def effect():
    """The incrementality results. They cover all early cities together, so there is no city filter."""
    metrics = {row["metric"]: row for row in rows("select * from mart.boost_incrementality")}
    return {"metrics": metrics, "by_week": rows("select * from mart.boost_effect_by_week order by week_no")}


@lru_cache
def alerts():
    """City-days with at least 20 failed payments and 3 times the failure rate of the 14 days before."""
    return rows("""
        with day as (
            select city, order_date, count(*) as attempts,
                   count(*) filter (where status = 'payment_failed') as failed
            from mart.fct_orders group by city, order_date
        ), compared as (
            select d.*, 100.0 * d.failed / d.attempts as failed_pct, before.normal_pct
            from day d
            cross join lateral (
                select percentile_cont(0.5) within group (order by 100.0 * p.failed / p.attempts) as normal_pct
                from day p where p.city = d.city and p.order_date between d.order_date - 14 and d.order_date - 1
            ) before
        )
        select city, order_date, attempts, failed, failed_pct, normal_pct from compared
        where failed >= 20 and failed_pct > 3 * normal_pct order by order_date
    """)


@lru_cache
def incident():
    """Failed payments per day in Kolkata around week 21."""
    return rows("""
        select order_date as date,
               count(*) filter (where status = 'payment_failed' and payment_method = 'UPI' and platform = 'android') as android_upi,
               count(*) filter (where status = 'payment_failed' and not (payment_method = 'UPI' and platform = 'android')) as everything_else
        from mart.fct_orders where city = 'Kolkata' and week_no between 20 and 22
        group by order_date order by order_date
    """)


@lru_cache(maxsize=16)
def ads(city=None):
    return {"total": summary("'all'", city)[0], "weekly": summary("week_no", city), "cuisines": summary("cuisine", city),
            "cities": summary("city")}


@lru_cache
def advertisers():
    return rows("select restaurant_id, restaurant_name, city from mart.dim_restaurant where ran_boost order by city, restaurant_name")


@lru_cache(maxsize=500)
def restaurant(restaurant_id):
    info = rows("""
        select r.restaurant_id, r.restaurant_name, r.city, r.cuisine, r.rating, c.start_date, c.end_date,
               c.cpc_bid_inr, c.daily_budget_inr
        from mart.dim_restaurant r join mart.dim_campaign c on c.restaurant_id = r.restaurant_id
        where r.restaurant_id = :id and r.ran_boost
    """, id=restaurant_id)
    if not info:
        return None
    total = with_ratios(rows("""
        select sum(clicks) as clicks, sum(spend) as spend, sum(converted_clicks) as converted_clicks,
               sum(impressions) as impressions, sum(credited_gmv) as credited_gmv, sum(credited_orders) as credited_orders
        from mart.restaurant_week where restaurant_id = :id
    """, id=restaurant_id)[0])
    weekly = rows("""
        select week_no, credited_orders as after_click, orders - credited_orders as other
        from mart.restaurant_week where restaurant_id = :id order by week_no
    """, id=restaurant_id)
    peers = next(row for row in ads()["cities"] if row["name"] == info[0]["city"])
    share = effect()["metrics"]["incremental_share_of_credited_orders"]
    return {"info": info[0], "total": total, "weekly": weekly,
            "city_average": {k: peers[k] for k in ("ctr", "conversion", "roas")},
            "extra_share": {k: share[k] for k in ("value", "ci_low", "ci_high")}}
