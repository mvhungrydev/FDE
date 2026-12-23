-- 19. Gaps and islands: find runs of consecutive days on which at least one enterprise
--     customer placed an order (any status). Show the 5 longest runs.
-- Columns: streak_start, streak_end, days
-- Order:   days (longest first), then streak_start
WITH days AS (
    SELECT DISTINCT o.ordered_at::date AS day
    FROM orders o
    JOIN customers c ON c.customer_id = o.customer_id
    WHERE c.segment = 'enterprise'
), grouped AS (
    SELECT day, day - (row_number() OVER (ORDER BY day))::integer AS island
    FROM days
)
SELECT min(day) AS streak_start, max(day) AS streak_end, count(*) AS days
FROM grouped
GROUP BY island
ORDER BY days DESC, streak_start
LIMIT 5;
