"""Shared cached DuckDB data loader and formatting helpers for the dashboard."""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DB_PATH, OUTPUT_DIR, RAW_DATA_DIR, SQL_DIR  # noqa: E402

_INIT_LOCK = threading.Lock()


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


def ensure_warehouse() -> Path:
    """Ensure the DuckDB warehouse exists, building it from untouched source data if missing."""
    if DB_PATH.is_file():
        return DB_PATH

    with _INIT_LOCK:
        # Re-check inside lock so concurrent cold-start sessions only build once.
        if DB_PATH.is_file():
            return DB_PATH

        missing: list[str] = []
        if not RAW_DATA_DIR.is_dir():
            missing.append(f"Raw dataset directory: {RAW_DATA_DIR}")
        if not SQL_DIR.is_dir():
            missing.append(f"SQL scripts directory: {SQL_DIR}")
        if missing:
            raise FileNotFoundError(
                "Cannot initialize DuckDB warehouse because required files are missing:\n- "
                + "\n- ".join(missing)
            )

        from src.pipeline import build_warehouse

        existed_before = DB_PATH.exists()
        try:
            with st.spinner(
                "Building DuckDB warehouse from source dataset (first run only)..."
            ):
                build_warehouse(DB_PATH)
        except Exception as exc:
            # Remove partial database file if this build attempt failed midway.
            if not existed_before and DB_PATH.exists():
                try:
                    DB_PATH.unlink()
                except OSError:
                    pass
            raise RuntimeError(
                f"Failed to build DuckDB warehouse at {DB_PATH} from {RAW_DATA_DIR}: {exc}"
            ) from exc

        if not DB_PATH.is_file():
            raise FileNotFoundError(
                f"Warehouse build completed without creating expected database file: {DB_PATH}"
            )
    return DB_PATH


@st.cache_resource(max_entries=1, show_spinner=False)
def _open_readonly_connection(db_path_str: str) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(db_path_str, read_only=True)


def get_connection() -> duckdb.DuckDBPyConnection:
    try:
        db_file = ensure_warehouse()
        return _open_readonly_connection(str(db_file))
    except Exception as exc:
        st.error(
            f"**DuckDB warehouse initialization failed:** {exc}\n\n"
            "Verify that `1797833337810-zippto_night_owl_v1.1/` and `sql/` are present in the "
            "repository, or run `python -m src.pipeline` locally to verify the build.",
            icon=":material/error:",
        )
        raise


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
