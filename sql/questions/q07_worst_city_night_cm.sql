-- Q7: Which city has the most negative contribution margin per night order?
-- Uses store_night_spine (4 night-enabled stores x 56 nights = 224 store-nights/city = Rs 515,200/city).
SELECT
    city,
    COUNT(*) AS store_nights,
    SUM(night_orders) AS night_orders,
    ROUND(AVG(night_orders), 2) AS avg_orders_per_store_night,
    ROUND(SUM(net_revenue_inr) / SUM(night_orders), 2) AS net_revenue_per_order,
    ROUND(SUM(rider_cost_inr) / SUM(night_orders), 2) AS rider_cost_per_order,
    ROUND(SUM(packaging_cost_inr) / SUM(night_orders), 2) AS packaging_cost_per_order,
    ROUND(SUM(fixed_night_store_cost_inr) / SUM(night_orders), 2) AS night_store_cost_per_order,
    ROUND(SUM(variable_cm_inr) / SUM(night_orders), 2) AS variable_cm_per_order,
    ROUND(SUM(total_cm_inr) / SUM(night_orders), 2) AS cm_per_night_order_inr,
    ROUND((SUM(total_cm_inr) - 0.22 * SUM(refund_inr)) / SUM(night_orders), 2) AS cm_per_night_order_refund_adj_inr
FROM store_night_spine
GROUP BY city
ORDER BY cm_per_night_order_inr ASC;
