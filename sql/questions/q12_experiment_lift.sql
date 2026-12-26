-- Q12: Experiment — night orders per assigned user (free_delivery vs control) and % lift.
-- Denominator MUST be ALL assigned users (including users with 0 night orders).
WITH user_metrics AS (
    SELECT
        e.experiment_group,
        e.customer_id,
        COUNT(o.order_id) AS night_orders,
        COALESCE(SUM(o.variable_cm_inr), 0.0) AS night_variable_cm_inr
    FROM dim_experiment e
    LEFT JOIN fact_delivered_orders o
      ON e.customer_id = o.customer_id
     AND o.is_post_launch = TRUE
     AND o.is_night = TRUE
    GROUP BY e.experiment_group, e.customer_id
),
group_agg AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) AS active_night_users,
        SUM(night_orders) AS total_night_orders,
        AVG(night_orders) AS night_orders_per_assigned_user,
        AVG(night_variable_cm_inr) AS variable_cm_per_assigned_user
    FROM user_metrics
    GROUP BY experiment_group
)
SELECT
    g.experiment_group,
    g.assigned_users,
    g.active_night_users,
    g.total_night_orders,
    ROUND(g.night_orders_per_assigned_user, 5) AS night_orders_per_assigned_user,
    ROUND(g.variable_cm_per_assigned_user, 2) AS variable_cm_per_assigned_user_inr,
    ROUND(
        100.0 * (
            (SELECT night_orders_per_assigned_user FROM group_agg WHERE experiment_group = 'free_delivery')
            / (SELECT night_orders_per_assigned_user FROM group_agg WHERE experiment_group = 'control')
            - 1.0
        ),
        2
    ) AS lift_pct_free_vs_control
FROM group_agg g
ORDER BY g.experiment_group DESC;
