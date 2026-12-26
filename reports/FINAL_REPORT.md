# Zippto Night Owl — Final Analytical & Engineering Report

**Challenge:** India AI Open, Round 2 — Data Analyst (Build)  
**Dataset:** Zippto Night Owl v1.1 (`1797833337810-zippto_night_owl_v1.1/`, untouched)  
**Date:** 21 December 2026  

---

## 1. Mandatory Requirements Coverage (M1–M7)

| Req | Official Requirement | Primary Artifacts | Status |
| --- | --- | --- | --- |
| **M1** | Data cleaning and quality report | [DATA_AUDIT.md](../DATA_AUDIT.md), [sql/01_clean_orders.sql](../sql/01_clean_orders.sql), [sql/02_marts.sql](../sql/02_marts.sql), [src/pipeline.py](../src/pipeline.py) | **COMPLETE** (`13/13` fail-fast checks passed) |
| **M2** | Contribution margin and unit economics | [src/analytics.py](../src/analytics.py), [output/analysis_summary.json](../output/analysis_summary.json), `app/app_pages/unit_economics.py` | **COMPLETE** (`56n` & `57n` + refund sensitivities) |
| **M3** | All 12 official business questions with SQL queries | [output/answer_table.md](../output/answer_table.md), [output/answer_table.csv](../output/answer_table.csv), `sql/questions/q01..q12*.sql` | **COMPLETE** |
| **M4** | Free-delivery vs control experiment analysis | [src/analytics.py](../src/analytics.py), `app/app_pages/experiment.py`, Section 5 below | **COMPLETE** (`SRM`, `A/A`, Welch CI, city split) |
| **M5** | Interactive dashboard (no login) | [app/app.py](../app/app.py), `app/app_pages/*.py`, [.streamlit/config.toml](../.streamlit/config.toml) | **COMPLETE** (6 pages, live SQL, simulator) |
| **M6** | One-page CFO memo | [reports/CFO_MEMO.md](CFO_MEMO.md) | **COMPLETE** |
| **M7** | AI judgment report | [reports/AI_JUDGMENT_LOG.md](AI_JUDGMENT_LOG.md), Section 6 below | **COMPLETE** (verified real AI mistake documented) |
| *Bonus 1* | Four-week night demand forecast | [src/forecast.py](../src/forecast.py), [output/night_demand_forecast.json](../output/night_demand_forecast.json), `Operations & SLA` page | **COMPLETE** (14d holdout `MAPE = 4.61%`) |
| *Bonus 2* | AI Ask-the-Data chat | Not implemented | **INCOMPLETE** (optional; no LLM API key in offline no-login build) |

---

## 2. Data Quality & Cleaning Summary

Seven real-world traps were identified and resolved deterministically in SQL without touching the raw dataset:

1. **Refund key mismatch (`-R` suffix):** All `10,128` raw (`10,005` dedup) `REFUNDED` rows use `O<N>-R`. Stripping `-R` links `100%` of refunds to non-test `DELIVERED` orders with zero mismatches.
2. **Refund `+6 hour` timestamp offset:** Every refund row is stamped exactly `+21,600s` after its parent order (`3,894` date changes, `1,376` night→day flips, `2,981` day→night flips). All refunds are attributed strictly to the parent order's IST timestamp.
3. **Phantom `2026-11-23` spillover:** All `36` raw rows on `2026-11-23` are `REFUNDED` rows from `2026-11-22`. The store-night spine therefore ends on `2026-11-22` (`56` nights × `16` night-enabled stores = **`896` store-nights**).
4. **Mixed UTC vs IST timestamps:** `102,224` raw `legacy_pos` rows (`30.04%`) are ISO-8601 UTC (`...Z`), while `238,025` `app` rows are naive IST. Unconverted UTC creates `3,413` fake pre-launch night orders and misclassifies `12,071` post-launch delivered orders (dedup non-test).
5. **Non-exact duplicates (`3,702` excess pairs):** Only `1,133` are exact full-row duplicates; `2,569` differ on `city` spelling (`1,022`), `(created_at, source_system)` (`775`), or both (`772`). After normalizing city + IST, `0` pairs have conflicting fields.
6. **Non-canonical cities (`102,359` raw rows, `30.08%`):** `13` raw values (including trailing spaces) standardize cleanly to `Bengaluru`, `Mumbai`, `Gurugram`, and `Hyderabad` with `0` cross-table mismatches.
7. **Test orders (`917` raw / `900` dedup):** `is_test = True`, `T<N>`, `C_TEST_QA`, `gmv = 1.0` (`168` have `discount > gmv`). Quarantined prior to fact tables.

