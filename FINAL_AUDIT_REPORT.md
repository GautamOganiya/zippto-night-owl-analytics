# Zippto Night Owl — Final Audit Report (`FINAL_AUDIT_REPORT.md`)

**Audit Date:** 22 December 2026  
**Project Folder:** `Zippto Night Owl/`  
**Source Dataset:** `1797833337810-zippto_night_owl_v1.1/` (**100% untouched** — verified exact byte sizes and timestamps)  
**Scope Compliance:** Worked strictly inside `Zippto Night Owl/`. Did not modify raw data files or any external project.

---

## 1. M1–M7 & Bonus Requirement Checklist

| Req | Requirement | Status | Verified Artifacts / Evidence |
| --- | --- | --- | --- |
| **M1** | Data cleaning and quality report | **COMPLETE** | [DATA_AUDIT.md](DATA_AUDIT.md), [sql/01_clean_orders.sql](sql/01_clean_orders.sql), [sql/02_marts.sql](sql/02_marts.sql), [src/pipeline.py](src/pipeline.py) (`13/13` fail-fast DQ checks passed) |
| **M2** | Contribution margin and unit economics | **COMPLETE** | [src/analytics.py](src/analytics.py), [output/analysis_summary.json](output/analysis_summary.json), [unit_economics.py](app/app_pages/unit_economics.py) (56n/57n + refund sensitivities + 16-store drill-down) |
| **M3** | All 12 official business questions with SQL queries | **COMPLETE** | `sql/questions/q01..q12*.sql`, [output/answer_table.md](output/answer_table.md), [output/answer_table.csv](output/answer_table.csv), [output/answers.json](output/answers.json) |
| **M4** | Free-delivery vs control experiment analysis | **COMPLETE** | [src/analytics.py](src/analytics.py), [experiment.py](app/app_pages/experiment.py) (SRM χ², pre-launch A/A, Welch t-test, 95% CI, cannibalization check, repeat vs activation, city heterogeneity) |
| **M5** | Interactive dashboard (no login) | **COMPLETE** | [app/app.py](app/app.py), `app/app_pages/*.py` (6 pages, URL-synced city pills, refund toggle, Reset button, simulator, CSV download, dual light/dark theme) |
| **M6** | One-page CFO memo | **COMPLETE** | [reports/CFO_MEMO.md](reports/CFO_MEMO.md) (evidence-backed, clear 3-step action plan separating facts from hypotheses) |
| **M7** | AI judgment report | **COMPLETE** | [reports/AI_JUDGMENT_LOG.md](reports/AI_JUDGMENT_LOG.md) (where AI helped, verification protocol, and real AI errors caught & corrected) |
| *Bonus 1* | Four-week night demand forecast | **COMPLETE** | [src/forecast.py](src/forecast.py), [output/night_demand_forecast.json](output/night_demand_forecast.json), [operations.py](app/app_pages/operations.py) (OLS trend + day-of-week; 14-day holdout `MAPE = 4.61%`) |
| *Bonus 2* | AI Ask-the-Data chat | **INCOMPLETE** | Optional bonus not implemented: no external LLM API key configured in this offline no-login build (deferred rather than shipping a fake/regex chat). |

---

## 2. Critical Numerical Reconciliation: `−₹21.52` vs `−₹1.77`

**Root Cause Verdict:** **NOT a calculation bug — different city scope.**

| Scope | Query / Source | Night Orders | Variable CM / Ord | Fixed Store Cost / Ord | Night CM / Order |
| --- | --- | ---: | ---: | ---: | ---: |
| **All 4 cities (official Q06)** | `q06_contribution_margin.sql`, `store_night_spine`, Notebook, Default Overview | `29,343` | `₹48.71` | `₹70.23` (`896` sn) | **`−₹21.52`** (`−₹631,513.43` total) |
| **Bengaluru only (Q07)** | `q07_worst_city_night_cm.sql`, Overview w/ `Bengaluru` selected | `10,070` | `₹49.39` | `₹51.16` (`224` sn) | **`−₹1.77`** (`−₹17,815.72` total) |
| **Mumbai only (Q07)** | `q07_worst_city_night_cm.sql`, Overview w/ `Mumbai` selected | `8,973` | `₹48.01` | `₹57.42` (`224` sn) | **`−₹9.41`** (`−₹84,421.58` total) |
| **Gurugram only (Q07)** | `q07_worst_city_night_cm.sql`, Overview w/ `Gurugram` selected | `5,239` | `₹47.68` | `₹98.34` (`224` sn) | **`−₹50.65`** (`−₹265,379.95` total) |
| **Hyderabad only (Q07)** | `q07_worst_city_night_cm.sql`, Overview w/ `Hyderabad` selected | `5,061` | `₹49.65` | `₹101.80` (`224` sn) | **`−₹52.14`** (`−₹263,896.17` total) |

