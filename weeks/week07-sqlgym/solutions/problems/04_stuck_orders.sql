-- 04. Orders still 'placed' (never shipped) that were ordered before 2026-06-23.
--     How many days have they been waiting as of 2026-06-30?
-- Columns: order_id, customer_id, days_waiting (whole days: 2026-06-30 minus the order date)
-- Order:   days_waiting (longest first), then order_id. First 20 rows only.
SELECT order_id, customer_id, date '2026-06-30' - ordered_at::date AS days_waiting
FROM orders
WHERE status = 'placed' AND ordered_at < timestamptz '2026-06-23 00:00:00+00'
ORDER BY days_waiting DESC, order_id
LIMIT 20;
