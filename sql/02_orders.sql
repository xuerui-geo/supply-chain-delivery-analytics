-- 02 · Order-level shipment table (one row per order; items share one shipment)
-- Scope: orders placed Jan 2015–Sep 2017 that actually shipped (not canceled / suspected fraud).

CREATE OR REPLACE TABLE orders AS
SELECT
    order_id,
    MIN(order_date)                                  AS order_date,
    CAST(date_trunc('month', MIN(order_date)) AS DATE) AS order_month,
    ANY_VALUE(shipping_mode)                         AS shipping_mode,
    ANY_VALUE(days_for_shipment_scheduled)           AS promised_days,
    ANY_VALUE(days_for_shipping_real)                AS actual_days,
    ANY_VALUE(days_for_shipping_real) - ANY_VALUE(days_for_shipment_scheduled) AS days_late,
    MAX(late_delivery_risk)                          AS is_late,
    ANY_VALUE(market)                                AS market,
    ANY_VALUE(order_region)                          AS order_region,
    ANY_VALUE(order_country)                         AS order_country,
    ANY_VALUE(customer_segment)                      AS customer_segment,
    ANY_VALUE(type)                                  AS payment_type,
    arg_max(category_name, sales)                    AS main_category,
    COUNT(*)                                         AS items,
    SUM(order_item_quantity)                         AS units,
    SUM(sales)                                       AS sales,
    SUM(order_profit_per_order)                      AS profit
FROM raw
WHERE order_date < DATE '2017-10-01'
  AND delivery_status <> 'Shipping canceled'
GROUP BY order_id;

-- Validation
SELECT COUNT(*) AS orders, ROUND(AVG(is_late), 3) AS late_rate, MIN(order_date) AS first_order,
       MAX(order_date) AS last_order, ROUND(SUM(sales) / 1e6, 2) AS sales_m
FROM orders;
