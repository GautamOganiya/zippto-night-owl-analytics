-- Q8: Night repeat rate: of customers with >= 1 night order since launch, what % placed 2 or more?
WITH per_customer AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM fact_delivered_orders
    WHERE is_post_launch = TRUE
      AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS active_night_customers,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct,
    ROUND(AVG(night_order_count), 3) AS avg_night_orders_per_active_user
FROM per_customer;
