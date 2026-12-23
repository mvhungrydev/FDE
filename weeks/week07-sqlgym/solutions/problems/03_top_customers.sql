-- 03. The 10 customers who spent the most, across all orders that weren't cancelled.
-- Columns: customer_id, name, total_spend (rounded to 2 places)
-- Order:   total_spend (highest first), then customer_id
SELECT c.customer_id, c.name, round(sum(oi.quantity * oi.unit_price), 2) AS total_spend
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
JOIN order_items oi ON oi.order_id = o.order_id
WHERE o.status <> 'cancelled'
GROUP BY c.customer_id, c.name
ORDER BY total_spend DESC, c.customer_id
LIMIT 10;