- **Why a viewer can see `−₹1.77` on Overview:** `app/app.py` binds the `Filter cities` pill widget to URL query parameters (`bind="query-params"`). Opening the dashboard with `?filter_cities=Bengaluru` persisted (or clicking the Bengaluru pill) legitimately displays Bengaluru's exact Q07 value (`−₹1.77`).
- **Actual UX contradiction discovered & fixed:** On `overview.py`, the `st.info` Key Takeaway banner was previously hardcoded to all-city copy (`−₹21.52/order`, `₹6.32 L`, `16.89%`) even when a city filter was active, creating a confusing mismatch right beneath the `−₹1.77` KPI card.

---

## 3. Issues Discovered & Fixes Performed

| # | Issue Found | Location | Fix Performed |
| --- | --- | --- | --- |
| 1 | Hardcoded all-city `st.info` takeaway conflicted with filtered KPI cards (`−₹1.77` vs `−₹21.52`) | [overview.py](app/app_pages/overview.py) | Made takeaway banner dynamic to active city filter & refund toggle; added explicit yellow filter-active `st.warning` reminding user of official Q06 `−₹21.52`. |
| 2 | No one-click filter reset button for URL-bound sidebar filters | [app.py](app/app.py) | Added `Reset filters` button with `_reset_filters()` callback resetting `filter_cities` and `toggle_refund_adj`. |
| 3 | Hardcoded `SBEN01` caption in store profitability chart even when Bengaluru filtered out | [unit_economics.py](app/app_pages/unit_economics.py) | Made profitable-store count and names dynamic to selected cities. |
| 4 | Simulator default `sim_fee = ₹25` lacked side-by-side comparison vs actual blended `₹11.58/order` fee | [unit_economics.py](app/app_pages/unit_economics.py) | Added `Actual 56n CM (₹11.58 fee)` card with `Δ vs sim` and explicit default-slider explanation caption. |
| 5 | Experiment Lab did not clarify when sidebar city filter was active | [experiment.py](app/app_pages/experiment.py) | Added scope notice clarifying top-line RCT metrics reflect all `42,000` assigned users to preserve valid randomization. |
| 6 | Hardcoded promo CM caption (`~₹14/order`) | [operations.py](app/app_pages/operations.py) | Computed exact dynamic Day (`SAVE15`) and Night (`NIGHT15`) var CM deltas from filtered data. |
| 7 | `Orders / store-night` rounded `32.7` in KPI vs `32.75` in report | [overview.py](app/app_pages/overview.py) | Standardized KPI and scorecard display to `:.2f` (`32.75`). |
| 8 | M2 & M3 ordering in `FINAL_REPORT.md` differed from official M1–M7 checklist | [FINAL_REPORT.md](reports/FINAL_REPORT.md) | Realigned M1–M7 checklist verbatim and added Bonus 1 / Bonus 2 status. |
| 9 | Bonus 4-week night demand forecast not yet built | New [src/forecast.py](src/forecast.py) + [operations.py](app/app_pages/operations.py) | Implemented OLS linear trend + day-of-week model with 14-day holdout backtest (`MAPE = 4.61%`), fixed `dt.dayofweek` deprecation to `dt.day_of_week`, fixed `weekly_total_slope_orders` (`−51.61` total weekly orders/wk vs `−7.37` daily-rate change/wk), and added ECharts fan chart + weekly summary table. |
| 10 | Automated test suite lacked forecast + multi-page dashboard reconciliation tests | [test_pipeline_and_metrics.py](tests/test_pipeline_and_metrics.py) | Expanded from `8` to `10` tests covering forecast validity, `AppTest` reconciliation (`−₹21.52` all vs `−₹1.77` Bengaluru vs `−₹4.69` refund-adj), all 6 pages, DQ views, and simulator slider. |

