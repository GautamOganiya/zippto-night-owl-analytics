# AI Judgment & Verification Log — Zippto Night Owl

This document records transparently how AI was used during the Zippto Night Owl build, how every finding was independently verified against the raw dataset, and **real mistakes caught and corrected** during the analysis.

---

## 1. Where AI Accelerated Work

1. **Rapid full-file anomaly discovery:** Wrote standalone Python audit scripts in scratch space to profile all `340,249` raw rows in ~12 seconds — catching all 7 data-engineering traps simultaneously (`-R` refund suffix, `+6h` refund timestamp offset, phantom `2026-11-23` date, non-exact cross-system duplicates, UTC `legacy_pos` timestamps, trailing-whitespace city names, and `C_TEST_QA` test orders with `discount > gmv`).
2. **SQL pipeline & dimensional modeling:** Generated clean, parameterized DuckDB SQL (`sql/01_clean_orders.sql`, `sql/02_marts.sql`, and standalone `sql/questions/q01..q12.sql`) with deterministic deduplication and a `CROSS JOIN` store-night calendar spine.
3. **Statistical rigor:** Added SRM χ² testing, pre-launch A/A randomization balance check, Welch's t-test with Satterthwaite degrees of freedom and 95% confidence intervals, repeat-vs-activation decomposition, and unit-economics sensitivity analysis (`56` vs `57` nights; refund-adjusted vs raw `cost_sheet.json` CM).
4. **Automated verification & UI scaffolding:** Created `pytest` cross-checks that independently recompute Q1–Q12 from raw CSV/JSON files using pure Python stdlib (no shared DuckDB code), plus the interactive Streamlit dashboard.

---

## 2. Verification Protocol

Every metric cited in `output/answer_table.md`, `reports/CFO_MEMO.md`, `reports/FINAL_REPORT.md`, and `app/app.py` follows a strict three-layer check:

1. **Immutable raw staging:** Source files in `1797833337810-zippto_night_owl_v1.1/` are never modified; raw counts are asserted on every run.
2. **Fail-fast warehouse assertions (`src/pipeline.py`):** Exact row reconciliation waterfall, zero unmapped cities, zero orphan FKs, zero duplicate keys, zero refund linkage failures, zero negative `gmv - discount`, zero pre-launch night orders, zero night orders at non-night stores, and exact `896` store-nights.
3. **Independent stdlib recomputation (`tests/test_pipeline_and_metrics.py`):** Re-parses `orders.csv`, `cost_sheet.json`, `cost_rider_by_hour.csv`, and `experiment_assignment.csv` in pure Python and asserts exact numerical agreement with the DuckDB SQL outputs.

---

## 3. Real Examples Where AI Was Wrong (Caught & Corrected)

Transparency matters more than perfection. During the actual audit draft of this project, **real AI errors occurred and were caught before shipping**:

### Example 1 — Mental Arithmetic & Unverified Row Detail in Initial `DATA_AUDIT.md` Draft
- **What went wrong:** While drafting `DATA_AUDIT.md` after reading the audit outputs, the AI:
  1. Wrote a sample refund row `O0306630-R` with `rider_id = RMUM018` from memory instead of re-reading the exact CSV row.
  2. Estimated blended night variable contribution margin per order as **`₹50.39`** (implying `~46` orders/store-night break-even) via rough mental arithmetic instead of computing it programmatically.
  3. Left an inline draft note (`313,443? wait—see note below`) inside the `delivery_fee` summary cell.
- **How it was caught:** Reviewing the drafted markdown against raw `orders.csv` via a targeted verification script before finalizing `DATA_AUDIT.md`.
- **Verified correction:**
  - Actual `rider_id` on `O0306630-R` is **`RMUM035`** (not `RMUM018`).
  - Exact blended night variable CM/order is **`₹48.71`** (not `₹50.39`), yielding an exact break-even of **`47.2` orders/store-night** (`₹48.71 − ₹70.23 fixed store cost = −₹21.52`, matching Q6 to the paisa).
  - Exact raw `delivery_fee` counts: `₹0.0` (`26,806`), `₹15.0` (`299,102`), `₹25.0` (`14,341`) — summing to `340,249`.
- **Lesson enforced:** **Never perform mental math or recall row fields from memory.** Every single number in this final project is now programmatically generated into `output/analysis_summary.json` and `output/answers.json` and asserted by `pytest`.

### Example 2 — Literal Interpretation Risk on Refund Join Documentation
- **What could have gone wrong:** `questions.md` states *"Refunds are separate negative rows linked by `order_id`."* A naive SQL query written straight from that spec (`JOIN ON o.order_id = r.order_id`) produces **0 matched refunds**, silently inflating Net GMV by `₹1.88M` and reporting `0.00%` refund rate!
- **How it was caught:** Checking `status` combinations grouped by `order_id` during EDA immediately revealed zero `('DELIVERED', 'REFUNDED')` pairs and isolated `O<N>-R` as the actual key pattern, plus the exact `+21,600s` (`+6h`) timestamp shift.

---

## 4. Human Judgment Boundaries (What AI Does Not Decide)

Ambiguous business definitions were explicitly surfaced rather than silently invented:
- Whether **Q6/Q7 CM** deducts `22%` margin clawback on refunds (`−₹24.36` vs `−₹21.52` night CM/order).
- Whether **Q5 on-time SLA** is inclusive `<=` (`80.31%` night / `66.58%` day) vs strict `<` (`71.66%` / `55.62%`).
- Whether **Q10 duplicate count** reports all raw duplicates (`3,702`) vs non-test (`3,685`) vs delivered-only (`3,477` / `3,461`).
- Strategic judgment on **how to restructure free delivery and low-utilization cities** (presented as evidence-backed options with explicit assumptions and caveats, clearly separating verified facts from hypotheses).
