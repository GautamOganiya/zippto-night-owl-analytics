# Zippto Night Owl — Official Answer Table (Q1–Q12)

All answers are generated directly by executing the standalone SQL files in `sql/questions/` against the validated DuckDB warehouse (`data/processed/zippto_night_owl.duckdb`).

## Summary Table

| Q# | Question | Answer | SQL File |
| ---: | --- | --- | --- |
| **Q1** | How many delivered orders are there after cleaning (all 16 weeks)? | 316,981 delivered orders | `sql/questions/q01_delivered_orders.sql` |
| **Q2** | What is the net GMV (GMV minus refunds) by city since launch? Rank the cities. | #1 Bengaluru: ₹32,123,771.74; #2 Mumbai: ₹29,164,027.49; #3 Gurugram: ₹17,017,372.66; #4 Hyderabad: ₹16,815,852.52 | `sql/questions/q02_net_gmv_by_city.sql` |
| **Q3** | What share of orders since launch are night orders (%)? | 16.89% (29,343 / 173,726) | `sql/questions/q03_night_share.sql` |
| **Q4** | What is the average order value (GMV) of night orders and of day orders since launch? | Night (00:00-04:00 IST): ₹475.08; Day (04:00-24:00 IST): ₹575.30 | `sql/questions/q04_aov_night_vs_day.sql` |
| **Q5** | What is the on-time % (delivered within the promised minutes) for night and for day orders since launch? | Night (00:00-04:00 IST): 80.31% (<=) [strict <: 71.66%]; Day (04:00-24:00 IST): 66.58% (<=) [strict <: 55.62%] | `sql/questions/q05_ontime_pct.sql` |
| **Q6** | What is the contribution margin per order for night and for day orders since launch? | Night (00:00-04:00 IST): −₹21.52 (w/ 22% refund adj: −₹24.36); Day (04:00-24:00 IST): ₹97.17 (w/ 22% refund adj: ₹94.88) | `sql/questions/q06_contribution_margin.sql` |
| **Q7** | Which city has the most negative contribution margin per night order? | Hyderabad (−₹52.14/order) — All: Hyderabad −₹52.14, Gurugram −₹50.65, Mumbai −₹9.41, Bengaluru −₹1.77 | `sql/questions/q07_worst_city_night_cm.sql` |
| **Q8** | What is the night repeat rate (% of active night customers with >= 2 night orders since launch)? | 85.72% (7,687 / 8,968) | `sql/questions/q08_night_repeat_rate.sql` |
| **Q9** | What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch? | Night (00:00-04:00 IST): 2.72% of GMV (4.62% of orders); Day (04:00-24:00 IST): 1.81% of GMV (2.99% of orders) | `sql/questions/q09_refund_rate.sql` |
| **Q10** | How many duplicate order rows did you remove? | 3,702 raw excess rows (non-test: 3,685; delivered: 3,477; non-test delivered: 3,461) | `sql/questions/q10_duplicates_removed.sql` |
| **Q11** | How many raw rows have timestamps stamped in UTC? | 102,224 raw rows (30.04%; non-test: 101,970) | `sql/questions/q11_utc_raw_rows.sql` |
| **Q12** | Experiment: night orders per assigned user (free_delivery vs control) and % lift? | free_delivery: 0.74671 (15,754/21,098); control: 0.65013 (13,589/20,902); Lift: +14.85% | `sql/questions/q12_experiment_lift.sql` |

## Queries & Detailed Output

### Q1: How many delivered orders are there after cleaning (all 16 weeks)?
**Answer:** 316,981 delivered orders

```sql
-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT
    COUNT(*) AS delivered_orders_clean
FROM fact_delivered_orders;
```

### Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
**Answer:** #1 Bengaluru: ₹32,123,771.74; #2 Mumbai: ₹29,164,027.49; #3 Gurugram: ₹17,017,372.66; #4 Hyderabad: ₹16,815,852.52

```sql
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
```

### Q3: What share of orders since launch are night orders (%)?
**Answer:** 16.89% (29,343 / 173,726)

```sql
-- Q3: What share of orders since launch are night orders (%)?
SELECT
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
    COUNT(*) AS total_post_launch_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
FROM fact_delivered_orders
WHERE is_post_launch = TRUE;
```

### Q4: What is the average order value (GMV) of night orders and of day orders since launch?
**Answer:** Night (00:00-04:00 IST): ₹475.08; Day (04:00-24:00 IST): ₹575.30

```sql
-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
SELECT
    CASE WHEN is_night THEN 'Night (00:00-04:00 IST)' ELSE 'Day (04:00-24:00 IST)' END AS daypart,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS total_gmv_inr,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr,
    ROUND(AVG(gmv - discount), 2) AS avg_net_goods_after_discount_inr
FROM fact_delivered_orders
WHERE is_post_launch = TRUE
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
**Answer:** Night (00:00-04:00 IST): 80.31% (<=) [strict <: 71.66%]; Day (04:00-24:00 IST): 66.58% (<=) [strict <: 55.62%]

```sql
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
```

### Q6: What is the contribution margin per order for night and for day orders since launch?
**Answer:** Night (00:00-04:00 IST): −₹21.52 (w/ 22% refund adj: −₹24.36); Day (04:00-24:00 IST): ₹97.17 (w/ 22% refund adj: ₹94.88)

```sql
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
```

### Q7: Which city has the most negative contribution margin per night order?
**Answer:** Hyderabad (−₹52.14/order) — All: Hyderabad −₹52.14, Gurugram −₹50.65, Mumbai −₹9.41, Bengaluru −₹1.77

```sql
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
```

### Q8: What is the night repeat rate (% of active night customers with >= 2 night orders since launch)?
**Answer:** 85.72% (7,687 / 8,968)

```sql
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
```

### Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
**Answer:** Night (00:00-04:00 IST): 2.72% of GMV (4.62% of orders); Day (04:00-24:00 IST): 1.81% of GMV (2.99% of orders)

```sql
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
```

### Q10: How many duplicate order rows did you remove?
**Answer:** 3,702 raw excess rows (non-test: 3,685; delivered: 3,477; non-test delivered: 3,461)

```sql
-- Q10: How many duplicate order rows did you remove?
-- Headline: all excess duplicate order_id rows across raw_orders (3,702).
-- Sub-breakdowns provided alongside for full audit transparency.
SELECT
    (SELECT COUNT(*) FROM raw_orders) AS raw_rows,
    (SELECT COUNT(*) FROM stg_orders_dedup) AS unique_order_ids,
    (SELECT COUNT(*) FROM audit_duplicate_rows) AS duplicate_rows_removed_all_raw,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE is_test = FALSE) AS duplicate_rows_non_test,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE status = 'DELIVERED') AS duplicate_rows_delivered_all,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE status = 'DELIVERED' AND is_test = FALSE) AS duplicate_rows_delivered_non_test,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE status = 'REFUNDED') AS duplicate_rows_refunded,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE status = 'CANCELLED') AS duplicate_rows_cancelled;
```

### Q11: How many raw rows have timestamps stamped in UTC?
**Answer:** 102,224 raw rows (30.04%; non-test: 101,970)

```sql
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
```

### Q12: Experiment: night orders per assigned user (free_delivery vs control) and % lift?
**Answer:** free_delivery: 0.74671 (15,754/21,098); control: 0.65013 (13,589/20,902); Lift: +14.85%

```sql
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
```
