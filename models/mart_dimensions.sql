-- Dimension tables of the star schema.

-- One row per city, with the date Boost launched there (from README.md).
create table mart.dim_city as
select
    city,
    case when city in ('Bengaluru', 'Hyderabad', 'Pune', 'Chennai')
         then date '2026-06-01' else date '2026-07-27' end as boost_launch_date,
    case when city in ('Bengaluru', 'Hyderabad', 'Pune', 'Chennai')
         then 'early' else 'late' end as launch_group
from (select distinct city from raw.restaurants) c;
alter table mart.dim_city add primary key (city);

-- One row per day. Week 1 starts on Monday 6 April 2026, the first day of data.
create table mart.dim_date as
select
    d::date as date,
    (d::date - date '2026-04-06') / 7 + 1 as week_no,
    date_trunc('week', d)::date as week_start,
    date_trunc('month', d)::date as month_start,
    trim(to_char(d, 'Day')) as day_name
from generate_series(timestamp '2026-04-06', timestamp '2026-10-04', interval '1 day') d;
alter table mart.dim_date add primary key (date);

-- One row per restaurant. ran_boost: got at least one Boost click.
create table mart.dim_restaurant as
select
    r.restaurant_id, r.name as restaurant_name, r.city, r.cuisine, r.rating,
    r.avg_item_price, r.onboarded_at,
    exists (select 1 from raw.ad_clicks a where a.restaurant_id = r.restaurant_id) as ran_boost
from raw.restaurants r;
alter table mart.dim_restaurant add primary key (restaurant_id);

-- One row per Boost campaign.
create table mart.dim_campaign as
select campaign_id, restaurant_id, start_date, end_date, cpc_bid_inr, daily_budget_inr, objective
from raw.campaigns;
alter table mart.dim_campaign add primary key (campaign_id);

-- One row per city and day: rain and festivals.
create table mart.city_calendar as
select date, city, rain_mm, is_festival, festival_name
from raw.calendar;
alter table mart.city_calendar add primary key (city, date);
