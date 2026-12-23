-- 01. How many customers live in each state?
-- Columns: state, customers
-- Order:   customers (most first), then state
SELECT state, count(*) AS customers
FROM customers
GROUP BY state
ORDER BY customers DESC, state;
