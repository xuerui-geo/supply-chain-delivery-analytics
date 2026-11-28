-- 03 · Delivery performance: what drives late orders?

-- 3a. By shipping mode: promised vs actual days
SELECT shipping_mode,
       COUNT(*)                                     AS orders,
       ROUND(COUNT(*) / SUM(COUNT(*)) OVER (), 3)   AS share_of_orders,
       ANY_VALUE(promised_days)                     AS promised_days,
       ROUND(AVG(actual_days), 2)                   AS avg_actual_days,
       MIN(actual_days)                             AS min_actual,
       MAX(actual_days)                             AS max_actual,
       ROUND(AVG(is_late), 3)                       AS late_rate
FROM orders
GROUP BY 1
ORDER BY promised_days;

-- 3b. Distribution of actual delivery days by mode
--     (Second Class and Standard Class have the same distribution: paying for Second Class buys a tighter promise, not faster delivery)
SELECT shipping_mode,
       actual_days,
       COUNT(*)                                                              AS orders,
       ROUND(COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY shipping_mode), 3)  AS share_within_mode
FROM orders
GROUP BY 1, 2
ORDER BY 1, 2;

-- 3c. Late rate by market, segment and payment type, overall and within Standard Class
--     (if geography or customer type mattered, the rates would differ; they barely do)
SELECT 'market' AS dimension, market AS value, COUNT(*) AS orders, ROUND(AVG(is_late), 3) AS late_rate,
       ROUND(AVG(CASE WHEN shipping_mode = 'Standard Class' THEN is_late END), 3) AS late_rate_standard_class
FROM orders GROUP BY 2
UNION ALL
SELECT 'customer_segment', customer_segment, COUNT(*), ROUND(AVG(is_late), 3),
       ROUND(AVG(CASE WHEN shipping_mode = 'Standard Class' THEN is_late END), 3)
FROM orders GROUP BY 2
UNION ALL
SELECT 'payment_type', payment_type, COUNT(*), ROUND(AVG(is_late), 3),
       ROUND(AVG(CASE WHEN shipping_mode = 'Standard Class' THEN is_late END), 3)
FROM orders GROUP BY 2
ORDER BY 1, 3 DESC;

-- 3d. Late rate by month: flat, so no seasonality or capacity crunch
SELECT order_month,
       COUNT(*)                     AS orders,
       ROUND(AVG(is_late), 3)       AS late_rate
FROM orders
GROUP BY 1
ORDER BY 1;

-- 3e. Late orders and their sales by mode (what is at stake)
SELECT shipping_mode,
       SUM(is_late)                                   AS late_orders,
       ROUND(SUM(is_late) / 33.0)                     AS late_orders_per_month,
       ROUND(SUM(CASE WHEN is_late = 1 THEN sales END) / 1e6, 2) AS late_sales_m
FROM orders
GROUP BY 1
ORDER BY late_orders DESC;
