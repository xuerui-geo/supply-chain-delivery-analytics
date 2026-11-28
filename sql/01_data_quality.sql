-- 01 · Data quality and scope
-- raw = one row per order item (src/prepare_data.py, personal fields already removed).

-- 1a. Size and coverage
SELECT COUNT(*)                     AS order_items,
       COUNT(DISTINCT order_id)     AS orders,
       COUNT(DISTINCT product_card_id) AS products,
       MIN(order_date)              AS first_order,
       MAX(order_date)              AS last_order
FROM raw;

-- 1b. The catalogue changes in Oct 2017: far fewer products and markets, so the analysis stops at Sep 2017
SELECT CASE WHEN order_date < DATE '2017-10-01' THEN '1 · Jan 2015–Sep 2017' ELSE '2 · Oct 2017–Jan 2018' END AS period,
       COUNT(DISTINCT strftime(order_date, '%Y-%m')) AS months,
       COUNT(DISTINCT order_id)                      AS orders,
       COUNT(DISTINCT product_card_id)               AS products,
       COUNT(DISTINCT market)                        AS markets
FROM raw
GROUP BY 1
ORDER BY 1;

-- 1c. Is shipping information consistent within an order? (one mode and one ship date per order)
SELECT COUNT(*) AS orders,
       SUM(CASE WHEN modes > 1 THEN 1 ELSE 0 END)    AS orders_with_2plus_modes,
       SUM(CASE WHEN days > 1 THEN 1 ELSE 0 END)     AS orders_with_2plus_ship_days
FROM (SELECT order_id, COUNT(DISTINCT shipping_mode) AS modes, COUNT(DISTINCT days_for_shipping_real) AS days
      FROM raw GROUP BY 1);

-- 1d. Do the delivery fields agree with each other?
--     delivery_status should follow (actual days - scheduled days); late flag should match "Late delivery";
--     ship date - order date should equal the actual shipping days.
SELECT delivery_status,
       COUNT(*)                                                                         AS order_items,
       ROUND(AVG(days_for_shipping_real - days_for_shipment_scheduled), 2)              AS avg_days_late,
       ROUND(AVG(late_delivery_risk), 3)                                                AS late_flag_rate,
       ROUND(AVG(CASE WHEN date_diff('day', CAST(order_date AS DATE), CAST(shipping_date AS DATE))
                          = days_for_shipping_real THEN 1 ELSE 0 END), 3)              AS ship_date_matches
FROM raw
GROUP BY 1
ORDER BY 1;

-- 1e. Orders that never shipped (excluded from delivery metrics)
SELECT order_status, COUNT(DISTINCT order_id) AS orders
FROM raw
WHERE delivery_status = 'Shipping canceled'
GROUP BY 1;
