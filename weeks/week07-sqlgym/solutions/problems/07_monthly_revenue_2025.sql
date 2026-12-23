-- 07. Monthly revenue and order count for 2025, excluding cancelled orders.
--     Use a CTE that first works out each order's value.
-- Columns: month (a date: the first day of the month), orders, revenue (rounded to 2 places)
-- Order:   month
WITH order_values AS (
    SELECT o.order_id, o.ordered_at, sum(oi.quantity * oi.unit_price) AS value
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    WHERE o.status <> 'cancelled'
      AND o.ordered_at >= timestamptz '2025-01-01 00:00:00+00'
      AND o.ordered_at < timestamptz '2026-01-01 00:00:00+00'
    GROUP BY o.order_id, o.ordered_at
)
SELECT date_trunc('month', ordered_at)::date AS month,
       count(*) AS orders,
       round(sum(value), 2) AS revenue
FROM order_values
GROUP BY month
ORDER BY month;
