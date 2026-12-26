"""Data Quality, Pipeline Audit Trail, CFO Memo, Final Report & AI Judgment page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from data import load_markdown, load_summary, query_df

summary = load_summary()
cl = summary["cleaning"]
utc_imp = summary["utc_misclassification_impact"]

st.title("Data quality, CFO memo & reports", icon=":material/verified:", anchor=False)
st.caption("Full raw-to-clean reconciliation, UTC vs IST proof, CFO memo, final report, and AI verification log.")

view = st.segmented_control(
    "Select section",
    ["Data quality audit", "CFO memo", "Final report", "AI judgment log"],
    default="Data quality audit",
    required=True,
    key="dq_section_view",
)

if view == "Data quality audit":
    with st.container(horizontal=True):
        st.metric("Raw order rows", f"{cl['raw_rows']:,}", "Immutable source", delta_color="off", border=True)
        st.metric("Duplicates removed", f"{cl['duplicate_excess_rows']:,}", "3,702 pairs", delta_color="off", border=True)
        st.metric("UTC raw rows", f"{cl['utc_raw_rows']:,}", "30.04% legacy_pos", delta_color="off", border=True)
        st.metric("Dirty city raw rows", f"{cl['non_canonical_city_raw_rows']:,}", "13 raw -> 4 clean", delta_color="off", border=True)
        st.metric("Clean delivered", f"{cl['delivered_clean']:,}", "100% reconciled", delta_color="normal", border=True)

    col_l, col_r = st.columns(2)
    with col_l:
        with st.container(border=True):
            st.markdown("**Row reconciliation waterfall**")
            wf_df = pd.DataFrame(
                [
                    {"Step": "Raw rows (orders.csv)", "Rows": cl["raw_rows"]},
                    {"Step": "After dedup (−3,702)", "Rows": cl["raw_rows"] - cl["duplicate_excess_rows"]},
                    {"Step": "After test quarantine (−900)", "Rows": cl["raw_rows"] - cl["duplicate_excess_rows"] - cl["test_orders_dedup"]},
                    {"Step": "After refund split (−10,005)", "Rows": cl["delivered_clean"] + cl["cancelled_dedup"]},
                    {"Step": "Clean DELIVERED (−8,661 canc)", "Rows": cl["delivered_clean"]},
                ]
            )
            st.dataframe(
                wf_df,
                hide_index=True,
                width="stretch",
                alt="Row count reconciliation waterfall from 340,249 raw rows to 316,981 clean delivered orders",
                column_config={"Rows": st.column_config.NumberColumn("Row count", format="%,d")},
            )
            st.caption(
                f"If `legacy_pos` UTC timestamps were left unconverted (dedup non-test delivered): "
                f"**{int(utc_imp['fake_pre_launch_night']):,}** fake pre-launch night orders, "
                f"**{int(utc_imp['misclassified_night_to_day']):,}** night→day flips, "
                f"**{int(utc_imp['misclassified_day_to_night']):,}** day→night flips."
            )

    with col_r:
        with st.container(border=True):
            st.markdown("**UTC vs IST proof (`legacy_pos` raw vs converted hourly curve)**")
            utc_df = query_df(
                """
                SELECT
                    LPAD(CAST(h AS VARCHAR), 2, '0') || ':00' AS hour_label,
                    SUM(CASE WHEN raw_hour = h THEN 1 ELSE 0 END) AS raw_utc_hour,
                    SUM(CASE WHEN order_hour_ist = h THEN 1 ELSE 0 END) AS converted_ist_hour
                FROM (
                    SELECT order_hour_ist, CAST(SUBSTR(created_at_raw, 12, 2) AS INTEGER) AS raw_hour
                    FROM stg_orders_normalized
                    WHERE source_system = 'legacy_pos'
                ) t, UNNEST(range(0, 24)) AS hrs(h)
                GROUP BY h
                ORDER BY h
                """
            )
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis"},
                    "legend": {"bottom": 0},
                    "grid": {"left": 52, "right": 16, "top": 18, "bottom": 46},
                    "dataset": {"source": utc_df},
                    "xAxis": {"type": "category"},
                    "yAxis": {"type": "value"},
                    "series": [
                        {"name": "Raw UTC hour", "type": "line", "smooth": True, "encode": {"x": "hour_label", "y": "raw_utc_hour"}},
                        {"name": "Converted IST (+5:30)", "type": "line", "smooth": True, "encode": {"x": "hour_label", "y": "converted_ist_hour"}},
                    ],
                },
                height=290,
                alt="Proof that legacy_pos timestamps are UTC: raw peak at 14:00 shifts to the real 19:00-20:00 dinner peak after adding 5 hours 30 minutes",
            )

    with st.container(border=True):
        st.markdown("**City spelling standardization counts (`orders.csv` raw)**")
        city_map_df = query_df(
            """
            SELECT city_clean, city_raw, COUNT(*) AS raw_rows
            FROM stg_orders_normalized
            GROUP BY city_clean, city_raw
            ORDER BY city_clean, raw_rows DESC
            """
        )
        st.dataframe(
            city_map_df,
            hide_index=True,
            width="stretch",
            alt="Mapping of all 13 raw city spellings to 4 canonical cities with raw row counts",
            column_config={"raw_rows": st.column_config.NumberColumn("Raw rows", format="%,d")},
        )

elif view == "CFO memo":
    with st.container(border=True):
        st.markdown(load_markdown("reports/CFO_MEMO.md"))

elif view == "Final report":
    with st.container(border=True):
        st.markdown(load_markdown("reports/FINAL_REPORT.md"))

elif view == "AI judgment log":
    with st.container(border=True):
        st.markdown(load_markdown("reports/AI_JUDGMENT_LOG.md"))