---

## 4. Final Verified KPI Values

All verified directly against untouched source files (`cost_sheet.json`, `orders.csv`, `experiment_assignment.csv`, `cost_rider_by_hour.csv`):

| Metric | Verified Value | Scope / Basis |
| --- | --- | --- |
| Clean delivered orders (16w, Q01) | **`316,981`** | `143,255` pre-launch + `144,383` post-launch day + `29,343` post-launch night |
| Duplicates removed (Q10) | **`3,702`** | All raw excess pairs (`3,685` non-test; `3,477` delivered; `3,461` non-test deliv) |
| Raw UTC rows (Q11) | **`102,224`** (`30.04%`) | `100%` of `legacy_pos` rows (`101,970` non-test) |
| Net GMV since launch (Q02) | **₹95,121,024.41** | #1 Bengaluru `₹32,123,771.74` · #2 Mumbai `₹29,164,027.49` · #3 Gurugram `₹17,017,372.66` · #4 Hyderabad `₹16,815,852.52` |
| Night order share since launch (Q03) | **`16.89%`** | `29,343 / 173,726` |
| AOV — GMV (Q04) | Night **`₹475.08`** · Day **`₹575.30`** | Post-launch delivered |
| On-time SLA % (Q05) | Night **`80.31%`** · Day **`66.58%`** | Inclusive `<=` *(strict `<`: `71.66%` / `55.62%`)* |
| CM / order (Q06, 56 nights, exact `cost_sheet.json`) | Night **`−₹21.52`** · Day **`₹97.17`** | Blended night fee `₹11.58/o`, store cost `₹70.23/o`; w/ 22% refund adj: `−₹24.36` / `₹94.88` |
| Night 56-night P&L | **`−₹631,513.43`** | Var CM `₹1,429,286.57` − Store cost `₹2,060,800.00` (`896` store-nights) |
| Orders / store-night | **`32.75`** | Break-even: **`47.2`** (blended) / **`37.1`** (`₹25` control fee) |
| Worst city night CM / order (Q07) | **Hyderabad (`−₹52.14`)** | Gurugram `−₹50.65` · Mumbai `−₹9.41` · Bengaluru `−₹1.77` |
| Night repeat rate (Q08) | **`85.72%`** | `7,687 / 8,968` active night customers (`3.272` ord/active user) |
| Refund rate % GMV (Q09) | Night **`2.72%`** · Day **`1.81%`** | By order count: `4.62%` (`1,357`) / `2.99%` (`4,320`) |
| Experiment lift (Q12) | **`+14.85%`** | `free_delivery` `0.74671` vs `control` `0.65013` (`95% CI [+10.30%, +19.41%]`, `t=+6.3914`, `p=1.66e-10`) |
| Experiment var CM / assigned user | **`−30.96%`** | `₹27.82` vs `₹40.30` (`p=5.50e-48`); est. waiver loss `₹263,313.43` (`41.7%` of night loss) |
| 4-week night forecast (Bonus) | **`13,433` orders** | W17 `3,436` → W20 `3,281` (14d holdout `MAPE = 4.61%`, `MAE = 23.6`/day) |

---

## 5. SQL & Experiment Validation Results

