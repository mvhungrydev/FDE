-- 11. Daily revenue and a running total for January to March 2025, excluding cancelled orders.
--     Days are UTC calendar days. Only days that have orders appear.
-- Columns: day (date), revenue, running_revenue (both rounded to 2 places)
-- Order:   day
WITH daily AS (
    SELECT o.ordered_at::date AS day, sum(oi.quantity * oi.unit_price) AS revenue
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    WHERE o.status <> 'cancelled'
      AND o.ordered_at >= timestamptz '2025-01-01 00:00:00+00'
      AND o.ordered_at < timestamptz '2025-04-01 00:00:00+00'
    GROUP BY day
)
SELECT day,
       round(revenue, 2) AS revenue,
       round(sum(revenue) OVER (ORDER BY day), 2) AS running_revenue
FROM daily
ORDER BY day;
