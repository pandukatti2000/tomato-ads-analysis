-- One row per restaurant and week, for the dashboards.
-- Each fact table is totalled on its own before joining, so that no rows are repeated.
create table mart.restaurant_week as
with k as (
    select restaurant_id, week_no, count(*) as clicks, sum(cost_inr) as spend,
           count(*) filter (where led_to_order) as converted_clicks
    from mart.fct_clicks group by 1, 2
), i as (
    select restaurant_id, week_no, sum(impressions) as impressions
    from mart.fct_impressions group by 1, 2
), o as (
    select restaurant_id, week_no, count(*) as orders, sum(items_value_inr) as gmv,
           count(*) filter (where after_boost_click) as credited_orders,
           sum(items_value_inr) filter (where after_boost_click) as credited_gmv
    from mart.fct_orders where is_delivered group by 1, 2
)
select
    r.restaurant_id, r.city, r.cuisine, w.week_no,
    coalesce(i.impressions, 0) as impressions, coalesce(k.clicks, 0) as clicks,
    coalesce(k.spend, 0) as spend, coalesce(k.converted_clicks, 0) as converted_clicks,
    coalesce(o.orders, 0) as orders, coalesce(o.gmv, 0) as gmv,
    coalesce(o.credited_orders, 0) as credited_orders, coalesce(o.credited_gmv, 0) as credited_gmv
from mart.dim_restaurant r
cross join (select distinct week_no from mart.dim_date) w
left join k on k.restaurant_id = r.restaurant_id and k.week_no = w.week_no
left join i on i.restaurant_id = r.restaurant_id and i.week_no = w.week_no
left join o on o.restaurant_id = r.restaurant_id and o.week_no = w.week_no;
alter table mart.restaurant_week add primary key (restaurant_id, week_no);
