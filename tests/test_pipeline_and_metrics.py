"""Automated test suite verifying pipeline integrity and Q1-Q12 against raw files."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timedelta, timezone

import duckdb
import pytest

from src.config import DB_PATH, RAW_DATA_DIR
from src.run_questions import run_all_questions

IST = timezone(timedelta(hours=5, minutes=30))
LAUNCH_IST = datetime(2026, 9, 28, 0, 0, 0, tzinfo=IST)
CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def _parse_ist(ts: str) -> datetime:
    if ts.endswith("Z"):
        return (
            datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
            .replace(tzinfo=timezone.utc)
            .astimezone(IST)
        )
    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)


@pytest.fixture(scope="session")
def con():
    assert DB_PATH.exists(), f"Warehouse DB missing at {DB_PATH}. Run python -m src.pipeline first."
    c = duckdb.connect(str(DB_PATH), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="session")
def raw_reference():
    """Independent pure-Python computation straight from raw CSV/JSON files."""
    with (RAW_DATA_DIR / "orders.csv").open("r", encoding="utf-8", newline="") as f:
        orders = list(csv.DictReader(f))
    with (RAW_DATA_DIR / "cost_sheet.json").open("r", encoding="utf-8") as f:
        cs = json.load(f)
    with (RAW_DATA_DIR / "cost_rider_by_hour.csv").open("r", encoding="utf-8", newline="") as f:
        rider_costs = {int(r["hour"]): float(r["rider_cost_per_order"]) for r in csv.DictReader(f)}
    with (RAW_DATA_DIR / "experiment_assignment.csv").open("r", encoding="utf-8", newline="") as f:
        exp_map = {r["customer_id"]: r["experiment_group"] for r in csv.DictReader(f)}

    raw_count = len(orders)
    utc_raw_count = sum(1 for r in orders if r["created_at"].endswith("Z"))

    dedup = {}
    for r in orders:
        oid = r["order_id"]
        if oid not in dedup:
            dedup[oid] = r
    dups_removed = raw_count - len(dedup)

    deliv = []
    refunds = {}
    for oid, r in dedup.items():
        if r["is_test"] == "True":
            continue
        if r["status"] == "DELIVERED":
            dt = _parse_ist(r["created_at"])
            deliv.append(
                {
                    "order_id": oid,
                    "customer_id": r["customer_id"],
                    "store_id": r["store_id"],
                    "city": CITY_MAP[r["city"].strip().lower()],
                    "dt": dt,
                    "is_night": 0 <= dt.hour < 4,
                    "is_post": dt >= LAUNCH_IST,
                    "gmv": float(r["gmv"]),
                    "discount": float(r["discount"]),
                    "delivery_fee": float(r["delivery_fee"]),
                    "pmin": float(r["promised_minutes"]),
                    "dmin": float(r["delivered_minutes"]),
                    "rider_cost": rider_costs[dt.hour],
                    "exp_group": exp_map[r["customer_id"]],
                }
            )
        elif r["status"] == "REFUNDED":
            refunds[oid[:-2]] = abs(float(r["gmv"]))

    return {
        "raw_count": raw_count,
        "utc_raw_count": utc_raw_count,
        "dups_removed": dups_removed,
        "deliv": deliv,
        "refunds": refunds,
        "cost_sheet": cs,
        "exp_map": exp_map,
    }


def test_raw_source_untouched_and_counts(con, raw_reference):
    assert con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0] == raw_reference["raw_count"]
    assert raw_reference["raw_count"] == 340249


def test_no_unmapped_cities_or_orphans(con):
    assert con.execute("SELECT COUNT(*) FROM stg_orders_normalized WHERE city_clean LIKE 'UNMAPPED:%'").fetchone()[0] == 0
    assert (
        con.execute(
            """
            SELECT COUNT(*) FROM fact_refunds r
            LEFT JOIN fact_delivered_orders o ON r.parent_order_id = o.order_id
            WHERE o.order_id IS NULL
            """
        ).fetchone()[0]
        == 0
    )


def test_store_night_spine_excludes_refund_spillover(con):
    assert con.execute("SELECT COUNT(*) FROM store_night_spine").fetchone()[0] == 896
    max_date = str(con.execute("SELECT MAX(night_date_ist) FROM store_night_spine").fetchone()[0])
    assert max_date == "2026-11-22"


def test_q1_delivered_orders(con, raw_reference):
    q1 = con.execute("SELECT COUNT(*) FROM fact_delivered_orders").fetchone()[0]
    assert q1 == len(raw_reference["deliv"]) == 316981


def test_q2_net_gmv_by_city(con, raw_reference):
    rows = con.execute(
        """
        SELECT city_clean, SUM(gmv) - SUM(refund_amount_inr) AS net_gmv
        FROM fact_delivered_orders
        WHERE is_post_launch = TRUE
        GROUP BY city_clean
        ORDER BY net_gmv DESC
        """
    ).fetchall()
    expected = Counter()
    for o in raw_reference["deliv"]:
        if o["is_post"]:
            expected[o["city"]] += o["gmv"] - raw_reference["refunds"].get(o["order_id"], 0.0)
    assert [r[0] for r in rows] == ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    for city, val in rows:
        assert abs(val - expected[city]) < 0.05


def test_q3_q4_q5_q8_q9_match_raw(con, raw_reference):
    post = [o for o in raw_reference["deliv"] if o["is_post"]]
    night = [o for o in post if o["is_night"]]
    day = [o for o in post if not o["is_night"]]

    # Q3 night share
    q3_db = con.execute(
        "SELECT 100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*) FROM fact_delivered_orders WHERE is_post_launch"
    ).fetchone()[0]
    assert abs(q3_db - (100.0 * len(night) / len(post))) < 1e-6

    # Q4 AOV
    q4_n, q4_d = (
        con.execute("SELECT AVG(gmv) FROM fact_delivered_orders WHERE is_post_launch AND is_night = TRUE").fetchone()[0],
        con.execute("SELECT AVG(gmv) FROM fact_delivered_orders WHERE is_post_launch AND is_night = FALSE").fetchone()[0],
    )
    assert abs(q4_n - sum(o["gmv"] for o in night) / len(night)) < 0.01
    assert abs(q4_d - sum(o["gmv"] for o in day) / len(day)) < 0.01

    # Q5 On-time %
    q5_n = con.execute(
        "SELECT 100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END) FROM fact_delivered_orders WHERE is_post_launch AND is_night = TRUE"
    ).fetchone()[0]
    assert abs(q5_n - (100.0 * sum(o["dmin"] <= o["pmin"] for o in night) / len(night))) < 1e-6

    # Q8 Night repeat rate
    cust_cnt = Counter(o["customer_id"] for o in night)
    rep_py = 100.0 * sum(1 for v in cust_cnt.values() if v >= 2) / len(cust_cnt)
    q8_db = con.execute(
        """
        WITH pc AS (
            SELECT customer_id, COUNT(*) AS cnt
            FROM fact_delivered_orders WHERE is_post_launch AND is_night
            GROUP BY customer_id
        )
        SELECT 100.0 * SUM(CASE WHEN cnt >= 2 THEN 1 ELSE 0 END) / COUNT(*) FROM pc
        """
    ).fetchone()[0]
    assert abs(q8_db - rep_py) < 1e-6

    # Q9 Night refund rate
    ref_n_py = sum(raw_reference["refunds"].get(o["order_id"], 0.0) for o in night)
    q9_n_db = con.execute(
        "SELECT 100.0 * SUM(refund_amount_inr) / SUM(gmv) FROM fact_delivered_orders WHERE is_post_launch AND is_night"
    ).fetchone()[0]
    assert abs(q9_n_db - (100.0 * ref_n_py / sum(o["gmv"] for o in night))) < 1e-4


def test_q6_q7_contribution_margin(con, raw_reference):
    cs = raw_reference["cost_sheet"]
    gm = cs["gross_margin_on_goods"]
    pkg = cs["packaging_cost_per_order"]
    nsc = cs["night_store_cost_per_store_per_night_inr"]
    night = [o for o in raw_reference["deliv"] if o["is_post"] and o["is_night"]]

    rev_py = sum(gm * (o["gmv"] - o["discount"]) + o["delivery_fee"] for o in night)
    rid_py = sum(o["rider_cost"] for o in night)
    cm_py = (rev_py - rid_py - pkg * len(night) - 16 * 56 * nsc) / len(night)

    cm_db = con.execute("SELECT SUM(total_cm_inr) / SUM(night_orders) FROM store_night_spine").fetchone()[0]
    assert abs(cm_db - cm_py) < 0.01

    worst_city = con.execute(
        "SELECT city FROM store_night_spine GROUP BY city ORDER BY SUM(total_cm_inr)/SUM(night_orders) ASC LIMIT 1"
    ).fetchone()[0]
    assert worst_city == "Hyderabad"


def test_q10_q11_q12(con, raw_reference):
    q10 = con.execute("SELECT COUNT(*) FROM audit_duplicate_rows").fetchone()[0]
    assert q10 == raw_reference["dups_removed"] == 3702

    q11 = con.execute("SELECT SUM(CASE WHEN is_utc_raw THEN 1 ELSE 0 END) FROM stg_orders_normalized").fetchone()[0]
    assert q11 == raw_reference["utc_raw_count"] == 102224

    n_fd = sum(1 for v in raw_reference["exp_map"].values() if v == "free_delivery")
    n_ct = sum(1 for v in raw_reference["exp_map"].values() if v == "control")
    night = [o for o in raw_reference["deliv"] if o["is_post"] and o["is_night"]]
    fd_ord = sum(1 for o in night if o["exp_group"] == "free_delivery")
    ct_ord = sum(1 for o in night if o["exp_group"] == "control")
    lift_py = ((fd_ord / n_fd) / (ct_ord / n_ct) - 1.0) * 100.0

    results = run_all_questions()
    q12 = next(r for r in results if r["q_num"] == 12)
    fd_row = next(r for r in q12["rows"] if r["experiment_group"] == "free_delivery")
    assert abs(fd_row["lift_pct_free_vs_control"] - round(lift_py, 2)) < 0.02


def test_forecast_output_and_backtest():
    from src.forecast import generate_night_forecast

    fc = generate_night_forecast()
    assert len(fc["daily_history"]) == 56
    assert len(fc["daily_forecast"]) == 28
    assert len(fc["weekly_forecast"]) == 4
    assert all(r["forecast_orders"] >= 0 for r in fc["daily_forecast"])
    assert fc["backtest_14d_holdout"]["mape_pct"] < 15.0
    assert fc["total_4w_forecast_orders"] > 0


def test_dashboard_all_pages_and_city_reconciliation():
    import sys
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    app_dir = str(Path(__file__).resolve().parent.parent / "app")
    if app_dir not in sys.path:
        sys.path.insert(0, app_dir)

    app_path = Path(app_dir) / "app.py"
    at = AppTest.from_file(app_path, default_timeout=25).run()
    assert not at.exception
    metrics_all = {m.label: m.value for m in at.metric}
    assert metrics_all["Night CM / order"] == "−₹21.52"
    assert metrics_all["Clean delivered (16w)"] == "316,981"

    # Filtering to Bengaluru MUST show Bengaluru's Q07 CM (-₹1.77), NOT all-city (-₹21.52)
    at.pills(key="filter_cities").set_value(["Bengaluru"]).run()
    assert not at.exception
    metrics_blr = {m.label: m.value for m in at.metric}
    assert metrics_blr["Night CM / order"] == "−₹1.77"

    # Refund-margin toggle on Bengaluru -> -₹4.69
    at.toggle(key="toggle_refund_adj").set_value(True).run()
    assert not at.exception
    metrics_blr_ref = {m.label: m.value for m in at.metric}
    assert metrics_blr_ref["Night CM / order"] == "−₹4.69"

    # Reset back to all cities and refund off, then walk every page
    at.pills(key="filter_cities").set_value([]).run()
    at.toggle(key="toggle_refund_adj").set_value(False).run()
    for page in [
        "app_pages/questions.py",
        "app_pages/unit_economics.py",
        "app_pages/operations.py",
        "app_pages/experiment.py",
        "app_pages/data_quality.py",
    ]:
        at.switch_page(page).run()
        assert not at.exception, f"Exception on {page}: {at.exception}"

    # Verify DQ page sections render cleanly
    for section in ["CFO memo", "Final report", "AI judgment log"]:
        at.segmented_control(key="dq_section_view").set_value(section).run()
        assert not at.exception

    # Verify Unit Economics simulator sliders respond cleanly
    at.switch_page("app_pages/unit_economics.py").run()
    at.slider(key="sim_fee").set_value(30).run()
    assert not at.exception

