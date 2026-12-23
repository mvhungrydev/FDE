-- 16. Ticket resolution time by priority. For closed tickets, the median hours from
--     opened to closed (percentile_cont). Also count the tickets still open.
-- Columns: priority, closed, median_hours (rounded to 1 place), still_open
-- Order:   urgent, high, normal, low (most serious first, not alphabetical)
SELECT priority,
       count(*) FILTER (WHERE closed_at IS NOT NULL) AS closed,
       round((percentile_cont(0.5) WITHIN GROUP (
           ORDER BY extract(epoch FROM closed_at - opened_at) / 3600))::numeric, 1) AS median_hours,
       count(*) FILTER (WHERE closed_at IS NULL) AS still_open
FROM tickets
GROUP BY priority
ORDER BY array_position(ARRAY['urgent', 'high', 'normal', 'low'], priority);
