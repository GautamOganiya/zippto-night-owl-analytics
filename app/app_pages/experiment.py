"""Free-Delivery Experiment Lab."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from data import inr, inr_compact, load_summary

summary = load_summary()
exp = summary["experiment"]
srm = exp["srm"]
lift = exp["post_launch_night_orders_per_user"]
aa = exp["pre_launch_aa_day_orders_per_user"]
cannib = exp["post_launch_day_orders_per_user"]
cm_u = exp["post_launch_night_var_cm_per_user"]
cf = exp["counterfactual_all_control"]

st.title("Free-delivery experiment lab", icon=":material/science:", anchor=False)
st.caption(
    "Randomized controlled test across all **42,000** customers assigned on **28 Sep 2026** "
    "(`free_delivery` pays **₹0** night delivery fee vs **₹25** in `control`; day fee ₹15 for both)."
)
if st.session_state.get("is_city_filtered", False):
    st.info(
        "Top-line RCT metrics below reflect **all 42,000 assigned users (all 4 cities)** to preserve valid randomization balance; "
        "see the **City-level heterogeneity** chart below for city-specific effects.",
        icon=":material/info:",
    )

# Experiment KPIs
with st.container(horizontal=True):
    st.metric(
        "Order lift (night / user)",
        f"+{lift['lift_pct']:.2f}%",
        f"95% CI [{lift['lift_ci95_pct'][0]:.1f}%, {lift['lift_ci95_pct'][1]:.1f}%]",
        delta_color="normal",
        border=True,
    )
    st.metric(
        "p-value (Welch t-test)",
        f"{lift['p_value']:.2e}",
        f"t = +{lift['t_stat']:.2f}",
        delta_color="off",
        border=True,
    )
    st.metric(
        "Variable CM / assigned user",
        f"{cm_u['lift_pct']:.2f}%",
        f"{inr(cm_u['free_delivery_mean'])} vs {inr(cm_u['control_mean'])}",
        delta_color="inverse",
        border=True,
    )
    st.metric(
        "SRM check (χ²)",
        "PASSED" if srm["passed"] else "FAILED",
        f"p = {srm['p_value']:.4f}",
        delta_color="normal" if srm["passed"] else "inverse",
        border=True,
    )
    st.metric(
        "Pre-launch A/A check",
        f"{aa['lift_pct']:+.2f}%",
        f"p = {aa['p_value']:.4f}",
        delta_color="off",
        border=True,
    )

st.warning(
    "**Strategic verdict:** Free delivery **works for volume** (`+14.85%`, `p = 1.66e-10`, no day cannibalization `p = 0.28`), "
    "but **destroys unit economics** (`−30.96%` variable CM/assigned user, `₹40.30 → ₹27.82`). "
    f"Estimated variable CM lost to the fee waiver is **{inr_compact(cf['estimated_var_cm_lost_to_free_delivery_inr'])}** "
    f"(**41.7%** of Night Owl's total `₹6.32 L` 56-night loss).",
    icon=":material/warning:",
)

col1, col2 = st.columns(2)

with col1:
    with st.container(border=True):
        st.markdown("**City-level heterogeneity: volume lift vs CM/user change**")
        st.caption("Every single city loses ~27–35% of variable CM/user. Hyderabad lift (+10.47%) is not significant at α=0.05 (p=0.056).")
        city_exp_df = pd.DataFrame(exp["by_city"])
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                "legend": {"bottom": 0},
                "grid": {"left": 56, "right": 20, "top": 20, "bottom": 48},
                "dataset": {"source": city_exp_df[["city", "lift_pct", "var_cm_per_user_change_pct"]]},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "axisLabel": {"formatter": "{value}%"}},
                "series": [
                    {"name": "Night order lift %", "type": "bar", "encode": {"x": "city", "y": "lift_pct"}},
                    {"name": "Var CM/user change %", "type": "bar", "encode": {"x": "city", "y": "var_cm_per_user_change_pct"}},
                ],
            },
            height=330,
            alt="Grouped bar chart comparing night order lift and variable contribution margin per user change by city; all cities gain orders but lose 27 to 35 percent CM per user",
        )

with col2:
    with st.container(border=True):
        st.markdown("**Repeat vs activation decomposition**")
        st.caption("Free delivery lifted **order frequency** (+13.0% orders/active user) far more than **new-user activation** (+0.35 pp).")
        decomp_df = pd.DataFrame(exp["decomposition"])
        st.dataframe(
            decomp_df[
                [
                    "experiment_group",
                    "assigned_users",
                    "active_night_users",
                    "activation_pct",
                    "repeat_rate_pct",
                    "orders_per_active_user",
                    "aov_inr",
                    "avg_delivery_fee_inr",
                    "var_cm_per_order_inr",
                    "var_cm_per_assigned_user_inr",
                ]
            ],
            hide_index=True,
            width="stretch",
            alt="Experiment group decomposition comparing activation, repeat rate, orders per active user, AOV, delivery fee, and variable CM",
            column_config={
                "experiment_group": "Group",
                "assigned_users": st.column_config.NumberColumn("Assigned", format="%,d"),
                "active_night_users": st.column_config.NumberColumn("Active night", format="%,d"),
                "activation_pct": st.column_config.NumberColumn("Activation", format="%.2f%%"),
                "repeat_rate_pct": st.column_config.NumberColumn("Repeat ≥2", format="%.2f%%"),
                "orders_per_active_user": st.column_config.NumberColumn("Ord / active", format="%.3f"),
                "aov_inr": st.column_config.NumberColumn("AOV", format="₹%.2f"),
                "avg_delivery_fee_inr": st.column_config.NumberColumn("Avg fee", format="₹%.2f"),
                "var_cm_per_order_inr": st.column_config.NumberColumn("Var CM / ord", format="₹%.2f"),
                "var_cm_per_assigned_user_inr": st.column_config.NumberColumn("Var CM / user", format="₹%.2f"),
            },
        )

with st.container(border=True):
    st.markdown("**Validation checks summary**")
    checks_df = pd.DataFrame(
        [
            {"Check": "Sample Ratio Mismatch (SRM χ²)", "Free delivery": f"{srm['free_delivery_users']:,}", "Control": f"{srm['control_users']:,}", "Diff / Lift": f"χ²={srm['chi2']}", "p-value": f"{srm['p_value']:.4f}", "Verdict": "PASS — Balanced"},
            {"Check": "Pre-launch A/A (day ord/user)", "Free delivery": f"{aa['free_delivery_mean']:.4f}", "Control": f"{aa['control_mean']:.4f}", "Diff / Lift": f"{aa['lift_pct']:+.2f}%", "p-value": f"{aa['p_value']:.4f}", "Verdict": "PASS — No pre-bias"},
            {"Check": "Post-launch day (cannibalization)", "Free delivery": f"{cannib['free_delivery_mean']:.4f}", "Control": f"{cannib['control_mean']:.4f}", "Diff / Lift": f"{cannib['lift_pct']:+.2f}%", "p-value": f"{cannib['p_value']:.4f}", "Verdict": "No significant effect"},
            {"Check": "Post-launch night (primary)", "Free delivery": f"{lift['free_delivery_mean']:.5f}", "Control": f"{lift['control_mean']:.5f}", "Diff / Lift": f"+{lift['lift_pct']:.2f}%", "p-value": f"{lift['p_value']:.2e}", "Verdict": "Significant (+)"},
            {"Check": "Night var CM / assigned user", "Free delivery": inr(cm_u["free_delivery_mean"]), "Control": inr(cm_u["control_mean"]), "Diff / Lift": f"{cm_u['lift_pct']:.2f}%", "p-value": f"{cm_u['p_value']:.2e}", "Verdict": "Significant (−)"},
        ]
    )
    st.dataframe(
        checks_df,
        hide_index=True,
        width="stretch",
        alt="Statistical validity checks for the free-delivery experiment including SRM, A/A test, cannibalization, primary lift, and CM per user",
    )
