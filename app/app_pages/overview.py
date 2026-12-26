"""Executive Overview page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from data import inr, inr_compact, query_df, sql_where_cities

cities: list[str] = st.session_state.get("active_cities", [])
use_refund_adj: bool = st.session_state.get("use_refund_adj", False)
city_sql = sql_where_cities(cities, "city_clean")
sn_city_sql = sql_where_cities(cities, "city")

st.title("Zippto Night Owl executive overview", icon=":material/dashboard:", anchor=False)
is_city_filtered: bool = st.session_state.get("is_city_filtered", False)
city_label = ", ".join(cities) if is_city_filtered else "All 4 cities"
cm_note = "22% refund margin deducted" if use_refund_adj else "Exact cost_sheet.json formula"
st.caption(f"Scope: **{city_label}** · Post-launch: **28 Sep – 22 Nov 2026 IST (56 nights)** · CM rule: **{cm_note}**")
if is_city_filtered:
    st.warning(
        f"City filter active: **{city_label}**. Official whole-dataset Q06 Night CM/order is **−₹21.52** across all 4 cities. "
        "Click **Reset filters** in the sidebar to view all cities.",
        icon=":material/filter_alt:",
    )

# Core KPIs
kpi_df = query_df(
    f"""
    SELECT
        COUNT(*) AS delivered_16w,
        SUM(CASE WHEN is_post_launch THEN 1 ELSE 0 END) AS post_orders,
        SUM(CASE WHEN is_post_launch AND is_night THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN is_post_launch THEN gmv - refund_amount_inr ELSE 0 END) AS post_net_gmv,
        SUM(CASE WHEN is_post_launch AND is_night THEN gmv - refund_amount_inr ELSE 0 END) AS night_net_gmv,
        AVG(CASE WHEN is_post_launch AND is_night THEN CASE WHEN is_on_time THEN 100.0 ELSE 0.0 END END) AS night_ontime,
        AVG(CASE WHEN is_post_launch AND NOT is_night THEN CASE WHEN is_on_time THEN 100.0 ELSE 0.0 END END) AS day_ontime,
        SUM(CASE WHEN is_post_launch AND is_night THEN refund_amount_inr ELSE 0 END)
            / NULLIF(SUM(CASE WHEN is_post_launch AND is_night THEN gmv ELSE 0 END), 0) * 100.0 AS night_refund_pct
    FROM fact_delivered_orders
    WHERE {city_sql}
    """
).iloc[0]

sn_kpi = query_df(
    f"""
    SELECT
        COUNT(*) AS store_nights,
        SUM(night_orders) AS night_orders,
        SUM(total_cm_inr) AS total_cm,
        SUM(refund_inr) AS refund_inr,
        SUM(variable_cm_inr) AS var_cm,
        AVG(night_orders) AS avg_orders_sn
    FROM store_night_spine
    WHERE {sn_city_sql}
    """
).iloc[0]

night_total_cm = float(sn_kpi["total_cm"]) - (0.22 * float(sn_kpi["refund_inr"]) if use_refund_adj else 0.0)
night_cm_per_order = night_total_cm / float(sn_kpi["night_orders"]) if sn_kpi["night_orders"] else 0.0
night_share = 100.0 * float(kpi_df["night_orders"]) / float(kpi_df["post_orders"]) if kpi_df["post_orders"] else 0.0
var_cm_per_order = float(sn_kpi["var_cm"]) / float(sn_kpi["night_orders"]) if sn_kpi["night_orders"] else 0.0
breakeven_sn = 2300.0 / var_cm_per_order if var_cm_per_order > 0 else 0.0

weekly_df = query_df(
    f"""
    SELECT
        week_num,
        SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
        SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders
    FROM fact_delivered_orders
    WHERE {city_sql}
    GROUP BY week_num
    ORDER BY week_num
    """
)
weekly_df["week"] = "W" + weekly_df["week_num"].astype(str)

with st.container(horizontal=True):
    st.metric(
        "Clean delivered (16w)",
        f"{int(kpi_df['delivered_16w']):,}",
        f"{night_share:.2f}% night post-launch",
        delta_color="off",
        border=True,
        chart_data=(weekly_df["day_orders"] + weekly_df["night_orders"]).tolist(),
        chart_type="area",
    )
    st.metric(
        "Net GMV (since launch)",
        inr_compact(float(kpi_df["post_net_gmv"])),
        f"Night: {inr_compact(float(kpi_df['night_net_gmv']))}",
        delta_color="off",
        border=True,
    )
    st.metric(
        "Night CM / order",
        inr(night_cm_per_order),
        f"Total: {inr_compact(night_total_cm)}",
        delta_color="inverse" if night_cm_per_order < 0 else "normal",
        border=True,
    )
    st.metric(
        "Orders / store-night",
        f"{float(sn_kpi['avg_orders_sn']):.2f}",
        f"Break-even: {breakeven_sn:.1f}",
        delta_color="off",
        border=True,
    )
    st.metric(
        "Night on-time %",
        f"{float(kpi_df['night_ontime']):.2f}%",
        f"vs {float(kpi_df['day_ontime']):.2f}% day",
        delta_color="normal",
        border=True,
    )

if not is_city_filtered and not use_refund_adj:
    st.info(
        "**Key takeaway (all 4 cities):** Night Owl generates **16.89%** of post-launch volume across all cities, but loses "
        "**₹6.32 L** over 56 nights (`−₹21.52/order`). Two levers drive almost the entire gap: "
        "**(1) Low store-night utilization** in Hyderabad (`22.59`/sn) and Gurugram (`23.39`/sn) accounts for **83.8%** of losses, "
        "and **(2) Free delivery** waived `₹25/order`, costing **`₹2.63 L`** in lost variable CM (`41.7%` of total loss) "
        "despite lifting night orders by **`+14.85%`**.",
        icon=":material/lightbulb:",
    )
else:
    st.info(
        f"**Filtered view ({city_label} · {cm_note}):** Night Owl delivers **{night_share:.2f}%** of post-launch orders "
        f"with Night CM/order of **{inr(night_cm_per_order)}** (**{inr_compact(night_total_cm)}** total over 56 nights) at "
        f"**{float(sn_kpi['avg_orders_sn']):.2f}** orders/store-night vs break-even **{breakeven_sn:.1f}**.",
        icon=":material/lightbulb:",
    )

col_left, col_right = st.columns([1.35, 1.0])

with col_left:
    with st.container(border=True):
        st.markdown("**Weekly delivered orders (pre-launch W1–W8 vs post-launch W9–W16)**")
        st.caption("Night delivery launched in Week 9 (28 Sep 2026 IST) with zero cannibalization of day volume.")
        plot_wk = weekly_df[["week", "day_orders", "night_orders"]].copy()
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                "legend": {"bottom": 0},
                "grid": {"left": 56, "right": 20, "top": 24, "bottom": 48},
                "dataset": {"source": plot_wk},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value"},
                "series": [
                    {
                        "name": "Day orders",
                        "type": "bar",
                        "stack": "total",
                        "encode": {"x": "week", "y": "day_orders"},
                    },
                    {
                        "name": "Night orders",
                        "type": "bar",
                        "stack": "total",
                        "encode": {"x": "week", "y": "night_orders"},
                        "markLine": {
                            "symbol": "none",
                            "label": {"formatter": "Launch (W9)"},
                            "data": [{"xAxis": "W9"}],
                        },
                    },
                ],
            },
            height=340,
            alt="Weekly delivered orders stacked by day and night from W1 to W16, showing Night Owl launch at Week 9",
        )

with col_right:
    with st.container(border=True):
        st.markdown("**City night contribution margin per order**")
        st.caption("Fixed night store cost (₹2,300/store-night) dominates Hyderabad and Gurugram.")
        city_df = query_df(
            f"""
            SELECT
                city,
                ROUND(SUM(variable_cm_inr) / SUM(night_orders), 2) AS var_cm_per_order,
                ROUND(SUM(fixed_night_store_cost_inr) / SUM(night_orders), 2) AS fixed_cost_per_order,
                ROUND((SUM(total_cm_inr) - {0.22 if use_refund_adj else 0.0} * SUM(refund_inr)) / SUM(night_orders), 2) AS total_cm_per_order,
                ROUND(AVG(night_orders), 1) AS avg_orders_sn
            FROM store_night_spine
            WHERE {sn_city_sql}
            GROUP BY city
            ORDER BY total_cm_per_order ASC
            """
        )
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                "legend": {"bottom": 0},
                "grid": {"left": 86, "right": 24, "top": 20, "bottom": 48},
                "dataset": {"source": city_df[["city", "total_cm_per_order", "var_cm_per_order"]]},
                "xAxis": {"type": "value", "axisLabel": {"formatter": "₹{value}"}},
                "yAxis": {"type": "category"},
                "series": [
                    {
                        "name": "Total CM/order",
                        "type": "bar",
                        "encode": {"x": "total_cm_per_order", "y": "city"},
                        "label": {"show": True, "position": "inside", "formatter": "₹{@total_cm_per_order}"},
                    },
                    {
                        "name": "Variable CM/order",
                        "type": "bar",
                        "encode": {"x": "var_cm_per_order", "y": "city"},
                        "label": {"show": True, "position": "right", "formatter": "₹{@var_cm_per_order}"},
                    },
                ],
            },
            height=340,
            alt="City comparison of night variable and total contribution margin per order; Hyderabad and Gurugram are most negative",
        )

with st.container(border=True):
    st.markdown("**City scorecard (since launch, 28 Sep – 22 Nov 2026 IST)**")
    score_df = query_df(
        f"""
        WITH city_gmv AS (
            SELECT
                city_clean AS city,
                COUNT(*) AS total_orders,
                SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
                ROUND(SUM(gmv - refund_amount_inr), 2) AS net_gmv_inr,
                ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_share_pct
            FROM fact_delivered_orders
            WHERE is_post_launch = TRUE AND {city_sql}
            GROUP BY city_clean
        ),
        city_sn AS (
            SELECT
                city,
                ROUND(AVG(night_orders), 2) AS avg_orders_sn,
                ROUND(SUM(fixed_night_store_cost_inr) / SUM(night_orders), 2) AS fixed_per_order,
                ROUND((SUM(total_cm_inr) - {0.22 if use_refund_adj else 0.0} * SUM(refund_inr)) / SUM(night_orders), 2) AS night_cm_per_order,
                ROUND(SUM(total_cm_inr) - {0.22 if use_refund_adj else 0.0} * SUM(refund_inr), 2) AS night_total_cm
            FROM store_night_spine
            WHERE {sn_city_sql}
            GROUP BY city
        )
        SELECT
            g.city,
            g.net_gmv_inr,
            g.total_orders,
            g.night_orders,
            g.night_share_pct,
            s.avg_orders_sn,
            s.fixed_per_order,
            s.night_cm_per_order,
            s.night_total_cm
        FROM city_gmv g
        JOIN city_sn s ON g.city = s.city
        ORDER BY g.net_gmv_inr DESC
        """
    )
    st.dataframe(
        score_df,
        hide_index=True,
        width="stretch",
        alt="City scorecard comparing post-launch Net GMV, night share, store-night utilization, and night contribution margin",
        column_config={
            "city": "City",
            "net_gmv_inr": st.column_config.NumberColumn("Net GMV (₹)", format="₹%,.0f"),
            "total_orders": st.column_config.NumberColumn("Total orders", format="%,d"),
            "night_orders": st.column_config.NumberColumn("Night orders", format="%,d"),
            "night_share_pct": st.column_config.NumberColumn("Night share", format="%.2f%%"),
            "avg_orders_sn": st.column_config.NumberColumn("Orders / store-night", format="%.2f"),
            "fixed_per_order": st.column_config.NumberColumn("Store cost / order", format="₹%.2f"),
            "night_cm_per_order": st.column_config.NumberColumn("Night CM / order", format="₹%.2f"),
            "night_total_cm": st.column_config.NumberColumn("Night total CM", format="₹%,.0f"),
        },
    )
