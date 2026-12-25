# The 15 answers

Every query below runs on the `mart` tables. `tests/test_docs.py` runs each one and checks it against the answer in this table.
The working, the reasons for each definition and the checks are in [analysis.ipynb](../analysis.ipynb).

| # | Question | Answer |
|---|---|---|
| 1 | What was total GMV over the six months? | ₹440,228,493 |
| 2 | How many restaurants ran Boost at least once? | 411 |
| 3 | What is the overall CTR of Boost? | 2.29% |
| 4 | What share of Boost clicks led to an order? | 5.25% |
| 5 | What was total ad spend? | ₹7,774,394.02 |
| 6 | What is the ROAS of Boost the way sales measures it? | 3.12x |
| 7 | Which city has the highest CTR? | Ahmedabad, 3.33% |
| 8 | Which cuisine converts clicks to orders best? | Pizza, 5.97% |
| 9 | After launch, is the average order value different at restaurants that ran Boost? | No: ₹573.55 with Boost, ₹573.92 without |
| 10 | Which week had the lowest GMV in Kolkata, and by how much did it fall? | Week 21 (24 to 30 August), down ₹396,176 or 20.91% |
| 11 | What share of orders were cancelled, and what share failed at payment? | 3.95% cancelled, 1.59% failed at payment |
| 12 | Which restaurant spent the most on Boost, and how much? | Che Street Food Kitchen 93 (Chennai), ₹40,783.67 |
| 13 | What share of all ad spend comes from the top 10% of advertisers? | 18.83% |
| 14 | How did all-India GMV change in week 21 compared with week 20? | Up ₹114,736 or 0.67% |
| 15 | How many distinct customers clicked an ad and then ordered from that restaurant? | 43,177 |

## Q1. Total GMV

GMV is the value of items in delivered orders. Delivery fees are left out and discounts are not subtracted.

```sql
select sum(items_value_inr) as gmv
from mart.fct_orders
where is_delivered;
```

## Q2. Restaurants that ran Boost

A restaurant ran Boost if it got at least one click. Counting campaigns gives the same number.

```sql
select count(distinct restaurant_id) as restaurants
from mart.fct_clicks;
```

## Q3. Overall CTR

Clicks divided by impressions served. On viewable impressions it is 3.52%.

```sql
select round(100.0 * (select count(*) from mart.fct_clicks)
                   / (select sum(impressions) from mart.fct_impressions), 2) as ctr_pct;
```

## Q4. Clicks that led to an order

The same customer had a delivered order from the same restaurant within 24 hours after the click. It is 0.22% with a 1-hour window and 6.44% with 7 days.

```sql
select round(100.0 * count(*) filter (where led_to_order) / count(*), 2) as conversion_pct
from mart.fct_clicks;
```

## Q5. Ad spend

What restaurants paid for clicks, not their budgets or bids.

```sql
select sum(cost_inr) as ad_spend
from mart.fct_clicks;
```

## Q6. ROAS the way sales measures it

The value of delivered orders placed within 24 hours after a click, divided by ad spend. Each order counts once. This is not incremental ROAS, which is 0.53x.

```sql
select round((select sum(items_value_inr) from mart.fct_orders where is_delivered and after_boost_click)
           / (select sum(cost_inr) from mart.fct_clicks), 2) as roas;
```

## Q7. City with the highest CTR

Ahmedabad is also first on viewable impressions.

```sql
with clicks as (
    select r.city, count(*) as clicks
    from mart.fct_clicks k join mart.dim_restaurant r on r.restaurant_id = k.restaurant_id
    group by r.city
), shown as (
    select r.city, sum(i.impressions) as impressions
    from mart.fct_impressions i join mart.dim_restaurant r on r.restaurant_id = i.restaurant_id
    group by r.city
)
select city, round(100.0 * clicks / impressions, 2) as ctr_pct
from clicks join shown using (city)
order by ctr_pct desc;
```

## Q8. Cuisine that converts best

Same rule as Q4. Street Food is close behind at 5.75%.

```sql
select r.cuisine, round(100.0 * count(*) filter (where k.led_to_order) / count(*), 2) as conversion_pct
from mart.fct_clicks k join mart.dim_restaurant r on r.restaurant_id = k.restaurant_id
group by r.cuisine
order by conversion_pct desc;
```

## Q9. Average order value after launch

"After launch" uses the launch date of each city. The restaurants chose Boost themselves, so this is a comparison and not an effect of Boost.

```sql
select r.ran_boost, round(avg(o.items_value_inr), 2) as average_order_value
from mart.fct_orders o
join mart.dim_restaurant r on r.restaurant_id = o.restaurant_id
join mart.dim_city c on c.city = o.city
where o.is_delivered and o.order_date >= c.boost_launch_date
group by r.ran_boost
order by r.ran_boost desc;
```

## Q10. Lowest week in Kolkata

Weeks are counted from Monday 6 April 2026.

```sql
with weekly as (
    select week_no, sum(items_value_inr) as gmv
    from mart.fct_orders
    where is_delivered and city = 'Kolkata'
    group by week_no
), compared as (
    select week_no, gmv, gmv - lag(gmv) over (order by week_no) as change,
           round(100.0 * gmv / lag(gmv) over (order by week_no) - 100, 2) as change_pct
    from weekly
)
select week_no, change, change_pct, gmv
from compared
order by gmv
limit 1;
```

## Q11. Cancelled and failed orders

Both are shares of all order attempts.

```sql
select round(100.0 * count(*) filter (where status = 'cancelled') / count(*), 2) as cancelled_pct,
       round(100.0 * count(*) filter (where status = 'payment_failed') / count(*), 2) as payment_failed_pct
from mart.fct_orders;
```

## Q12. Biggest spender

Ad spend is the same as in Q5. Second place spent ₹39,767.56.

```sql
select r.restaurant_name, sum(k.cost_inr) as ad_spend
from mart.fct_clicks k join mart.dim_restaurant r on r.restaurant_id = k.restaurant_id
group by r.restaurant_id, r.restaurant_name
order by ad_spend desc
limit 1;
```

## Q13. Top 10% of advertisers

10% of 411 is 41.1, rounded down to 41.

```sql
with spend as (
    select restaurant_id, sum(cost_inr) as spend, row_number() over (order by sum(cost_inr) desc) as position
    from mart.fct_clicks
    group by restaurant_id
)
select round(100.0 * sum(spend) filter (where position <= (select floor(count(*) * 0.1) from spend)) / sum(spend), 2) as share_pct
from spend;
```

## Q14. All-India GMV in week 21

The rise hides the fall in Kolkata. The other 8 cities together rose by ₹510,912.

```sql
select sum(items_value_inr) filter (where week_no = 21) - sum(items_value_inr) filter (where week_no = 20) as change,
       round(100.0 * sum(items_value_inr) filter (where week_no = 21)
                   / sum(items_value_inr) filter (where week_no = 20) - 100, 2) as change_pct
from mart.fct_orders
where is_delivered;
```

## Q15. Customers who clicked and then ordered

There is no time limit, because the question does not give one. With the 24-hour rule it is 34,483.

```sql
select count(distinct customer_id) as customers
from mart.fct_clicks
where ordered_any_time_later;
```
