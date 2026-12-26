"""Reproducible Python + DuckDB ETL pipeline for Zippto Night Owl.

Reads original untouched files from 1797833337810-zippto_night_owl_v1.1/,
executes sql/01_clean_orders.sql and sql/02_marts.sql, runs fail-fast data
quality assertions, and persists data/processed/zippto_night_owl.duckdb.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

from src.config import DB_PATH, PROCESSED_DIR, RAW_DATA_DIR, SQL_DIR, load_cost_sheet


def _load_raw_tables(con: duckdb.DuckDBPyConnection) -> None:
    """Load untouched CSV/JSON source files into immutable raw_* DuckDB tables."""
    csv_map = {
        "raw_orders": "orders.csv",
        "raw_customers": "customers.csv",
        "raw_stores": "stores.csv",
        "raw_riders": "riders.csv",
        "raw_experiment": "experiment_assignment.csv",
        "raw_cost_rider_by_hour": "cost_rider_by_hour.csv",
    }
    for table_name, filename in csv_map.items():
        path = (RAW_DATA_DIR / filename).as_posix()
        con.execute(
            f"""
            CREATE OR REPLACE TABLE {table_name} AS
            SELECT * FROM read_csv('{path}', header=true, all_varchar=true, auto_detect=true, delim=',', quote='"', escape='"', nullstr='__NEVER_NULL__');
            """
        )

    cost_sheet = load_cost_sheet()
    con.execute("DROP TABLE IF EXISTS raw_cost_sheet;")
    con.execute(
        """
        CREATE TABLE raw_cost_sheet (
            gross_margin_on_goods DOUBLE,
            packaging_cost_per_order DOUBLE,
            night_store_cost_per_store_per_night_inr DOUBLE,
            notes VARCHAR
        );
        """
    )
    con.execute(
        "INSERT INTO raw_cost_sheet VALUES (?, ?, ?, ?)",
        [
            float(cost_sheet["gross_margin_on_goods"]),
            float(cost_sheet["packaging_cost_per_order"]),
            float(cost_sheet["night_store_cost_per_store_per_night_inr"]),
            str(cost_sheet.get("notes", "")),
        ],
    )


def _execute_sql_file(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    sql_text = path.read_text(encoding="utf-8")
    con.execute(sql_text)


def validate_warehouse(con: duckdb.DuckDBPyConnection) -> dict:
    """Run fail-fast data quality assertions on the cleaned warehouse."""
    checks: dict[str, tuple[int, int]] = {}

    def assert_eq(name: str, actual: int, expected: int) -> None:
        checks[name] = (actual, expected)
        if actual != expected:
            raise AssertionError(f"DQ check failed [{name}]: actual={actual}, expected={expected}")

    # 1. Exact row reconciliation
    raw_n = con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]
    dedup_n = con.execute("SELECT COUNT(*) FROM stg_orders_dedup").fetchone()[0]
    dup_n = con.execute("SELECT COUNT(*) FROM audit_duplicate_rows").fetchone()[0]
    test_n = con.execute("SELECT COUNT(*) FROM audit_test_orders").fetchone()[0]
    refund_n = con.execute("SELECT COUNT(*) FROM fact_refunds").fetchone()[0]
    fact_n = con.execute("SELECT COUNT(*) FROM fact_orders").fetchone()[0]
    deliv_n = con.execute("SELECT COUNT(*) FROM fact_delivered_orders").fetchone()[0]
    canc_n = con.execute("SELECT COUNT(*) FROM fact_orders WHERE status='CANCELLED'").fetchone()[0]

    assert_eq("dedup_plus_dups_eq_raw", dedup_n + dup_n, raw_n)
    assert_eq("test_plus_refund_plus_fact_eq_dedup", test_n + refund_n + fact_n, dedup_n)
    assert_eq("deliv_plus_canc_eq_fact", deliv_n + canc_n, fact_n)

    # 2. Zero unmapped cities
    unmapped_cities = con.execute(
        "SELECT COUNT(*) FROM stg_orders_normalized WHERE city_clean LIKE 'UNMAPPED:%'"
    ).fetchone()[0]
    assert_eq("zero_unmapped_cities", unmapped_cities, 0)

    # 3. Zero duplicate primary keys
    dup_pk_orders = con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM fact_orders"
    ).fetchone()[0]
    dup_pk_refunds = con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT parent_order_id) FROM fact_refunds"
    ).fetchone()[0]
    assert_eq("zero_dup_pk_orders", dup_pk_orders, 0)
    assert_eq("zero_dup_pk_refunds", dup_pk_refunds, 0)

    # 4. 100% refund linkage to non-test DELIVERED orders
    orphan_refunds = con.execute(
        """
        SELECT COUNT(*)
        FROM fact_refunds r
        LEFT JOIN fact_delivered_orders o ON r.parent_order_id = o.order_id
        WHERE o.order_id IS NULL
        """
    ).fetchone()[0]
    assert_eq("zero_orphan_refunds", orphan_refunds, 0)

    # 5. Zero negative net goods value (gmv - discount < 0) in non-test delivered
    neg_net_goods = con.execute(
        "SELECT COUNT(*) FROM fact_delivered_orders WHERE (gmv - discount) < 0"
    ).fetchone()[0]
    assert_eq("zero_negative_net_goods", neg_net_goods, 0)

    # 6. Zero null delivered_minutes in DELIVERED orders
    null_dmin = con.execute(
        "SELECT COUNT(*) FROM fact_delivered_orders WHERE delivered_minutes IS NULL"
    ).fetchone()[0]
    assert_eq("zero_null_delivered_minutes", null_dmin, 0)

    # 7. Zero pre-launch night orders and zero night orders at non-night stores
    pre_night = con.execute(
        "SELECT COUNT(*) FROM fact_delivered_orders WHERE is_post_launch = FALSE AND is_night = TRUE"
    ).fetchone()[0]
    non_night_store = con.execute(
        "SELECT COUNT(*) FROM fact_delivered_orders WHERE is_night = TRUE AND store_night_enabled = FALSE"
    ).fetchone()[0]
    assert_eq("zero_pre_launch_night_orders", pre_night, 0)
    assert_eq("zero_night_orders_at_non_night_stores", non_night_store, 0)

    # 8. Store-night spine integrity: 16 stores x 56 nights = 896
    sn_count = con.execute("SELECT COUNT(*) FROM store_night_spine").fetchone()[0]
    assert_eq("store_night_spine_896", sn_count, 896)

    # 9. Zero cross-table city mismatches after cleaning
    city_mismatch = con.execute(
        """
        SELECT COUNT(*)
        FROM fact_delivered_orders o
        JOIN dim_stores s ON o.store_id = s.store_id
        JOIN dim_customers c ON o.customer_id = c.customer_id
        JOIN dim_riders r ON o.rider_id = r.rider_id
        WHERE o.city_clean != s.city
           OR o.city_clean != c.city
           OR o.city_clean != r.city
        """
    ).fetchone()[0]
    assert_eq("zero_cross_table_city_mismatches", city_mismatch, 0)

    return {
        "status": "PASSED",
        "counts": {
            "raw_orders": raw_n,
            "duplicate_rows_removed": dup_n,
            "unique_order_ids": dedup_n,
            "test_orders_removed": test_n,
            "refund_rows_linked": refund_n,
            "non_test_placed_orders": fact_n,
            "cancelled_orders": canc_n,
            "clean_delivered_orders": deliv_n,
            "store_nights_post_launch": sn_count,
        },
        "checks_passed": len(checks),
    }


def build_warehouse(db_path: Path = DB_PATH) -> dict:
    """Build and validate the DuckDB warehouse end-to-end."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    try:
        _load_raw_tables(con)
        _execute_sql_file(con, SQL_DIR / "01_clean_orders.sql")
        _execute_sql_file(con, SQL_DIR / "02_marts.sql")
        report = validate_warehouse(con)
    finally:
        con.close()
    return report


def main() -> None:
    report = build_warehouse()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
