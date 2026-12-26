"""Shared cached DuckDB data loader and formatting helpers for the dashboard."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DB_PATH, OUTPUT_DIR, REPORTS_DIR  # noqa: E402


def inr(value: float, decimals: int = 2) -> str:
    sign = "−" if value < 0 else ""
    return f"{sign}₹{abs(value):,.{decimals}f}"


def inr_compact(value: float) -> str:
    sign = "−" if value < 0 else ""
    v = abs(value)
    if v >= 1e7:
        return f"{sign}₹{v / 1e7:.2f} Cr"
    if v >= 1e5:
        return f"{sign}₹{v / 1e5:.2f} L"
    if v >= 1e3:
        return f"{sign}₹{v / 1e3:.1f}k"
    return f"{sign}₹{v:,.0f}"


@st.cache_resource(max_entries=1)
def get_connection() -> duckdb.DuckDBPyConnection:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"DuckDB warehouse not found at {DB_PATH}. Run `python -m src.pipeline` first."
        )
    return duckdb.connect(str(DB_PATH), read_only=True)


@st.cache_data(ttl="1h")
def query_df(sql: str) -> pd.DataFrame:
    con = get_connection()
    return con.execute(sql).df()


@st.cache_data(ttl="1h")
def load_summary() -> dict:
    path = OUTPUT_DIR / "analysis_summary.json"
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(ttl="1h")
def load_answers() -> list[dict]:
    path = OUTPUT_DIR / "answers.json"
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(ttl="1h")
def load_markdown(rel_path: str) -> str:
    return (PROJECT_ROOT / rel_path).read_text(encoding="utf-8")


@st.cache_data(ttl="1h")
def get_cities() -> list[str]:
    df = query_df("SELECT DISTINCT city FROM dim_stores ORDER BY city")
    return df["city"].tolist()


def sql_where_cities(cities: list[str], col: str = "city_clean") -> str:
    if not cities:
        return "1=1"
    quoted = ", ".join("'" + c.replace("'", "''") + "'" for c in cities)
    return f"{col} IN ({quoted})"
