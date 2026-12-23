-- 06. Late delivery rate per carrier. A delivery is late when the date it was
--     delivered is after promised_by. Only count shipments that have been delivered.
-- Columns: carrier, deliveries, late, late_pct (percentage, rounded to 1 place)
-- Order:   late_pct (worst first), then carrier
SELECT carrier,
       count(*) AS deliveries,
       count(*) FILTER (WHERE delivered_at::date > promised_by) AS late,
       round(100.0 * count(*) FILTER (WHERE delivered_at::date > promised_by) / count(*), 1) AS late_pct
FROM shipments
WHERE delivered_at IS NOT NULL
GROUP BY carrier
ORDER BY late_pct DESC, carrier;