Every standalone SQL file (`sql/questions/q01..q12*.sql`) was executed independently against `data/processed/zippto_night_owl.duckdb`:
- **Zero double counting:** `raw_orders` (`340,249`) → `stg_orders_dedup` (`336,547` unique `order_id`) → `fact_orders` (`325,642` unique `order_id`) → `fact_delivered_orders` (`316,981` unique `order_id`); `fact_refunds` (`10,005` unique `parent_order_id`).
- **Night window:** Exact `MIN/MAX(order_hour_ist)` for `is_night=TRUE` = `(0, 3)` (`00:00:00–03:59:59 IST`). Zero night orders outside window; zero delivered orders in hours `4–5`.
- **Date span:** Pre-launch `2026-08-03..2026-09-27` (`56` days); Post-launch delivered `2026-09-28..2026-11-22` (`56` nights). `store_night_spine` = `896` unique `(store_id, night_date_ist)`, `SUM(night_orders) = 29,343` (excludes `2026-11-23` refund spillover).
- **Cross-check agreement:** `q06_contribution_margin.sql` CM/order (`−21.5218`) = `store_night_spine` CM/order (`−21.5218`) to **4 decimal places**.
- **Experiment integrity:** `0` unassigned delivered orders; SRM χ² = `0.9147` (`p = 0.3389`); pre-launch A/A `p = 0.8257`; post-launch day cannibalization `p = 0.2752`; `100%` fee compliance (`₹0` vs `₹25` night).

---

## 6. Dashboard Testing Results

- **Live HTTP Streamlit Agent API (`--server.enableAgentApi=true`):**
  - `Overview`: `status=ready`, `errors=0`
  - `Overview` filtered `[Hyderabad]`: `status=ready`, `errors=0`
  - `questions`: `status=ready`, `errors=0`
  - `unit_economics`: `status=ready`, `errors=0`
  - `operations`: `status=ready`, `errors=0`
  - `experiment`: `status=ready`, `errors=0`
  - `data_quality`: `status=ready`, `errors=0`
  - Server console output: **zero warnings, zero tracebacks**.
- **`AppTest` full matrix (`pytest` + single-city sweep):**
  - `All cities` Overview = `−₹21.52`; `Bengaluru` = `−₹1.77`; `Bengaluru + refund adj` = `−₹4.69` — **PASS**.
  - Individual city sweeps (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`) on `operations.py` and `unit_economics.py` — **`0` exceptions**.
  - `dq_section_view` (`CFO memo`, `Final report`, `AI judgment log`) — **`0` exceptions**.
  - `unit_economics.py` simulator slider (`sim_fee = 30`) — **`0` exceptions**.
  - `output/answer_table.csv` download source verified: **12 rows**.
- **Automated tests:** `.venv\Scripts\python.exe -m pytest -v` → **`10 passed in 10.66s`**.

---

## 7. Remaining Limitations & Incomplete Items

1. **Optional Bonus — AI Ask-the-Data chat:** Not implemented because this submission runs locally with no login and no external LLM API keys.
2. **Git binary not installed locally:** `where.exe git` confirmed Git is absent on this machine, so no commits were created or fabricated. [README.md](README.md) contains the exact milestone commit sequence to run once Git is installed.
3. **Dataset limitations (cannot be resolved without upstream data):**
   - No `refund_reason` column (so root cause of the +50% higher night refund rate remains a *hypothesis*).
   - No store coordinates / delivery distance (so Hyderabad/Gurugram 4→2 consolidation assumes demand retention within wider delivery radius).
   - Forecast assumes unchanged 50/50 fee mix and 16 active night stores; weekly P10/P90 bounds are conservative sums of daily 80% intervals.
4. **Definition ambiguities (documented, not guessed):**
   - Exact `cost_sheet.json` CM (`−₹21.52`) vs 22% refund-adjusted (`−₹24.36`).
   - Inclusive `<=` SLA (`80.31%` night / `66.58%` day) vs strict `<` (`71.66%` / `55.62%`).
   - Duplicate count layers (`3,702` raw / `3,685` non-test / `3,477` delivered / `3,461` non-test delivered).

---

## 8. Exact Commands to Reproduce & Run

```powershell
# 1. Setup virtual environment (if starting fresh)
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 2. Build & validate DuckDB warehouse (source files remain untouched)
python -m src.pipeline

# 3. Generate Q1-Q12 answers, deep analytics & 4-week forecast
python -m src.run_questions
python -m src.analytics
python -m src.forecast

# 4. Run automated verification suite (10 tests)
pytest -v

# 5. Launch interactive dashboard (no login required)
streamlit run app/app.py --server.port 8501
```
