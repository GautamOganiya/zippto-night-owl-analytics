"""Zippto Night Owl — Interactive Decision Dashboard (Streamlit 1.68, no login)."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from data import get_cities  # noqa: E402

st.set_page_config(
    page_icon=":material/owl:",
    layout="wide",
    initial_sidebar_state="expanded",
)

def _reset_filters() -> None:
    st.session_state["filter_cities"] = []
    st.session_state["toggle_refund_adj"] = False


# Shared global filters in sidebar
with st.sidebar:
    st.markdown("### :material/owl: Zippto Night Owl")
    st.caption("India AI Open · Round 2 · Weeks 1–16 (Aug 3 – Nov 22, 2026 IST)")
    st.divider()

    cities_all = get_cities()
    selected_cities = st.pills(
        "Filter cities",
        cities_all,
        selection_mode="multi",
        default=[],
        key="filter_cities",
        bind="query-params",
        help="Leave empty to include all four cities. URL-synced via query params.",
    )
    st.session_state["active_cities"] = selected_cities if selected_cities else cities_all
    st.session_state["is_city_filtered"] = bool(selected_cities)

    include_refund_adj = st.toggle(
        "Deduct 22% refund margin in CM",
        value=False,
        key="toggle_refund_adj",
        help=(
            "Default follows cost_sheet.json verbatim (no refund deduction). "
            "Toggle on to inspect sensitivity with 22% gross margin clawed back on refunded GMV."
        ),
    )
    st.session_state["use_refund_adj"] = include_refund_adj

    if selected_cities or include_refund_adj:
        st.button(
            "Reset filters",
            icon=":material/restart_alt:",
            type="secondary",
            on_click=_reset_filters,
            width="stretch",
        )

    st.divider()
    st.caption("Data source: validated DuckDB warehouse built from untouched v1.1 source files.")

pages = [
    st.Page("app_pages/overview.py", title="Overview", icon=":material/dashboard:", default=True),
    st.Page("app_pages/questions.py", title="12 SQL questions", icon=":material/data_object:"),
    st.Page("app_pages/unit_economics.py", title="Unit economics & simulator", icon=":material/payments:"),
    st.Page("app_pages/operations.py", title="Operations & SLA", icon=":material/schedule:"),
    st.Page("app_pages/experiment.py", title="Experiment lab", icon=":material/science:"),
    st.Page("app_pages/data_quality.py", title="Data quality & memos", icon=":material/verified:"),
]

nav = st.navigation(pages)
nav.run()
