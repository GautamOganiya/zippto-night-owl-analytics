-- Q6: Contribution margin per order for night and day since launch.
-- Primary formula follows cost_sheet.json verbatim:
--   net_revenue = 0.22 * (gmv - discount) + delivery_fee
--   cm_per_order = (SUM(net_revenue) - SUM(rider_cost) - SUM(packaging) - fixed_night_store_cost) / n_orders
-- Uses store_night_spine (16 night-enabled stores x 56 nights = 896 store-nights = Rs 2,060,800)
-- so zero-order store-nights are ALWAYS included.
WITH night_store_cost AS (
    SELECT
        COUNT(*) AS total_store_nights,
        SUM(fixed_night_store_cost_inr) AS total_fixed_store_cost_inr
    FROM store_night_spine
),
daypart_agg AS (
    SELECT
        is_night,
        COUNT(*) AS orders,
        SUM(net_revenue_inr) AS net_revenue_inr,
        SUM(rider_cost_per_order) AS rider_cost_inr,
        SUM(packaging_cost_per_order) AS packaging_cost_inr,
        SUM(refund_amount_inr) AS refund_gmv_inr,
        SUM(gross_margin_on_goods * refund_amount_inr) AS refund_margin_clawback_inr
    FROM fact_delivered_orders
    WHERE is_post_launch = TRUE
    GROUP BY is_night
)
SELECT
    CASE WHEN d.is_night THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    d.orders,
    ROUND(d.net_revenue_inr / d.orders, 2) AS net_revenue_per_order,
    ROUND(d.rider_cost_inr / d.orders, 2) AS rider_cost_per_order,
    ROUND(d.packaging_cost_inr / d.orders, 2) AS packaging_cost_per_order,
    ROUND(CASE WHEN d.is_night THEN n.total_fixed_store_cost_inr / d.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
    ROUND((d.net_revenue_inr - d.rider_cost_inr - d.packaging_cost_inr) / d.orders, 2) AS variable_cm_per_order,
    ROUND(
        (d.net_revenue_inr - d.rider_cost_inr - d.packaging_cost_inr
         - CASE WHEN d.is_night THEN n.total_fixed_store_cost_inr ELSE 0.0 END) / d.orders,
        2
    ) AS cm_per_order_inr,
    ROUND(
        (d.net_revenue_inr - d.refund_margin_clawback_inr - d.rider_cost_inr - d.packaging_cost_inr
         - CASE WHEN d.is_night THEN n.total_fixed_store_cost_inr ELSE 0.0 END) / d.orders,
        2
    ) AS cm_per_order_with_22pct_refund_adj_inr
FROM daypart_agg d
CROSS JOIN night_store_cost n
ORDER BY d.is_night DESC;
