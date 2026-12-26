-- 02_marts.sql
-- Purpose: Build clean dimensional model and analytical marts.
-- Critical design rules verified by DATA_AUDIT.md:
--   1. Refund rows carry order_id suffix '-R' (e.g. O0306630-R).
--      parent_order_id strips '-R' and links 100% to non-test DELIVERED orders.
--   2. Refund timestamps are stamped +6 hours (+21,600s) after parent order.
--      Always attribute refunds to the parent order's IST date/hour/night bucket.
--   3. Store-night calendar spine ends at MAX(order_date_ist) of DELIVERED orders
--      (2026-11-22 -> 56 post-launch nights x 16 stores = 896 store-nights),
--      excluding the 36 refund-only spillover rows stamped on 2026-11-23.

CREATE OR REPLACE TABLE dim_stores AS
SELECT
    TRIM(store_id) AS store_id,
    TRIM(city) AS city,
    LOWER(TRIM(night_enabled)) = 'true' AS night_enabled
FROM raw_stores;

CREATE OR REPLACE TABLE dim_riders AS
SELECT
    TRIM(rider_id) AS rider_id,
    TRIM(city) AS city
FROM raw_riders;

CREATE OR REPLACE TABLE dim_customers AS
SELECT
    TRIM(customer_id) AS customer_id,
    TRIM(city) AS city,
    CAST(signup_date AS DATE) AS signup_date
FROM raw_customers;

CREATE OR REPLACE TABLE dim_experiment AS
SELECT
    TRIM(customer_id) AS customer_id,
    TRIM(experiment_group) AS experiment_group,
    CAST(assigned_at AS DATE) AS assigned_at
FROM raw_experiment;

CREATE OR REPLACE TABLE dim_cost_rider_by_hour AS
SELECT
    CAST(hour AS INTEGER) AS hour,
    CAST(rider_cost_per_order AS DOUBLE) AS rider_cost_per_order
FROM raw_cost_rider_by_hour;

CREATE OR REPLACE TABLE dim_cost_sheet AS
SELECT
    CAST(gross_margin_on_goods AS DOUBLE) AS gross_margin_on_goods,
    CAST(packaging_cost_per_order AS DOUBLE) AS packaging_cost_per_order,
    CAST(night_store_cost_per_store_per_night_inr AS DOUBLE) AS night_store_cost_per_store_per_night_inr
FROM raw_cost_sheet;

-- Separate non-test REFUNDED rows and derive parent_order_id
CREATE OR REPLACE TABLE fact_refunds AS
SELECT
    order_id AS refund_order_id,
    regexp_replace(order_id, '-R$', '') AS parent_order_id,
    customer_id,
    store_id,
    rider_id,
    city_clean,
    created_at_ist AS refunded_at_ist,
    source_system,
    ABS(gmv) AS refund_amount_inr
FROM stg_orders_dedup
WHERE is_test = FALSE
  AND status = 'REFUNDED';

