-- Fact tables of the star schema.
-- An order is matched to a click when it has the same customer and restaurant
-- and happened within 24 hours after the click.

create table mart.fct_orders as
select
    order_id, restaurant_id, customer_id, city, order_ts,
    order_ts::date as order_date,
    (order_ts::date - date '2026-04-06') / 7 + 1 as week_no,
    platform, app_version, payment_method,
    items_value_inr, delivery_fee_inr, discount_inr, status,
    status = 'delivered' as is_delivered,
    false as after_boost_click
from clean.orders;
alter table mart.fct_orders add primary key (order_id);
create index on mart.fct_orders (customer_id, restaurant_id, order_ts);
analyze mart.fct_orders;

create temp table click_match on commit drop as
select
    a.click_id,
    bool_or(o.order_ts <= a.click_ts + interval '24 hours') as within_24h
from raw.ad_clicks a
join mart.fct_orders o
  on o.customer_id = a.customer_id
 and o.restaurant_id = a.restaurant_id
 and o.order_ts >= a.click_ts
 and o.is_delivered
group by a.click_id;

-- One row per Boost click.
create table mart.fct_clicks as
select
    a.click_id, a.campaign_id, a.restaurant_id, a.customer_id, a.click_ts,
    a.click_ts::date as click_date,
    (a.click_ts::date - date '2026-04-06') / 7 + 1 as week_no,
    a.platform, a.cost_inr,
    extract(hour from a.click_ts) < 8 as is_night_click,
    coalesce(m.within_24h, false) as led_to_order,
    m.click_id is not null as ordered_any_time_later
from raw.ad_clicks a
left join click_match m on m.click_id = a.click_id;
alter table mart.fct_clicks add primary key (click_id);
create index on mart.fct_clicks (restaurant_id);

-- Mark orders of any status that followed a click within 24 hours.
update mart.fct_orders o
set after_boost_click = true
where exists (
    select 1 from raw.ad_clicks a
    where a.customer_id = o.customer_id
      and a.restaurant_id = o.restaurant_id
      and o.order_ts >= a.click_ts
      and o.order_ts <= a.click_ts + interval '24 hours'
);

-- One row per campaign and day.
create table mart.fct_impressions as
select
    i.campaign_id, c.restaurant_id, i.date,
    (i.date - date '2026-04-06') / 7 + 1 as week_no,
    i.impressions, i.viewable_impressions
from raw.ad_impressions i
join raw.campaigns c on c.campaign_id = i.campaign_id;
alter table mart.fct_impressions add primary key (campaign_id, date);

-- One row per city, day, platform and app version.
create table mart.fct_sessions as
select
    city, date, (date - date '2026-04-06') / 7 + 1 as week_no,
    platform, app_version, sessions
from raw.sessions;
alter table mart.fct_sessions add primary key (city, date, platform, app_version);
