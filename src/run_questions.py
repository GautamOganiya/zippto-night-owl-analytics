"""Execute sql/questions/q01..q12 against DuckDB and emit official answer tables."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import duckdb

from src.config import DB_PATH, OUTPUT_DIR, QUESTIONS_SQL_DIR

QUESTION_SPECS = [
    (1, "q01_delivered_orders.sql", "How many delivered orders are there after cleaning (all 16 weeks)?"),
    (2, "q02_net_gmv_by_city.sql", "What is the net GMV (GMV minus refunds) by city since launch? Rank the cities."),
    (3, "q03_night_share.sql", "What share of orders since launch are night orders (%)?"),
    (4, "q04_aov_night_vs_day.sql", "What is the average order value (GMV) of night orders and of day orders since launch?"),
    (5, "q05_ontime_pct.sql", "What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?"),
    (6, "q06_contribution_margin.sql", "What is the contribution margin per order for night and for day orders since launch?"),
    (7, "q07_worst_city_night_cm.sql", "Which city has the most negative contribution margin per night order?"),
    (8, "q08_night_repeat_rate.sql", "What is the night repeat rate (% of active night customers with >= 2 night orders since launch)?"),
    (9, "q09_refund_rate.sql", "What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?"),
    (10, "q10_duplicates_removed.sql", "How many duplicate order rows did you remove?"),
    (11, "q11_utc_raw_rows.sql", "How many raw rows have timestamps stamped in UTC?"),
    (12, "q12_experiment_lift.sql", "Experiment: night orders per assigned user (free_delivery vs control) and % lift?"),
]


def _inr(val: float) -> str:
    sign = "−" if val < 0 else ""
    return f"{sign}₹{abs(val):,.2f}"


def _format_answer(q_num: int, rows: list[dict]) -> str:
    if q_num == 1:
        return f"{int(rows[0]['delivered_orders_clean']):,} delivered orders"
    if q_num == 2:
        parts = [f"#{int(r['city_rank'])} {r['city']}: {_inr(r['net_gmv_inr'])}" for r in rows]
        return "; ".join(parts)
    if q_num == 3:
        r = rows[0]
        return f"{r['night_share_pct']:.2f}% ({int(r['night_orders']):,} / {int(r['total_post_launch_orders']):,})"
    if q_num == 4:
        return "; ".join(f"{r['daypart']}: {_inr(r['aov_gmv_inr'])}" for r in rows)
    if q_num == 5:
        return "; ".join(
            f"{r['daypart']}: {r['on_time_pct_lte']:.2f}% (<=) [strict <: {r['on_time_pct_strict_lt']:.2f}%]"
            for r in rows
        )
    if q_num == 6:
        return "; ".join(
            f"{r['daypart']}: {_inr(r['cm_per_order_inr'])} (w/ 22% refund adj: {_inr(r['cm_per_order_with_22pct_refund_adj_inr'])})"
            for r in rows
        )
    if q_num == 7:
        worst = rows[0]
        rest = ", ".join(f"{r['city']} {_inr(r['cm_per_night_order_inr'])}" for r in rows)
        return f"{worst['city']} ({_inr(worst['cm_per_night_order_inr'])}/order) — All: {rest}"
    if q_num == 8:
        r = rows[0]
        return f"{r['night_repeat_rate_pct']:.2f}% ({int(r['repeat_night_customers']):,} / {int(r['active_night_customers']):,})"
    if q_num == 9:
        return "; ".join(
            f"{r['daypart']}: {r['gmv_refund_rate_pct']:.2f}% of GMV ({r['order_refund_rate_pct']:.2f}% of orders)"
            for r in rows
        )
    if q_num == 10:
        r = rows[0]
        return (
            f"{int(r['duplicate_rows_removed_all_raw']):,} raw excess rows "
            f"(non-test: {int(r['duplicate_rows_non_test']):,}; delivered: {int(r['duplicate_rows_delivered_all']):,}; "
            f"non-test delivered: {int(r['duplicate_rows_delivered_non_test']):,})"
        )
    if q_num == 11:
        r = rows[0]
        return f"{int(r['utc_raw_rows']):,} raw rows ({r['utc_share_pct']:.2f}%; non-test: {int(r['utc_raw_rows_non_test']):,})"
    if q_num == 12:
        fd = next(r for r in rows if r["experiment_group"] == "free_delivery")
        ct = next(r for r in rows if r["experiment_group"] == "control")
        return (
            f"free_delivery: {fd['night_orders_per_assigned_user']:.5f} ({int(fd['total_night_orders']):,}/{int(fd['assigned_users']):,}); "
            f"control: {ct['night_orders_per_assigned_user']:.5f} ({int(ct['total_night_orders']):,}/{int(ct['assigned_users']):,}); "
            f"Lift: +{fd['lift_pct_free_vs_control']:.2f}%"
        )
    return str(rows)


def run_all_questions(db_path: Path = DB_PATH) -> list[dict]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    results: list[dict] = []
    try:
        for q_num, filename, question in QUESTION_SPECS:
            sql_path = QUESTIONS_SQL_DIR / filename
            sql = sql_path.read_text(encoding="utf-8").strip()
            df = con.execute(sql).df()
            rows = df.to_dict(orient="records")
            results.append(
                {
                    "q_num": q_num,
                    "sql_file": f"sql/questions/{filename}",
                    "question": question,
                    "answer": _format_answer(q_num, rows),
                    "sql": sql,
                    "rows": rows,
                }
            )
    finally:
        con.close()

    # Write CSV
    csv_path = OUTPUT_DIR / "answer_table.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Q#", "Question", "Answer", "SQL File", "SQL Query"])
        for r in results:
            writer.writerow([f"Q{r['q_num']}", r["question"], r["answer"], r["sql_file"], r["sql"]])

    # Write Markdown
    md_lines = [
        "# Zippto Night Owl — Official Answer Table (Q1–Q12)",
        "",
        "All answers are generated directly by executing the standalone SQL files in `sql/questions/` against the validated DuckDB warehouse (`data/processed/zippto_night_owl.duckdb`).",
        "",
        "## Summary Table",
        "",
        "| Q# | Question | Answer | SQL File |",
        "| ---: | --- | --- | --- |",
    ]
    for r in results:
        md_lines.append(f"| **Q{r['q_num']}** | {r['question']} | {r['answer']} | `{r['sql_file']}` |")

    md_lines.extend(["", "## Queries & Detailed Output", ""])
    for r in results:
        md_lines.append(f"### Q{r['q_num']}: {r['question']}")
        md_lines.append(f"**Answer:** {r['answer']}")
        md_lines.append("")
        md_lines.append("```sql")
        md_lines.append(r["sql"])
        md_lines.append("```")
        md_lines.append("")

    (OUTPUT_DIR / "answer_table.md").write_text("\n".join(md_lines), encoding="utf-8")

    # Write JSON
    (OUTPUT_DIR / "answers.json").write_text(
        json.dumps(results, indent=2, default=str), encoding="utf-8"
    )
    return results


def main() -> None:
    results = run_all_questions()
    for r in results:
        print(f"Q{r['q_num']:02d}: {r['answer']}")


if __name__ == "__main__":
    main()