-- Non-test placed orders (DELIVERED + CANCELLED)
CREATE OR REPLACE TABLE fact_orders AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city_clean,
    o.created_at_ist,
    o.order_date_ist,
    o.order_hour_ist,
    o.is_night_raw_ts AS is_night,
    o.is_post_launch_raw_ts AS is_post_launch,
    o.week_num_raw_ts AS week_num,
    o.source_system,
    o.status,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    s.night_enabled AS store_night_enabled,
    e.experiment_group,
    COALESCE(r.refund_amount_inr, 0.0) AS refund_amount_inr,
    (r.refund_order_id IS NOT NULL) AS is_refunded,
    r.refunded_at_ist,
    rc.rider_cost_per_order,
    cs.gross_margin_on_goods,
    cs.packaging_cost_per_order,
    cs.night_store_cost_per_store_per_night_inr,
    -- Unit economics per order (before fixed night store cost allocation)
    (cs.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue_inr,
    (
        (cs.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee)
        - rc.rider_cost_per_order
        - cs.packaging_cost_per_order
    ) AS variable_cm_inr,
    -- On-time flag (delivered within promised minutes, inclusive <=)
    CASE
        WHEN o.status = 'DELIVERED' THEN (o.delivered_minutes <= o.promised_minutes)
        ELSE NULL
    END AS is_on_time
FROM stg_orders_dedup o
JOIN dim_stores s ON o.store_id = s.store_id
JOIN dim_experiment e ON o.customer_id = e.customer_id
JOIN dim_cost_rider_by_hour rc ON o.order_hour_ist = rc.hour
CROSS JOIN dim_cost_sheet cs
LEFT JOIN fact_refunds r ON o.order_id = r.parent_order_id
WHERE o.is_test = FALSE
  AND o.status IN ('DELIVERED', 'CANCELLED');

-- Clean DELIVERED orders mart (basis for all 12 official business questions)
CREATE OR REPLACE TABLE fact_delivered_orders AS
SELECT *
FROM fact_orders
WHERE status = 'DELIVERED';

-- Night store-night calendar spine (16 night-enabled stores x 56 post-launch nights)
-- Uses LEFT JOIN so any store-night with 0 orders still incurs ₹2,300 fixed cost.
CREATE OR REPLACE TABLE store_night_spine AS
WITH bounds AS (
    SELECT MAX(order_date_ist) AS max_delivered_date
    FROM fact_delivered_orders
    WHERE is_post_launch = TRUE
),
night_dates AS (
    SELECT CAST(d.dt AS DATE) AS night_date_ist
    FROM bounds b,
    LATERAL generate_series(DATE '2026-09-28', b.max_delivered_date, INTERVAL 1 DAY) AS d(dt)
),
night_stores AS (
    SELECT store_id, city
    FROM dim_stores
    WHERE night_enabled = TRUE
),
orders_by_sn AS (
    SELECT
        store_id,
        order_date_ist AS night_date_ist,
        COUNT(*) AS night_orders,
        SUM(gmv) AS gmv_inr,
        SUM(discount) AS discount_inr,
        SUM(delivery_fee) AS delivery_fee_inr,
        SUM(refund_amount_inr) AS refund_inr,
        SUM(net_revenue_inr) AS net_revenue_inr,
        SUM(rider_cost_per_order) AS rider_cost_inr,
        SUM(packaging_cost_per_order) AS packaging_cost_inr,
        SUM(variable_cm_inr) AS variable_cm_inr
    FROM fact_delivered_orders
    WHERE is_post_launch = TRUE
      AND is_night = TRUE
    GROUP BY store_id, order_date_ist
)
SELECT
    ns.store_id,
    ns.city,
    nd.night_date_ist,
    cs.night_store_cost_per_store_per_night_inr AS fixed_night_store_cost_inr,
    COALESCE(o.night_orders, 0) AS night_orders,
    COALESCE(o.gmv_inr, 0.0) AS gmv_inr,
    COALESCE(o.discount_inr, 0.0) AS discount_inr,
    COALESCE(o.delivery_fee_inr, 0.0) AS delivery_fee_inr,
    COALESCE(o.refund_inr, 0.0) AS refund_inr,
    COALESCE(o.net_revenue_inr, 0.0) AS net_revenue_inr,
    COALESCE(o.rider_cost_inr, 0.0) AS rider_cost_inr,
    COALESCE(o.packaging_cost_inr, 0.0) AS packaging_cost_inr,
    COALESCE(o.variable_cm_inr, 0.0) AS variable_cm_inr,
    COALESCE(o.variable_cm_inr, 0.0) - cs.night_store_cost_per_store_per_night_inr AS total_cm_inr,
    CASE
        WHEN COALESCE(o.night_orders, 0) > 0
            THEN cs.night_store_cost_per_store_per_night_inr / o.night_orders
        ELSE NULL
    END AS allocated_store_cost_per_order_inr
FROM night_stores ns
CROSS JOIN night_dates nd
CROSS JOIN dim_cost_sheet cs
LEFT JOIN orders_by_sn o
  ON ns.store_id = o.store_id
 AND nd.night_date_ist = o.night_date_ist;
