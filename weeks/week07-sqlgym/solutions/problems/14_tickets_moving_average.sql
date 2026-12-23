-- 14. Tickets opened per day in May 2026, with a 7-day moving average (the day and the
--     6 days before it). Days with no tickets must appear with 0, and the average for
--     1 to 6 May must include the last days of April. Hint: generate_series.
-- Columns: day (date), tickets, avg_7d (rounded to 2 places)
-- Order:   day
WITH days AS (
    SELECT d::date AS day
    FROM generate_series(date '2026-04-25', date '2026-05-31', interval '1 day') AS d
), counts AS (
    SELECT days.day, count(t.ticket_id) AS tickets
    FROM days
    LEFT JOIN tickets t ON t.opened_at::date = days.day
    GROUP BY days.day
), averaged AS (
    SELECT day, tickets,
           round(avg(tickets) OVER (ORDER BY day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS avg_7d
    FROM counts
)
SELECT day, tickets, avg_7d
FROM averaged
WHERE day >= date '2026-05-01'
ORDER BY day;
