-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS raw_rows_total,
    SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) AS utc_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct,
    SUM(CASE WHEN is_utc_raw AND is_test = FALSE THEN 1 ELSE 0 END) AS utc_raw_rows_non_test,
    SUM(CASE WHEN is_utc_raw AND status = 'DELIVERED' THEN 1 ELSE 0 END) AS utc_raw_rows_delivered,
    SUM(CASE WHEN is_utc_raw AND status = 'REFUNDED' THEN 1 ELSE 0 END) AS utc_raw_rows_refunded,
    SUM(CASE WHEN is_utc_raw AND status = 'CANCELLED' THEN 1 ELSE 0 END) AS utc_raw_rows_cancelled
FROM stg_orders_normalized;
