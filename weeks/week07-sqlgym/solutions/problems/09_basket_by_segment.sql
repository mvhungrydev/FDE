-- 09. Average order value by customer segment, excluding cancelled orders.
-- Columns: segment, orders, avg_order_value (rounded to 2 places)
-- Order:   avg_order_value (highest first)
WITH order_values AS (
    SELECT o.order_id, o.customer_id, sum(oi.quantity * oi.unit_price) AS value
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    WHERE o.status <> 'cancelled'
    GROUP BY o.order_id, o.customer_id
)
SELECT c.segment, count(*) AS orders, round(avg(ov.value), 2) AS avg_order_value
FROM order_values ov
JOIN customers c ON c.customer_id = ov.customer_id
GROUP BY c.segment
ORDER BY avg_order_value DESC;
