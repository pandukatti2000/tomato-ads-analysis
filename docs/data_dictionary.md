# Data dictionary

## Star schema

`raw` holds the 7 CSV files unchanged. `clean.orders` removes duplicates and fixes city names. `mart` is the star schema used by the dashboards and the AI analyst.

```mermaid
erDiagram
    dim_city ||--o{ dim_restaurant : city
    dim_city ||--o{ city_calendar : city
    dim_city ||--o{ fct_sessions : city
    dim_restaurant ||--o| dim_campaign : restaurant_id
    dim_restaurant ||--o{ fct_orders : restaurant_id
    dim_restaurant ||--o{ fct_clicks : restaurant_id
    dim_restaurant ||--o{ fct_impressions : restaurant_id
    dim_restaurant ||--o{ restaurant_week : restaurant_id
    dim_date ||--o{ fct_orders : order_date
    dim_date ||--o{ fct_clicks : click_date
```

## Problems found in the raw data

| Problem | Size | What was done |
|---|---|---|
| Duplicate orders | 1,200 rows | One row kept per `order_id`, preferring the copy with a `customer_id` |
| Two names for one city (Bombay, Calcutta, New Delhi, Bangalore) | 4 cities | Changed to the names in `restaurants` |
| Orders with no `customer_id` | Fewer than 400 orders | Kept, because they are real orders. They cannot be matched to a click |
| Clicks between midnight and 8 am, when there are no orders | 17,518 clicks, 2.2% | Kept, because restaurants paid for them. See the warning below |
| Clicks before the campaign start date | 368 clicks | Kept, because impressions were also recorded then |

**Warning about click times.** 80% of night clicks led to an order, against 3.6% of daytime clicks. This is probably a recording problem and not a sign that night ads work better. Clicks that led to an order are spread evenly over all 24 hours, while the others are almost all in the daytime. So do not use the hour of a click to decide when to show ads. The incrementality estimate does not use click times.

## Tables

### mart.dim_city
One row per city.

| Column | Meaning |
|---|---|
| `city` | City name |
| `boost_launch_date` | When Boost started in the city |
| `launch_group` | `early` (1 June 2026) or `late` (27 July 2026) |

### mart.dim_date
One row per day, 6 April to 4 October 2026.

| Column | Meaning |
|---|---|
| `date` | Day |
| `week_no` | Week 1 to 26, counted from Monday 6 April 2026 |
| `week_start` | Monday of that week |
| `month_start` | First day of the month |
| `day_name` | Day of the week |

### mart.dim_restaurant
One row per restaurant.

| Column | Meaning |
|---|---|
| `restaurant_id` | Key |
| `restaurant_name` | Name |
| `city` | City |
| `cuisine` | Cuisine |
| `rating` | Customer rating |
| `avg_item_price` | Average price of an item, INR |
| `onboarded_at` | Date the restaurant joined Tomato |
| `ran_boost` | True if it got at least one Boost click |

### mart.dim_campaign
One row per Boost campaign.

| Column | Meaning |
|---|---|
| `campaign_id` | Key |
| `restaurant_id` | Advertiser |
| `start_date` | First day |
| `end_date` | Last day |
| `cpc_bid_inr` | The most the restaurant offers per click |
| `daily_budget_inr` | Spending limit per day. It was not always respected |
| `objective` | `orders` or `visibility` |

### mart.city_calendar
One row per city and day.

| Column | Meaning |
|---|---|
| `date` | Day |
| `city` | City |
| `rain_mm` | Rain in mm |
| `is_festival` | True on a festival |
| `festival_name` | Festival, empty on other days |

### mart.fct_orders
One row per order attempt.

| Column | Meaning |
|---|---|
| `order_id` | Key |
| `restaurant_id` | Restaurant |
| `customer_id` | Customer. Empty for a few orders |
| `city` | City |
| `order_ts` | Time of the order, IST |
| `order_date` | Day of the order |
| `week_no` | Week 1 to 26 |
| `platform` | `android`, `ios` or `web` |
| `app_version` | App version |
| `payment_method` | UPI, card, COD or wallet |
| `items_value_inr` | Value of the items. GMV is the sum of this for delivered orders |
| `delivery_fee_inr` | Delivery fee |
| `discount_inr` | Discount |
| `status` | `delivered`, `cancelled` or `payment_failed` |
| `is_delivered` | True if delivered |
| `after_boost_click` | True if the same customer clicked an ad of this restaurant in the 24 hours before |

