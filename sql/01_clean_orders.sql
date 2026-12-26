-- 01_clean_orders.sql
-- Purpose: Standardize raw_orders into normalized staging tables while preserving
--          immutable raw_* tables for Q10 (duplicates) and Q11 (UTC raw rows).
-- Timezone rule:
--   - source_system = 'legacy_pos' (ISO-8601 ending in 'Z') -> UTC -> +330 min = IST
--   - source_system = 'app' (naive YYYY-MM-DD HH:MM:SS)     -> already IST
-- Night rule: 00:00 <= IST time < 04:00 (order_hour_ist IN (0, 1, 2, 3))
-- Launch rule: created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'

CREATE OR REPLACE TABLE stg_orders_normalized AS
WITH parsed AS (
    SELECT
        TRIM(order_id) AS order_id,
        TRIM(customer_id) AS customer_id,
        TRIM(store_id) AS store_id,
        TRIM(rider_id) AS rider_id,
        city AS city_raw,
        CASE
            WHEN LOWER(TRIM(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
            WHEN LOWER(TRIM(city)) IN ('mumbai', 'bombay') THEN 'Mumbai'
            WHEN LOWER(TRIM(city)) IN ('gurugram', 'gurgaon') THEN 'Gurugram'
            WHEN LOWER(TRIM(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
            ELSE 'UNMAPPED:' || city
        END AS city_clean,
        created_at AS created_at_raw,
        ends_with(created_at, 'Z') AS is_utc_raw,
        CASE
            WHEN ends_with(created_at, 'Z')
                THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ')::TIMESTAMP + INTERVAL 330 MINUTE
            ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S')::TIMESTAMP
        END AS created_at_ist,
        TRIM(source_system) AS source_system,
        UPPER(TRIM(status)) AS status,
        CAST(gmv AS DOUBLE) AS gmv,
        CAST(discount AS DOUBLE) AS discount,
        CAST(delivery_fee AS DOUBLE) AS delivery_fee,
        NULLIF(TRIM(promo_code), '') AS promo_code,
        CAST(promised_minutes AS INTEGER) AS promised_minutes,
        CASE
            WHEN TRIM(COALESCE(delivered_minutes, '')) = '' THEN NULL
            ELSE CAST(delivered_minutes AS DOUBLE)
        END AS delivered_minutes,
        LOWER(TRIM(is_test)) = 'true' AS is_test
    FROM raw_orders
)
SELECT
    *,
    CAST(created_at_ist AS DATE) AS order_date_ist,
    CAST(EXTRACT(HOUR FROM created_at_ist) AS INTEGER) AS order_hour_ist,
    (EXTRACT(HOUR FROM created_at_ist) >= 0 AND EXTRACT(HOUR FROM created_at_ist) < 4) AS is_night_raw_ts,
    (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS is_post_launch_raw_ts,
    CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', CAST(created_at_ist AS DATE)) / 7) + 1 AS INTEGER) AS week_num_raw_ts,
    ROW_NUMBER() OVER (
        PARTITION BY order_id
        ORDER BY
            CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
            created_at_ist,
            city_clean
    ) AS dedup_rn
FROM parsed;

CREATE OR REPLACE TABLE stg_orders_dedup AS
SELECT * EXCLUDE (dedup_rn)
FROM stg_orders_normalized
WHERE dedup_rn = 1;

CREATE OR REPLACE TABLE audit_duplicate_rows AS
SELECT * EXCLUDE (dedup_rn)
FROM stg_orders_normalized
WHERE dedup_rn > 1;

CREATE OR REPLACE TABLE audit_test_orders AS
SELECT *
FROM stg_orders_dedup
WHERE is_test = TRUE;
