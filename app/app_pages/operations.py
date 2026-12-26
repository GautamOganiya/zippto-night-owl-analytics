"""Operations, Hourly Curves, On-Time SLA & Refund Drivers page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from data import load_summary, query_df, sql_where_cities
import json
from pathlib import Path

cities: list[str] = st.session_state.get("active_cities", [])
city_sql = sql_where_cities(cities, "city_clean")

st.title("Operations, SLA & refund drivers", icon=":material/schedule:", anchor=False)
st.caption("Post-launch IST hourly demand, on-time SLA performance, promo mix, and the night refund paradox.")

# Hourly curve (0..23 IST, pre vs post launch)
hourly_df = query_df(
    f"""
    WITH hrs AS (SELECT UNNEST(range(0, 24)) AS hour_ist),
    agg AS (
        SELECT
            order_hour_ist AS hour_ist,
            SUM(CASE WHEN NOT is_post_launch THEN 1 ELSE 0 END) AS pre_launch,
            SUM(CASE WHEN is_post_launch THEN 1 ELSE 0 END) AS post_launch,
            AVG(CASE WHEN is_post_launch THEN CASE WHEN is_on_time THEN 100.0 ELSE 0.0 END END) AS post_ontime_pct
        FROM fact_delivered_orders
        WHERE {city_sql}
        GROUP BY order_hour_ist
    )
    SELECT
        LPAD(CAST(h.hour_ist AS VARCHAR), 2, '0') || ':00' AS hour_label,
        COALESCE(a.pre_launch, 0) AS pre_launch,
        COALESCE(a.post_launch, 0) AS post_launch,
        ROUND(a.post_ontime_pct, 1) AS post_ontime_pct
    FROM hrs h
    LEFT JOIN agg a ON h.hour_ist = a.hour_ist
    ORDER BY h.hour_ist
    """
)

with st.container(border=True):
    st.markdown("**Hourly delivered orders in IST (pre-launch W1–W8 vs post-launch W9–W16)**")
    st.caption("00:00–03:59 IST is the Night Owl window (0 orders pre-launch). Hours 04:00–05:59 IST are closed in both periods.")
    st.echarts_chart(
        {
            "tooltip": {"trigger": "axis"},
            "legend": {"bottom": 0},
            "grid": {"left": 56, "right": 20, "top": 20, "bottom": 48},
            "dataset": {"source": hourly_df[["hour_label", "pre_launch", "post_launch"]]},
            "xAxis": {"type": "category"},
            "yAxis": {"type": "value"},
            "series": [
                {"name": "Pre-launch (W1–W8)", "type": "line", "smooth": True, "encode": {"x": "hour_label", "y": "pre_launch"}},
                {
                    "name": "Post-launch (W9–W16)",
                    "type": "line",
                    "smooth": True,
                    "encode": {"x": "hour_label", "y": "post_launch"},
                    "markArea": {
                        "itemStyle": {"opacity": 0.12},
                        "data": [[{"name": "Night window", "xAxis": "00:00"}, {"xAxis": "03:00"}]],
                    },
                },
            ],
        },
        height=320,
        alt="Hourly delivered orders in IST comparing pre-launch and post-launch, peaking at 19:00-20:00 with Night Owl active 00:00-03:59 and gap at 04:00-05:59",
    )

col_l, col_r = st.columns(2)

with col_l:
    with st.container(border=True):
        st.markdown("**The night refund paradox: refunds are NOT driven by late delivery**")
        st.caption("On-time orders have nearly identical (slightly higher) refund rates than late orders.")
        sla_ref = query_df(
            f"""
            SELECT
                CASE WHEN is_night THEN 'Night' ELSE 'Day' END || ' · ' ||
                    CASE WHEN is_on_time THEN 'On-time' ELSE 'Late' END AS segment,
                COUNT(*) AS orders,
                ROUND(100.0 * SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) / COUNT(*), 2) AS order_refund_pct,
                ROUND(100.0 * SUM(refund_amount_inr) / SUM(gmv), 2) AS gmv_refund_pct
            FROM fact_delivered_orders
            WHERE is_post_launch = TRUE AND {city_sql}
            GROUP BY is_night, is_on_time
            ORDER BY is_night DESC, is_on_time DESC
            """
        )
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                "legend": {"bottom": 0},
                "grid": {"left": 56, "right": 20, "top": 20, "bottom": 48},
                "dataset": {"source": sla_ref[["segment", "order_refund_pct", "gmv_refund_pct"]]},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "axisLabel": {"formatter": "{value}%"}},
                "series": [
                    {"name": "Order refund %", "type": "bar", "encode": {"x": "segment", "y": "order_refund_pct"}},
                    {"name": "GMV refund %", "type": "bar", "encode": {"x": "segment", "y": "gmv_refund_pct"}},
                ],
            },
            height=300,
            alt="Refund rates by daypart and SLA status showing night refunds are ~50% higher than day regardless of whether delivery was on-time or late",
        )
        st.caption(
            "**Hypothesis (unverified in data):** Dataset has no `refund_reason` column. Elevated night refund rate "
            "likely reflects night-shift picking errors, stockouts, or quality/fraud risk — recommend instrumenting reason codes."
        )

with col_r:
    with st.container(border=True):
        st.markdown("**Promo code impact (post-launch delivered orders)**")
        promo_df = query_df(
            f"""
            SELECT
                CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
                COALESCE(promo_code, 'NONE') AS promo_code,
                COUNT(*) AS orders,
                ROUND(AVG(gmv), 2) AS avg_gmv,
                ROUND(AVG(discount), 2) AS avg_discount,
                ROUND(AVG(variable_cm_inr), 2) AS avg_var_cm
            FROM fact_delivered_orders
            WHERE is_post_launch = TRUE AND {city_sql}
            GROUP BY is_night, COALESCE(promo_code, 'NONE')
            ORDER BY is_night DESC, orders DESC
            """
        )
        n_none = promo_df[(promo_df["daypart"] == "Night") & (promo_df["promo_code"] == "NONE")]["avg_var_cm"].iloc[0]
        n_p = promo_df[(promo_df["daypart"] == "Night") & (promo_df["promo_code"] == "NIGHT15")]["avg_var_cm"].iloc[0]
        d_none = promo_df[(promo_df["daypart"] == "Day") & (promo_df["promo_code"] == "NONE")]["avg_var_cm"].iloc[0]
        d_p = promo_df[(promo_df["daypart"] == "Day") & (promo_df["promo_code"] == "SAVE15")]["avg_var_cm"].iloc[0]
        st.caption(
            f"SAVE15 lowers day var CM by **₹{d_none - d_p:.2f}/order**; "
            f"NIGHT15 lowers night var CM by **₹{n_none - n_p:.2f}/order** (`min(15% GMV, ₹75)`)."
        )
        st.dataframe(
            promo_df,
            hide_index=True,
            width="stretch",
            alt="Post-launch order count, average GMV, discount, and variable contribution margin by promo code",
            column_config={
                "daypart": "Daypart",
                "promo_code": "Promo",
                "orders": st.column_config.NumberColumn("Orders", format="%,d"),
                "avg_gmv": st.column_config.NumberColumn("Avg GMV", format="₹%.2f"),
                "avg_discount": st.column_config.NumberColumn("Avg discount", format="₹%.2f"),
                "avg_var_cm": st.column_config.NumberColumn("Var CM / order", format="₹%.2f"),
            },
        )
        st.caption("No minimum order value gap: SAVE15 min GMV ₹92.96, NIGHT15 min GMV ₹72.99. Discount cap ₹75.")

with st.container(border=True):
    st.markdown("**On-time SLA % by city and daypart (inclusive `delivered_minutes <= promised_minutes`)**")
    sla_city = query_df(
        f"""
        SELECT
            city_clean AS city,
            CASE WHEN is_night THEN 'Night (15m SLA)' ELSE 'Day (10m SLA)' END AS daypart,
            COUNT(*) AS orders,
            ROUND(AVG(delivered_minutes), 2) AS avg_deliv_min,
            ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS ontime_lte_pct,
            ROUND(100.0 * AVG(CASE WHEN delivered_minutes < promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS ontime_lt_pct,
            ROUND(100.0 * SUM(refund_amount_inr) / SUM(gmv), 2) AS gmv_refund_pct
        FROM fact_delivered_orders
        WHERE is_post_launch = TRUE AND {city_sql}
        GROUP BY city_clean, is_night
        ORDER BY city_clean, is_night DESC
        """
    )
    st.dataframe(
        sla_city,
        hide_index=True,
        width="stretch",
        alt="City and daypart table showing average delivery time, inclusive and strict on-time SLA percentages, and GMV refund rate",
        column_config={
            "city": "City",
            "daypart": "Daypart",
            "orders": st.column_config.NumberColumn("Orders", format="%,d"),
            "avg_deliv_min": st.column_config.NumberColumn("Avg delivery (min)", format="%.2f"),
            "ontime_lte_pct": st.column_config.NumberColumn("On-time (<=)", format="%.2f%%"),
            "ontime_lt_pct": st.column_config.NumberColumn("On-time (<)", format="%.2f%%"),
            "gmv_refund_pct": st.column_config.NumberColumn("Refund % GMV", format="%.2f%%"),
        },
    )

# Bonus: 4-week statistical night demand forecast (all 4 cities)
fc_path = Path(__file__).resolve().parent.parent.parent / "output" / "night_demand_forecast.json"
if fc_path.exists():
    fc_data = json.loads(fc_path.read_text(encoding="utf-8"))
    st.divider()
    st.subheader("4-week night demand forecast (Bonus — all 4 cities)", anchor=False)
    bt = fc_data["backtest_14d_holdout"]
    tr = fc_data["trend"]
    st.caption(
        f"**Model:** {fc_data['model']} · **14-day holdout MAPE:** **{bt['mape_pct']:.2f}%** "
        f"(MAE {bt['mae_orders_per_day']:.1f} orders/day) · **Trend:** {tr['daily_slope_orders_per_day']:.2f} orders/day "
        f"({tr['weekly_total_slope_orders']:.1f} total weekly orders/week, p={tr['p_value']:.5f}). "
        f"{fc_data['assumption_note']}"
    )
    hist_df = pd.DataFrame(fc_data["daily_history"])[["date", "actual_orders"]].rename(columns={"actual_orders": "Actual"})
    fut_df = pd.DataFrame(fc_data["daily_forecast"])[["date", "forecast_orders", "p10", "p90"]].rename(
        columns={"forecast_orders": "Forecast", "p10": "P10", "p90": "P90"}
    )
    fut_df["Width"] = (fut_df["P90"] - fut_df["P10"]).round(1)
    plot_fc = pd.concat([hist_df, fut_df], ignore_index=True)
    with st.container(border=True):
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis"},
                "legend": {"bottom": 0},
                "grid": {"left": 56, "right": 20, "top": 20, "bottom": 48},
                "dataset": {"source": plot_fc},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value"},
                "series": [
                    {"name": "Actual", "type": "line", "showSymbol": False, "encode": {"x": "date", "y": "Actual"}},
                    {"name": "Forecast", "type": "line", "showSymbol": False, "lineStyle": {"type": "dashed"}, "encode": {"x": "date", "y": "Forecast"}},
                    {"name": "80% band", "type": "line", "stack": "band", "stackStrategy": "all", "showSymbol": False, "tooltip": {"show": False}, "lineStyle": {"width": 0}, "encode": {"x": "date", "y": "P10"}},
                    {"name": "80% band", "type": "line", "stack": "band", "stackStrategy": "all", "showSymbol": False, "tooltip": {"show": False}, "lineStyle": {"width": 0}, "areaStyle": {"opacity": 0.18}, "encode": {"x": "date", "y": "Width"}},
                ],
            },
            height=300,
            alt="Daily night delivered orders history from W9 to W16 followed by a 4-week OLS trend and day-of-week forecast with 80 percent prediction band",
        )
    wk_fc_df = pd.DataFrame(fc_data["weekly_forecast"])
    st.dataframe(
        wk_fc_df,
        hide_index=True,
        width="stretch",
        alt="Weekly 4-week night demand forecast summary table with conservative P10 to P90 bounds",
        column_config={
            "week_num": "Week #",
            "start_date": "Start date",
            "end_date": "End date",
            "forecast_orders": st.column_config.NumberColumn("Forecast orders", format="%,d"),
            "p10": st.column_config.NumberColumn("P10 (low)", format="%,d"),
            "p90": st.column_config.NumberColumn("P90 (high)", format="%,d"),
        },
    )
