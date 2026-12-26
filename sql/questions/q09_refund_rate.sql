-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
-- Refunds are attributed to the PARENT order's IST timestamp/daypart via parent_order_id.
SELECT
    CASE WHEN is_night THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(100.0 * SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) / COUNT(*), 2) AS order_refund_rate_pct,
    ROUND(SUM(gmv), 2) AS total_gmv_inr,
    ROUND(SUM(refund_amount_inr), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(refund_amount_inr) / SUM(gmv), 2) AS gmv_refund_rate_pct
FROM fact_delivered_orders
WHERE is_post_launch = TRUE
GROUP BY is_night
ORDER BY is_night DESC;
