"""Deep analytical engine: unit economics, SLA, refunds, experiment & sensitivities.

Reads strictly from the validated DuckDB warehouse and exports verified metrics
to output/analysis_summary.json so reports, CFO memo, tests, and dashboard never
drift or contain hardcoded guesses.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb
import numpy as np
from scipy import stats

from src.config import DB_PATH, OUTPUT_DIR


def _welch_summary(fd_vals: np.ndarray, ct_vals: np.ndarray) -> dict:
    n_fd, n_ct = len(fd_vals), len(ct_vals)
    m_fd, m_ct = float(fd_vals.mean()), float(ct_vals.mean())
    v_fd, v_ct = float(fd_vals.var(ddof=1)), float(ct_vals.var(ddof=1))
    diff = m_fd - m_ct
    se = math.sqrt(v_fd / n_fd + v_ct / n_ct)
    t_res = stats.ttest_ind(fd_vals, ct_vals, equal_var=False)
    # Welch-Satterthwaite degrees of freedom for exact 95% CI
    df_ws = ((v_fd / n_fd + v_ct / n_ct) ** 2) / (
        ((v_fd / n_fd) ** 2) / (n_fd - 1) + ((v_ct / n_ct) ** 2) / (n_ct - 1)
    )
    t_crit = float(stats.t.ppf(0.975, df_ws))
    ci_low, ci_high = diff - t_crit * se, diff + t_crit * se
    lift_pct = (m_fd / m_ct - 1.0) * 100.0 if m_ct != 0 else 0.0
    lift_ci_low = (ci_low / m_ct) * 100.0 if m_ct != 0 else 0.0
    lift_ci_high = (ci_high / m_ct) * 100.0 if m_ct != 0 else 0.0
    return {
        "free_delivery_mean": round(m_fd, 6),
        "control_mean": round(m_ct, 6),
        "diff": round(diff, 6),
        "diff_ci95": [round(ci_low, 6), round(ci_high, 6)],
        "lift_pct": round(lift_pct, 2),
        "lift_ci95_pct": [round(lift_ci_low, 2), round(lift_ci_high, 2)],
        "t_stat": round(float(t_res.statistic), 4),
        "p_value": float(t_res.pvalue),
        "n_free_delivery": n_fd,
        "n_control": n_ct,
    }


def generate_analysis_summary(db_path: Path = DB_PATH) -> dict:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        # 1. Cleaning & Audit Trail
        cleaning = con.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM raw_orders) AS raw_rows,
                (SELECT COUNT(*) FROM audit_duplicate_rows) AS duplicate_excess_rows,
                (SELECT COUNT(*) FROM audit_test_orders) AS test_orders_dedup,
                (SELECT COUNT(*) FROM stg_orders_normalized WHERE is_test = TRUE) AS test_rows_raw,
                (SELECT COUNT(*) FROM stg_orders_normalized WHERE is_utc_raw = TRUE) AS utc_raw_rows,
                (SELECT COUNT(*) FROM stg_orders_normalized WHERE city_raw NOT IN ('Bengaluru','Mumbai','Gurugram','Hyderabad')) AS non_canonical_city_raw_rows,
                (SELECT COUNT(*) FROM fact_refunds) AS refunds_dedup,
                (SELECT COUNT(*) FROM fact_orders WHERE status = 'CANCELLED') AS cancelled_dedup,
                (SELECT COUNT(*) FROM fact_delivered_orders) AS delivered_clean,
                (SELECT COUNT(*) FROM fact_delivered_orders WHERE is_post_launch = FALSE) AS pre_launch_delivered,
                (SELECT COUNT(*) FROM fact_delivered_orders WHERE is_post_launch = TRUE AND is_night = FALSE) AS post_launch_day_delivered,
                (SELECT COUNT(*) FROM fact_delivered_orders WHERE is_post_launch = TRUE AND is_night = TRUE) AS post_launch_night_delivered
            """
        ).df().to_dict(orient="records")[0]

        # UTC misclassification impact (if legacy_pos treated as IST)
        utc_impact = con.execute(
            """
            WITH raw_dedup AS (
                SELECT
                    *,
                    CAST(SUBSTR(created_at_raw, 12, 2) AS INTEGER) AS raw_hour
                FROM stg_orders_dedup
                WHERE is_test = FALSE AND status = 'DELIVERED' AND is_utc_raw = TRUE
            )
            SELECT
                SUM(CASE WHEN NOT is_post_launch_raw_ts AND raw_hour BETWEEN 0 AND 3 THEN 1 ELSE 0 END) AS fake_pre_launch_night,
                SUM(CASE WHEN is_post_launch_raw_ts AND order_hour_ist BETWEEN 0 AND 3 AND raw_hour >= 4 THEN 1 ELSE 0 END) AS misclassified_night_to_day,
                SUM(CASE WHEN is_post_launch_raw_ts AND order_hour_ist >= 4 AND raw_hour BETWEEN 0 AND 3 THEN 1 ELSE 0 END) AS misclassified_day_to_night
            FROM raw_dedup
            """
        ).df().to_dict(orient="records")[0]

        # 2. City-level Night Unit Economics & Break-even
        city_night = con.execute(
            """
            SELECT
                city,
                COUNT(*) AS store_nights,
                SUM(night_orders) AS night_orders,
                MIN(night_orders) AS min_orders_per_sn,
                MAX(night_orders) AS max_orders_per_sn,
                ROUND(AVG(night_orders), 2) AS avg_orders_per_sn,
                ROUND(SUM(gmv_inr), 2) AS gmv_inr,
                ROUND(SUM(refund_inr), 2) AS refund_inr,
                ROUND(100.0 * SUM(refund_inr) / SUM(gmv_inr), 2) AS refund_rate_gmv_pct,
                ROUND(SUM(net_revenue_inr) / SUM(night_orders), 2) AS net_rev_per_order,
                ROUND(SUM(rider_cost_inr) / SUM(night_orders), 2) AS rider_cost_per_order,
                ROUND(SUM(packaging_cost_inr) / SUM(night_orders), 2) AS packaging_per_order,
                ROUND(SUM(variable_cm_inr) / SUM(night_orders), 2) AS var_cm_per_order,
                ROUND(SUM(fixed_night_store_cost_inr) / SUM(night_orders), 2) AS fixed_store_cost_per_order,
                ROUND(SUM(total_cm_inr) / SUM(night_orders), 2) AS total_cm_per_order,
                ROUND(SUM(total_cm_inr), 2) AS total_cm_inr,
                ROUND(2300.0 / (SUM(variable_cm_inr) / SUM(night_orders)), 1) AS breakeven_orders_per_sn
            FROM store_night_spine
            GROUP BY city
            ORDER BY total_cm_per_order ASC
            """
        ).df().to_dict(orient="records")

        # Total night P&L + 56 vs 57 nights sensitivity
        night_pnl = con.execute(
            """
            SELECT
                COUNT(*) AS store_nights_56,
                SUM(night_orders) AS night_orders,
                ROUND(SUM(gmv_inr), 2) AS gmv_inr,
                ROUND(SUM(discount_inr), 2) AS discount_inr,
                ROUND(SUM(delivery_fee_inr), 2) AS delivery_fee_inr,
                ROUND(SUM(refund_inr), 2) AS refund_inr,
                ROUND(SUM(net_revenue_inr), 2) AS net_revenue_inr,
                ROUND(SUM(rider_cost_inr), 2) AS rider_cost_inr,
                ROUND(SUM(packaging_cost_inr), 2) AS packaging_cost_inr,
                ROUND(SUM(fixed_night_store_cost_inr), 2) AS fixed_store_cost_56n_inr,
                ROUND(SUM(variable_cm_inr), 2) AS variable_cm_inr,
                ROUND(SUM(total_cm_inr), 2) AS total_cm_56n_inr,
                ROUND(SUM(variable_cm_inr) / SUM(night_orders), 2) AS var_cm_per_order,
                ROUND(SUM(total_cm_inr) / SUM(night_orders), 2) AS total_cm_56n_per_order,
                ROUND((SUM(variable_cm_inr) - 16 * 57 * 2300.0) / SUM(night_orders), 2) AS total_cm_57n_per_order,
                ROUND((SUM(total_cm_inr) - 0.22 * SUM(refund_inr)) / SUM(night_orders), 2) AS total_cm_56n_ref22_per_order,
                ROUND((SUM(total_cm_inr) - SUM(refund_inr)) / SUM(night_orders), 2) AS total_cm_56n_ref100_per_order,
                ROUND(2300.0 / (SUM(variable_cm_inr) / SUM(night_orders)), 1) AS breakeven_orders_per_sn
            FROM store_night_spine
            """
        ).df().to_dict(orient="records")[0]

        # 3. Store-level night summary (16 stores)
        store_night = con.execute(
            """
            SELECT
                store_id,
                city,
                COUNT(*) AS store_nights,
                SUM(night_orders) AS night_orders,
                ROUND(AVG(night_orders), 2) AS avg_orders_per_sn,
                ROUND(SUM(variable_cm_inr) / SUM(night_orders), 2) AS var_cm_per_order,
                ROUND(SUM(total_cm_inr) / SUM(night_orders), 2) AS total_cm_per_order,
                ROUND(SUM(total_cm_inr), 2) AS total_cm_inr
            FROM store_night_spine
            GROUP BY store_id, city
            ORDER BY total_cm_inr ASC
            """
        ).df().to_dict(orient="records")

        # 4. Refund driver analysis (on-time vs late, by city & daypart)
        refund_by_sla = con.execute(
            """
            SELECT
                CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
                is_on_time,
                COUNT(*) AS orders,
                SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
                ROUND(100.0 * SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) / COUNT(*), 2) AS order_refund_rate_pct,
                ROUND(100.0 * SUM(refund_amount_inr) / SUM(gmv), 2) AS gmv_refund_rate_pct
            FROM fact_delivered_orders
            WHERE is_post_launch = TRUE
            GROUP BY is_night, is_on_time
            ORDER BY daypart DESC, is_on_time DESC
            """
        ).df().to_dict(orient="records")

        refund_by_city = con.execute(
            """
            SELECT
                city_clean AS city,
                CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
                COUNT(*) AS orders,
                ROUND(100.0 * SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) / COUNT(*), 2) AS order_refund_rate_pct,
                ROUND(100.0 * SUM(refund_amount_inr) / SUM(gmv), 2) AS gmv_refund_rate_pct
            FROM fact_delivered_orders
            WHERE is_post_launch = TRUE
            GROUP BY city_clean, is_night
            ORDER BY city_clean, daypart DESC
            """
        ).df().to_dict(orient="records")

        # 5. Experiment rigor: SRM, A/A, post-launch night, post-launch day, variable CM/user
        grp_counts = con.execute(
            "SELECT experiment_group, COUNT(*) AS n FROM dim_experiment GROUP BY experiment_group"
        ).df().set_index("experiment_group")["n"].to_dict()
        n_fd, n_ct = int(grp_counts["free_delivery"]), int(grp_counts["control"])
        chi2_stat, srm_p = stats.chisquare([n_fd, n_ct])

        user_df = con.execute(
            """
            SELECT
                e.customer_id,
                e.experiment_group,
                c.city,
                COALESCE(SUM(CASE WHEN o.is_post_launch = TRUE AND o.is_night = TRUE THEN 1 ELSE 0 END), 0) AS night_post_orders,
                COALESCE(SUM(CASE WHEN o.is_post_launch = TRUE AND o.is_night = FALSE THEN 1 ELSE 0 END), 0) AS day_post_orders,
                COALESCE(SUM(CASE WHEN o.is_post_launch = FALSE THEN 1 ELSE 0 END), 0) AS day_pre_orders,
                COALESCE(SUM(CASE WHEN o.is_post_launch = TRUE AND o.is_night = TRUE THEN o.variable_cm_inr ELSE 0 END), 0.0) AS night_post_var_cm,
                COALESCE(SUM(CASE WHEN o.is_post_launch = TRUE AND o.is_night = TRUE THEN o.gmv ELSE 0 END), 0.0) AS night_post_gmv
            FROM dim_experiment e
            JOIN dim_customers c ON e.customer_id = c.customer_id
            LEFT JOIN fact_delivered_orders o ON e.customer_id = o.customer_id
            GROUP BY e.customer_id, e.experiment_group, c.city
            """
        ).df()

        fd_mask = user_df["experiment_group"] == "free_delivery"
        ct_mask = user_df["experiment_group"] == "control"

        exp_summary = {
            "srm": {
                "free_delivery_users": n_fd,
                "control_users": n_ct,
                "chi2": round(float(chi2_stat), 4),
                "p_value": round(float(srm_p), 4),
                "passed": bool(srm_p >= 0.01),
            },
            "post_launch_night_orders_per_user": _welch_summary(
                user_df.loc[fd_mask, "night_post_orders"].to_numpy(),
                user_df.loc[ct_mask, "night_post_orders"].to_numpy(),
            ),
            "post_launch_day_orders_per_user": _welch_summary(
                user_df.loc[fd_mask, "day_post_orders"].to_numpy(),
                user_df.loc[ct_mask, "day_post_orders"].to_numpy(),
            ),
            "pre_launch_aa_day_orders_per_user": _welch_summary(
                user_df.loc[fd_mask, "day_pre_orders"].to_numpy(),
                user_df.loc[ct_mask, "day_pre_orders"].to_numpy(),
            ),
            "post_launch_night_var_cm_per_user": _welch_summary(
                user_df.loc[fd_mask, "night_post_var_cm"].to_numpy(),
                user_df.loc[ct_mask, "night_post_var_cm"].to_numpy(),
            ),
        }

        # Repeat vs Activation decomposition
        exp_decomp = con.execute(
            """
            WITH u AS (
                SELECT
                    e.experiment_group,
                    e.customer_id,
                    COUNT(o.order_id) AS n_ord,
                    COALESCE(SUM(o.variable_cm_inr), 0.0) AS var_cm,
                    COALESCE(SUM(o.gmv), 0.0) AS gmv,
                    COALESCE(SUM(o.discount), 0.0) AS disc,
                    COALESCE(SUM(o.delivery_fee), 0.0) AS fee
                FROM dim_experiment e
                LEFT JOIN fact_delivered_orders o
                  ON e.customer_id = o.customer_id
                 AND o.is_post_launch = TRUE
                 AND o.is_night = TRUE
                GROUP BY e.experiment_group, e.customer_id
            )
            SELECT
                experiment_group,
                COUNT(*) AS assigned_users,
                SUM(CASE WHEN n_ord > 0 THEN 1 ELSE 0 END) AS active_night_users,
                ROUND(100.0 * SUM(CASE WHEN n_ord > 0 THEN 1 ELSE 0 END) / COUNT(*), 2) AS activation_pct,
                SUM(CASE WHEN n_ord >= 2 THEN 1 ELSE 0 END) AS repeat_night_users,
                ROUND(100.0 * SUM(CASE WHEN n_ord >= 2 THEN 1 ELSE 0 END) / SUM(CASE WHEN n_ord > 0 THEN 1 ELSE 0 END), 2) AS repeat_rate_pct,
                SUM(n_ord) AS night_orders,
                ROUND(SUM(n_ord)::DOUBLE / SUM(CASE WHEN n_ord > 0 THEN 1 ELSE 0 END), 3) AS orders_per_active_user,
                ROUND(SUM(gmv) / SUM(n_ord), 2) AS aov_inr,
                ROUND(SUM(disc) / SUM(n_ord), 2) AS avg_discount_inr,
                ROUND(SUM(fee) / SUM(n_ord), 2) AS avg_delivery_fee_inr,
                ROUND(SUM(var_cm) / SUM(n_ord), 2) AS var_cm_per_order_inr,
                ROUND(SUM(var_cm), 2) AS total_var_cm_inr,
                ROUND(SUM(var_cm) / COUNT(*), 2) AS var_cm_per_assigned_user_inr
            FROM u
            GROUP BY experiment_group
            ORDER BY experiment_group DESC
            """
        ).df().to_dict(orient="records")
        exp_summary["decomposition"] = exp_decomp

        # City-level experiment lift & CM/user impact
        exp_by_city = []
        for city in sorted(user_df["city"].unique()):
            cdf = user_df[user_df["city"] == city]
            cfd = cdf["experiment_group"] == "free_delivery"
            cct = cdf["experiment_group"] == "control"
            o_res = _welch_summary(
                cdf.loc[cfd, "night_post_orders"].to_numpy(),
                cdf.loc[cct, "night_post_orders"].to_numpy(),
            )
            cm_res = _welch_summary(
                cdf.loc[cfd, "night_post_var_cm"].to_numpy(),
                cdf.loc[cct, "night_post_var_cm"].to_numpy(),
            )
            exp_by_city.append(
                {
                    "city": city,
                    "lift_pct": o_res["lift_pct"],
                    "p_value": o_res["p_value"],
                    "fd_orders_per_user": o_res["free_delivery_mean"],
                    "ct_orders_per_user": o_res["control_mean"],
                    "fd_var_cm_per_user": cm_res["free_delivery_mean"],
                    "ct_var_cm_per_user": cm_res["control_mean"],
                    "var_cm_per_user_change_pct": cm_res["lift_pct"],
                }
            )
        exp_summary["by_city"] = exp_by_city

        # 6. Counterfactual: What if ALL night orders had paid ₹25 delivery fee (no free delivery)?
        # Note: strictly labeled as an illustrative scenario using observed control rates!
        ct_row = next(r for r in exp_decomp if r["experiment_group"] == "control")
        fd_row = next(r for r in exp_decomp if r["experiment_group"] == "free_delivery")
        hyp_all_control_var_cm = float(ct_row["var_cm_per_assigned_user_inr"]) * (n_fd + n_ct)
        actual_total_var_cm = float(night_pnl["variable_cm_inr"])
        exp_summary["counterfactual_all_control"] = {
            "actual_total_var_cm_inr": round(actual_total_var_cm, 2),
            "actual_total_cm_after_store_cost_inr": round(float(night_pnl["total_cm_56n_inr"]), 2),
            "estimated_all_control_var_cm_inr": round(hyp_all_control_var_cm, 2),
            "estimated_all_control_total_cm_inr": round(hyp_all_control_var_cm - float(night_pnl["fixed_store_cost_56n_inr"]), 2),
            "estimated_var_cm_lost_to_free_delivery_inr": round(hyp_all_control_var_cm - actual_total_var_cm, 2),
        }

        # 7. Promo performance (night vs day post-launch)
        promos = con.execute(
            """
            SELECT
                CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
                COALESCE(promo_code, 'NONE') AS promo_code,
                COUNT(*) AS orders,
                ROUND(AVG(gmv), 2) AS avg_gmv,
                ROUND(AVG(discount), 2) AS avg_discount,
                ROUND(AVG(variable_cm_inr), 2) AS avg_var_cm
            FROM fact_delivered_orders
            WHERE is_post_launch = TRUE
            GROUP BY is_night, COALESCE(promo_code, 'NONE')
            ORDER BY daypart DESC, orders DESC
            """
        ).df().to_dict(orient="records")

    finally:
        con.close()

    summary = {
        "cleaning": cleaning,
        "utc_misclassification_impact": utc_impact,
        "night_pnl": night_pnl,
        "city_night_economics": city_night,
        "store_night_economics": store_night,
        "refund_by_sla": refund_by_sla,
        "refund_by_city": refund_by_city,
        "experiment": exp_summary,
        "promos_post_launch": promos,
    }
    (OUTPUT_DIR / "analysis_summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8"
    )
    return summary


def main() -> None:
    s = generate_analysis_summary()
    print("Generated output/analysis_summary.json")
    print("Night P&L (56n):", s["night_pnl"])
    print("Experiment lift:", s["experiment"]["post_launch_night_orders_per_user"])
    print("Counterfactual all-control:", s["experiment"]["counterfactual_all_control"])


if __name__ == "__main__":
    main()
