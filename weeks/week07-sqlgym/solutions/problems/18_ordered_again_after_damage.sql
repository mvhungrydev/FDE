-- 18. Did customers come back after a 'damaged item' ticket? For each such ticket, find
--     the customer's first order placed after the ticket was opened (NULL if none).
-- Columns: ticket_id, customer_id, opened_at, next_order_at
-- Order:   ticket_id. First 20 rows only.
SELECT t.ticket_id, t.customer_id, t.opened_at,
       (SELECT min(o.ordered_at)
        FROM orders o
        WHERE o.customer_id = t.customer_id AND o.ordered_at > t.opened_at) AS next_order_at
FROM tickets t
WHERE t.topic = 'damaged item'
ORDER BY t.ticket_id
LIMIT 20;
