-- Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
-- Standard inclusive SLA: delivered_minutes <= promised_minutes.
-- Strict (<) sensitivity is included alongside for transparency.
SELECT
    CASE WHEN is_night THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders_lte,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct_lte,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes < promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct_strict_lt,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min
FROM fact_delivered_orders
WHERE is_post_launch = TRUE
GROUP BY is_night
ORDER BY is_night DESC;