### mart.fct_clicks
One row per Boost click.

| Column | Meaning |
|---|---|
| `click_id` | Key |
| `campaign_id` | Campaign |
| `restaurant_id` | Advertiser |
| `customer_id` | Customer who clicked |
| `click_ts` | Time of the click, IST |
| `click_date` | Day of the click |
| `week_no` | Week 1 to 26 |
| `platform` | Platform of the click |
| `cost_inr` | What the restaurant paid for the click |
| `is_night_click` | True between midnight and 8 am. See the warning above |
| `led_to_order` | True if the customer had a delivered order from this restaurant within 24 hours |
| `ordered_any_time_later` | The same, without a time limit |

### mart.fct_impressions
One row per campaign and day.

| Column | Meaning |
|---|---|
| `campaign_id` | Campaign |
| `restaurant_id` | Advertiser |
| `date` | Day |
| `week_no` | Week 1 to 26 |
| `impressions` | Times the ad was served |
| `viewable_impressions` | Times the ad was actually visible on screen |

### mart.fct_sessions
One row per city, day, platform and app version.

| Column | Meaning |
|---|---|
| `city` | City |
| `date` | Day |
| `week_no` | Week 1 to 26 |
| `platform` | Platform |
| `app_version` | App version |
| `sessions` | App sessions |

### mart.restaurant_week
One row per restaurant and week. Totals from the fact tables, so that the dashboards are fast.

| Column | Meaning |
|---|---|
| `restaurant_id` | Restaurant |
| `city` | City |
| `cuisine` | Cuisine |
| `week_no` | Week 1 to 26 |
| `impressions` | Impressions served |
| `clicks` | Clicks |
| `spend` | Ad spend, INR |
| `converted_clicks` | Clicks with `led_to_order` |
| `orders` | Delivered orders |
| `gmv` | GMV, INR |
| `credited_orders` | Delivered orders with `after_boost_click` |
| `credited_gmv` | GMV of those orders |

### mart.boost_incrementality
One row per result of `incrementality.py`.

| Column | Meaning |
|---|---|
| `metric` | Name of the result |
| `value` | Estimate |
| `ci_low` | Low end of the 95% range |
| `ci_high` | High end of the 95% range |
| `unit` | Unit |
| `note` | What it covers |

### mart.boost_effect_by_week
One row per week, 1 to 16.

| Column | Meaning |
|---|---|
| `week_no` | Week |
| `effect` | Extra orders per restaurant, early minus late advertisers |
| `ci_low` | Low end of the 95% range |
| `ci_high` | High end of the 95% range |

## Metric definitions

The [metric spec](metric_spec.md) left several questions open. These are the decisions. The AI analyst uses the same ones, from [semantic/metrics.yml](../semantic/metrics.yml).

| Open question | Decision | Why |
|---|---|---|
| Which revenue? | Items value, before discounts, without delivery fees | GMV is a gross figure for food sold. Subtracting discounts would lower it by 3.3% |
| Which orders count? | Delivered only | Cancelled and failed orders never became sales |
| Which attribution window? | 24 hours after the click, same customer and same restaurant | Orders arrive steadily for about 24 hours after a click, then the rate drops by about 90% |
| Which impressions? | Served | The spec says clicks divided by impressions. CTR on viewable impressions is 3.52% |
| What is a week? | 7 days from Monday 6 April 2026, the first day of the data | Every week is complete, and week 21 is the week of the Kolkata fall |
| What is an active campaign? | A day from `start_date` to `end_date` | These are the dates the restaurant chose |
| What is an advertiser? | A restaurant with at least one Boost click | Counting campaigns gives the same 411 |
| What is incremental ROAS? | Extra orders times average order value, divided by ad spend | Extra orders come from comparing early and late cities, not from clicks |
