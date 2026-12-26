"""Unit Economics, City/Store Margin Drill-Down & Interactive Break-Even Simulator."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from data import inr, inr_compact, query_df, sql_where_cities

cities: list[str] = st.session_state.get("active_cities", [])
use_refund_adj: bool = st.session_state.get("use_refund_adj", False)
city_sql = sql_where_cities(cities, "city_clean")
sn_city_sql = sql_where_cities(cities, "city")

st.title("Unit economics & break-even simulator", icon=":material/payments:", anchor=False)
st.caption(
    "Per-order P&L bridge, 16-store night profitability drill-down, and interactive what-if simulator "
    "to test delivery fee, night store cost, rider payout, and store consolidation levers."
)

# Night vs Day per-order bridge
bridge_df = query_df(
    f"""
    WITH sn AS (
        SELECT SUM(fixed_night_store_cost_inr) AS fixed_cost
        FROM store_night_spine
        WHERE {sn_city_sql}
    )
    SELECT
        is_night,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS avg_gmv,
        ROUND(AVG(discount), 2) AS avg_disc,
        ROUND(AVG(delivery_fee), 2) AS avg_fee,
        ROUND(AVG(net_revenue_inr), 2) AS avg_net_rev,
        ROUND(AVG(rider_cost_per_order), 2) AS avg_rider,
        ROUND(AVG(packaging_cost_per_order), 2) AS avg_pkg,
        ROUND(AVG(gross_margin_on_goods * refund_amount_inr), 2) AS avg_ref_adj,
        ROUND(AVG(variable_cm_inr), 2) AS avg_var_cm,
        ROUND(CASE WHEN is_night THEN (SELECT fixed_cost FROM sn) / COUNT(*) ELSE 0 END, 2) AS avg_store_cost
    FROM fact_delivered_orders
    WHERE is_post_launch = TRUE AND {city_sql}
    GROUP BY is_night
    ORDER BY is_night DESC
    """
)

night_row = bridge_df[bridge_df["is_night"] == True].iloc[0]  # noqa: E712
day_row = bridge_df[bridge_df["is_night"] == False].iloc[0]  # noqa: E712

ref_ded_n = float(night_row["avg_ref_adj"]) if use_refund_adj else 0.0
ref_ded_d = float(day_row["avg_ref_adj"]) if use_refund_adj else 0.0
night_final_cm = float(night_row["avg_var_cm"]) - float(night_row["avg_store_cost"]) - ref_ded_n
day_final_cm = float(day_row["avg_var_cm"]) - ref_ded_d

with st.container(horizontal=True):
    st.metric("Night variable CM / order", inr(float(night_row["avg_var_cm"])), f"AOV {inr(float(night_row['avg_gmv']))}", delta_color="off", border=True)
    st.metric("Night store cost / order", inr(-float(night_row["avg_store_cost"])), "₹2,300 / store-night", delta_color="off", border=True)
    st.metric("Night total CM / order", inr(night_final_cm), f"vs {inr(day_final_cm)} day", delta_color="inverse" if night_final_cm < 0 else "normal", border=True)
    st.metric("Day total CM / order", inr(day_final_cm), f"Rider ₹{float(day_row['avg_rider']):.2f}/o", delta_color="normal", border=True)

col1, col2 = st.columns([1.15, 1.0])

with col1:
    with st.container(border=True):
        st.markdown("**Per-order unit economics comparison (Night vs Day)**")
        comp_df = pd.DataFrame(
            {
                "Component": ["Net revenue", "Rider cost", "Packaging", "Night store cost", "Total CM/order"],
                "Night": [
                    float(night_row["avg_net_rev"]),
                    -float(night_row["avg_rider"]),
                    -float(night_row["avg_pkg"]),
                    -float(night_row["avg_store_cost"]),
                    round(night_final_cm, 2),
                ],
                "Day": [
                    float(day_row["avg_net_rev"]),
                    -float(day_row["avg_rider"]),
                    -float(day_row["avg_pkg"]),
                    0.0,
                    round(day_final_cm, 2),
                ],
            }
        )
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                "legend": {"bottom": 0},
                "grid": {"left": 56, "right": 20, "top": 20, "bottom": 48},
                "dataset": {"source": comp_df},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "axisLabel": {"formatter": "₹{value}"}},
                "series": [
                    {"name": "Night", "type": "bar", "encode": {"x": "Component", "y": "Night"}},
                    {"name": "Day", "type": "bar", "encode": {"x": "Component", "y": "Day"}},
                ],
            },
            height=330,
            alt="Side-by-side comparison of per-order revenue, costs, and total contribution margin for night vs day",
        )

with col2:
    with st.container(border=True):
        st.markdown("**Store-level night profitability (selected night-enabled stores)**")
        store_df = query_df(
            f"""
            SELECT
                store_id,
                city,
                ROUND(AVG(night_orders), 2) AS avg_orders_sn,
                ROUND(SUM(variable_cm_inr) / SUM(night_orders), 2) AS var_cm_per_order,
                ROUND((SUM(total_cm_inr) - {0.22 if use_refund_adj else 0.0} * SUM(refund_inr)) / SUM(night_orders), 2) AS cm_per_order,
                ROUND(SUM(total_cm_inr) - {0.22 if use_refund_adj else 0.0} * SUM(refund_inr), 0) AS total_cm_inr
            FROM store_night_spine
            WHERE {sn_city_sql}
            GROUP BY store_id, city
            ORDER BY total_cm_inr DESC
            """
        )
        prof_stores = store_df[store_df["total_cm_inr"] >= 0]
        if len(prof_stores) > 0:
            names = ", ".join(f"**{r.store_id}** ({r.city}, {r.avg_orders_sn:.2f}/sn)" for r in prof_stores.itertuples())
            st.caption(f"Profitable in selection ({len(prof_stores)} / {len(store_df)}): {names}.")
        else:
            st.caption(f"0 of {len(store_df)} selected stores are profitable under current blended pricing.")
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                "grid": {"left": 70, "right": 24, "top": 12, "bottom": 28},
                "dataset": {"source": store_df[["store_id", "cm_per_order"]].sort_values("cm_per_order")},
                "xAxis": {"type": "value", "axisLabel": {"formatter": "₹{value}"}},
                "yAxis": {"type": "category"},
                "series": [
                    {
                        "name": "CM / order",
                        "type": "bar",
                        "encode": {"x": "cm_per_order", "y": "store_id"},
                        "markLine": {"symbol": "none", "data": [{"xAxis": 0}]},
                    }
                ],
            },
            height=330,
            alt="Night contribution margin per order across all night-enabled stores showing SBEN01 barely above zero and Hyderabad/Gurugram deepest negative",
        )

st.divider()
st.subheader("Interactive night economics simulator (illustrative what-if)", anchor=False)
st.caption(
    "Adjust operating levers below to test **what it takes** to reach break-even across the selected cities. "
    "Note: default slider uses a **₹25 flat fee** (unlike actual blended **₹11.58/order** across 50/50 free_delivery/control). "
    "Results are illustrative linear scenarios — **not** causal forecasts."
)

sim_cols = st.columns(4)
with sim_cols[0]:
    sim_fee = st.slider("Flat night delivery fee (₹)", min_value=0, max_value=45, value=25, step=5, key="sim_fee")
with sim_cols[1]:
    sim_rider = st.slider("Night rider cost / order (₹)", min_value=38, max_value=68, value=58, step=2, key="sim_rider")
with sim_cols[2]:
    sim_store_cost = st.slider("Night store cost / night (₹)", min_value=1200, max_value=2600, value=2300, step=100, key="sim_sc")
with sim_cols[3]:
    sim_vol_mult = st.slider("Volume multiplier (%)", min_value=70, max_value=140, value=100, step=5, key="sim_vol")

sim_base = query_df(
    f"""
    SELECT
        city,
        COUNT(DISTINCT store_id) AS n_stores,
        SUM(night_orders) AS base_orders,
        SUM(gmv_inr - discount_inr) AS base_net_goods,
        SUM(delivery_fee_inr) AS base_fees,
        SUM(refund_inr) AS base_refunds,
        SUM(total_cm_inr) AS base_total_cm,
        COUNT(*) AS store_nights
    FROM store_night_spine
    WHERE {sn_city_sql}
    GROUP BY city
    ORDER BY city
    """
)
actual_cm_sel = float(sim_base["base_total_cm"].sum()) - (
    0.22 * float(sim_base["base_refunds"].sum()) if use_refund_adj else 0.0
)
actual_fee_sel = float(sim_base["base_fees"].sum()) / float(sim_base["base_orders"].sum())
sim_base["sim_orders"] = sim_base["base_orders"] * (sim_vol_mult / 100.0)
sim_base["avg_net_goods"] = sim_base["base_net_goods"] / sim_base["base_orders"]
sim_base["sim_var_cm_per_order"] = 0.22 * sim_base["avg_net_goods"] + sim_fee - sim_rider - 7.0
if use_refund_adj:
    sim_base["sim_var_cm_per_order"] -= 0.22 * (sim_base["base_refunds"] / sim_base["base_orders"])
sim_base["sim_fixed_total"] = sim_base["store_nights"] * sim_store_cost
sim_base["sim_total_cm"] = sim_base["sim_orders"] * sim_base["sim_var_cm_per_order"] - sim_base["sim_fixed_total"]
sim_base["sim_cm_per_order"] = sim_base["sim_total_cm"] / sim_base["sim_orders"]
sim_base["sim_breakeven_sn"] = sim_base["sim_var_cm_per_order"].apply(
    lambda x: round(sim_store_cost / x, 1) if x > 0 else float("inf")
)
sim_base["sim_orders_sn"] = sim_base["sim_orders"] / sim_base["store_nights"]

total_sim_cm = float(sim_base["sim_total_cm"].sum())
total_sim_orders = float(sim_base["sim_orders"].sum())
with st.container(horizontal=True):
    st.metric(
        "Simulated 56-night CM",
        inr_compact(total_sim_cm),
        f"{inr(total_sim_cm / total_sim_orders)}/order",
        delta_color="normal" if total_sim_cm >= 0 else "inverse",
        border=True,
    )
    st.metric(
        f"Actual 56n CM (₹{actual_fee_sel:.2f} fee)",
        inr_compact(actual_cm_sel),
        f"Δ vs sim: {inr_compact(total_sim_cm - actual_cm_sel)}",
        delta_color="off",
        border=True,
    )
    st.metric("Simulated variable CM/o", inr(float((sim_base["sim_orders"] * sim_base["sim_var_cm_per_order"]).sum() / total_sim_orders)), delta_color="off", border=True)
    st.metric("Profitable cities", f"{int((sim_base['sim_total_cm'] >= 0).sum())} / {len(sim_base)}", delta_color="off", border=True)

st.dataframe(
    sim_base[["city", "n_stores", "sim_orders_sn", "sim_breakeven_sn", "sim_var_cm_per_order", "sim_cm_per_order", "sim_total_cm"]],
    hide_index=True,
    width="stretch",
    alt="Simulated city-level night P&L and break-even orders per store-night under chosen slider settings",
    column_config={
        "city": "City",
        "n_stores": st.column_config.NumberColumn("Night stores", format="%d"),
        "sim_orders_sn": st.column_config.NumberColumn("Orders / store-night", format="%.1f"),
        "sim_breakeven_sn": st.column_config.NumberColumn("Break-even / store-night", format="%.1f"),
        "sim_var_cm_per_order": st.column_config.NumberColumn("Var CM / order", format="₹%.2f"),
        "sim_cm_per_order": st.column_config.NumberColumn("Total CM / order", format="₹%.2f"),
        "sim_total_cm": st.column_config.NumberColumn("Simulated 56n CM", format="₹%,.0f"),
    },
)
