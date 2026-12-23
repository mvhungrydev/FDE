-- 12. For customers with at least 5 orders (any status), the average number of days
--     between one order and their next. Use LAG().
-- Columns: customer_id, orders, avg_gap_days (rounded to 1 place)
-- Order:   avg_gap_days (shortest first), then customer_id. First 10 rows only.
WITH gaps AS (
    SELECT customer_id,
           ordered_at - lag(ordered_at) OVER (PARTITION BY customer_id ORDER BY ordered_at) AS gap
    FROM orders
)
SELECT customer_id,
       count(*) AS orders,
       round((avg(extract(epoch FROM gap)) / 86400)::numeric, 1) AS avg_gap_days
FROM gaps
GROUP BY customer_id
HAVING count(*) >= 5
ORDER BY avg_gap_days, customer_id
LIMIT 10;
