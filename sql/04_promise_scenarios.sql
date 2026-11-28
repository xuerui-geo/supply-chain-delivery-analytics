-- 04 · What delivery promise could each mode actually keep?
-- For every mode and every possible promise (0–6 days): share of orders delivered within it.
-- Uses a cumulative window over the actual-days distribution.

CREATE OR REPLACE TABLE promise_curve AS
WITH dist AS (
    SELECT shipping_mode, actual_days, COUNT(*) AS orders
    FROM orders GROUP BY 1, 2
),
grid AS (
    SELECT m.shipping_mode, d.promise_days
    FROM (SELECT DISTINCT shipping_mode FROM orders) m
    CROSS JOIN (SELECT range AS promise_days FROM range(0, 7)) d
)
SELECT g.shipping_mode,
       g.promise_days,
       COALESCE(SUM(dist.orders) FILTER (WHERE dist.actual_days <= g.promise_days), 0)
           / SUM(dist.orders)                         AS on_time_rate
FROM grid g
JOIN dist ON dist.shipping_mode = g.shipping_mode
GROUP BY 1, 2;

SELECT p.shipping_mode,
       ANY_VALUE(o.promised_days)                                                AS current_promise,
       ROUND(MAX(CASE WHEN p.promise_days = o.promised_days THEN p.on_time_rate END), 3) AS on_time_now,
       MIN(CASE WHEN p.on_time_rate >= 0.95 THEN p.promise_days END)              AS promise_for_95pct,
       ROUND(MAX(CASE WHEN p.promise_days = 4 THEN p.on_time_rate END), 3)       AS on_time_if_4_days,
       ROUND(MAX(CASE WHEN p.promise_days = 5 THEN p.on_time_rate END), 3)       AS on_time_if_5_days
FROM promise_curve p
JOIN (SELECT DISTINCT shipping_mode, promised_days FROM orders) o USING (shipping_mode)
GROUP BY 1
ORDER BY current_promise;