**Waterfall:** `340,249` raw → `336,547` unique → `335,647` non-test → `325,642` placed (`O000000–O0325641`, 0 gaps) → **`316,981` clean delivered** (`143,255` pre-launch, `144,383` post-launch day, `29,343` post-launch night).

---

## 3. Summary of Official Answers (Q1–Q12)

See [output/answer_table.md](../output/answer_table.md) for the exact SQL query behind every answer.

| Q# | Summary Answer |
| ---: | --- |
| **Q1** | **316,981** clean delivered orders (16 weeks) |
| **Q2** | **#1 Bengaluru** ₹32,123,771.74 · **#2 Mumbai** ₹29,164,027.49 · **#3 Gurugram** ₹17,017,372.66 · **#4 Hyderabad** ₹16,815,852.52 |
| **Q3** | **16.89%** night share since launch (`29,343 / 173,726`) |
| **Q4** | AOV (GMV): Night **₹475.08** · Day **₹575.30** |
| **Q5** | On-time % (`<=`): Night **80.31%** · Day **66.58%** *(strict `<`: 71.66% / 55.62%)* |
| **Q6** | CM/order (56 nights, exact `cost_sheet.json`): Night **−₹21.52** · Day **₹97.17** *(w/ 22% refund adj: −₹24.36 / ₹94.88)* |
| **Q7** | Most negative city: **Hyderabad (−₹52.14/order)** · Gurugram −₹50.65 · Mumbai −₹9.41 · Bengaluru −₹1.77 |
| **Q8** | Night repeat rate (≥2 orders): **85.72%** (`7,687 / 8,968`) |
| **Q9** | Refund rate (% GMV): Night **2.72%** · Day **1.81%** *(by order count: 4.62% / 2.99%)* |
| **Q10** | Duplicates removed: **3,702** raw excess rows *(non-test: 3,685; delivered: 3,477; non-test deliv: 3,461)* |
| **Q11** | Raw UTC rows: **102,224** (`30.04%`; non-test: `101,970`) |
| **Q12** | Experiment lift: `free_delivery` **0.74671** vs `control` **0.65013** → **+14.85%** (`p = 1.66e-10`) |

---

## 4. Unit Economics & Operational Deep Dive

### 4.1 City-Level Night P&L (56 Nights = 224 Store-Nights / City)

| City | Night Orders | Avg / Store-Night | Net Rev / Ord | Var CM / Ord | Fixed Store / Ord | Total CM / Ord | Total 56n CM | Break-even / sn |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Hyderabad** | 5,061 | 22.59 | ₹114.65 | ₹49.65 | ₹101.80 | **−₹52.14** | −₹263,896 | 46.3 |
| **Gurugram** | 5,239 | 23.39 | ₹112.68 | ₹47.68 | ₹98.34 | **−₹50.65** | −₹265,380 | 48.2 |
| **Mumbai** | 8,973 | 40.06 | ₹113.01 | ₹48.01 | ₹57.42 | **−₹9.41** | −₹84,422 | 47.9 |
| **Bengaluru** | 10,070 | 44.96 | ₹114.39 | ₹49.39 | ₹51.16 | **−₹1.77** | −₹17,816 | 46.6 |
| **Total** | **29,343** | **32.75** | **₹113.71** | **₹48.71** | **₹70.23** | **−₹21.52** | **−₹631,513** | **47.2** |

