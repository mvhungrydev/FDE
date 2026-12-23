-- 05. How many customers have never placed a single order?
-- Columns: customers
SELECT count(*) AS customers
FROM customers c
WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.customer_id);
