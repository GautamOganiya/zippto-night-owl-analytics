-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
-- Refunds are already linked via parent_order_id (stripping '-R') and attributed
-- to the parent order's IST date/city inside fact_delivered_orders.
SELECT
    RANK() OVER (ORDER BY SUM(gmv) - SUM(refund_amount_inr) DESC) AS city_rank,
    city_clean AS city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_amount_inr), 2) AS refunds_inr,
    ROUND(SUM(gmv) - SUM(refund_amount_inr), 2) AS net_gmv_inr
FROM fact_delivered_orders
WHERE is_post_launch = TRUE
GROUP BY city_clean
ORDER BY net_gmv_inr DESC;