- **Store profitability:** Only **1 of 16** night-enabled stores (`SBEN01`, `46.21`/sn, `+₹0.25`/ord, `+₹636.62` total) is profitable at blended pricing.
- **Sensitivity:** Under 57 nights (if `2026-11-23` spillover were mistakenly added), night CM/order would be `−₹22.78`. Deducting `22%` margin on refunded GMV gives `−₹24.36`; deducting `100%` of refunded GMV gives `−₹34.44`.
- **Night refund paradox (Verified fact vs Hypothesis):** Night refund rate is ~50% higher than day regardless of SLA outcome (Night on-time: `4.68%` vs Night late: `4.40%`; Day on-time: `3.03%` vs Day late: `2.92%`). *Hypothesis (unverified):* Picking errors, stockouts, or fraud risk — requires `refund_reason` instrumentation.
- **Promo impact:** `NIGHT15` (`5,317` night orders) and `SAVE15` (`25,832` post-launch day orders) grant `min(15% GMV, ₹75)` with no effective minimum basket, lowering variable CM by **`₹13.80`/order** at night (`₹51.21 → ₹37.41`).

---

## 5. Free-Delivery Experiment Analysis

- **Randomization integrity:** SRM χ² = `0.9147` (`p = 0.3389`); pre-launch A/A day orders/user: `3.4076` vs `3.4141` (`−0.19%`, `p = 0.8257`). Fee compliance: `100%` (`₹0` night fee for `free_delivery`, `₹25` for `control`).
- **Primary lift:** Night orders/assigned user rose **`+14.85%`** (`95% CI: [+10.30%, +19.41%]`, Welch `t = +6.3914`, `p = 1.66e-10`).
- **No cannibalization:** Post-launch day orders/user moved `+0.95%` (`3.4539` vs `3.4213`, `p = 0.2752`).
- **Mechanism:** Primarily drove **order frequency** among already-active night shoppers (`3.469` vs `3.070` orders/active user, repeat rate `88.11%` vs `83.26%`), not new-user activation (`21.53%` vs `21.18%`).
- **Economic cost:** Variable CM/assigned user dropped **`−30.96%`** (`₹40.30 → ₹27.82`, `p = 5.50e-48`). Estimated fee-waiver cost vs all-control counterfactual: **`₹263,313.43`** (`41.7%` of Night Owl's total 56-night loss).
- **City heterogeneity:** Every city lost `27.18%–34.87%` of variable CM/user; Hyderabad's order lift (`+10.47%`) was not statistically significant at `α = 0.05` (`p = 0.0558`).

---

## 6. AI Judgment Summary

Full details are documented in [reports/AI_JUDGMENT_LOG.md](AI_JUDGMENT_LOG.md). Key highlights:
- **Where AI helped:** Rapid full-file anomaly scanning (`340k` rows), clean DuckDB SQL modeling, statistical test automation, independent `pytest` cross-checks, and Streamlit 1.68 dashboard scaffolding.
- **How findings were verified:** Three independent checks — immutable raw staging, `13` fail-fast pipeline assertions, and `8` `pytest` tests recomputing Q1–Q12 from raw CSV/JSON in pure Python stdlib.
- **Real example where AI was wrong:** In the initial `DATA_AUDIT.md` draft, AI wrote an unverified `rider_id` (`RMUM018` instead of `RMUM035`) on sample refund `O0306630-R`, mentally estimated blended night variable CM as `₹50.39` (instead of exact `₹48.71`, shifting break-even from `~46` to `47.2`), and left a draft note inside the `delivery_fee` cell. Direct script verification caught and corrected all three before finalizing.

---

## 7. Limitations & Recommended Next Steps

- **Missing operational fields:** No `refund_reason`, store lat/long, delivery distance, or customer acquisition cost (CAC) exist in v1.1.
- **Experiment horizon:** 8 weeks captures early repeat behavior; monitor churn if `free_delivery` users transition back to `₹25` fee.
- **Demand trend (Bonus forecast):** OLS linear trend + day-of-week model shows a statistically significant softening of `−1.05 orders/day` (`−51.6` total weekly orders/week, `t = −4.959`, `p = 0.00001`), with 14-day holdout `MAPE = 4.61%` (`MAE = 23.6` orders/day). Weeks 17–20 baseline forecast = **`13,433` orders** (`W17: 3,436 → W20: 3,281`) assuming unchanged pricing and store count.
- **No local `git` executable:** Git was not installed in the execution environment; commit history was not faked. See `README.md` for initializing Git and creating meaningful commits once Git is available.
