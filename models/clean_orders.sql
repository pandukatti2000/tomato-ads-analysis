-- clean.orders: one row per order.
--   * Duplicates: keep one row per order_id. Empty customer_ids sort last,
--     so the copy that has a customer_id is the one kept.
--   * City: old names are changed to the names used in raw.restaurants.
--   * Orders with no customer_id are kept, because they are real orders.
--   * All statuses are kept. Filter to 'delivered' when calculating GMV.
create or replace view clean.orders as
select distinct on (order_id)
    order_id,
    restaurant_id,
    customer_id,
    case city
        when 'Bombay'    then 'Mumbai'
        when 'Calcutta'  then 'Kolkata'
        when 'New Delhi' then 'Delhi'
        when 'Bangalore' then 'Bengaluru'
        else city
    end as city,
    order_ts,
    platform,
    app_version,
    payment_method,
    items_value_inr,
    delivery_fee_inr,
    discount_inr,
    status
from raw.orders
order by order_id, customer_id
