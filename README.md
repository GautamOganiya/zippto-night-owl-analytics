# Zippto Night Owl — Data Analyst Build (India AI Open, Round 2)

A reproducible, SQL-first analytics solution evaluating Zippto's **Night Owl** (`00:00–04:00 IST`) launch across 16 weeks (`2026-08-03` to `2026-11-22 IST`), built strictly from the untouched v1.1 dataset.

## Key Headline Findings
- **Clean delivered orders (Q1):** `316,981` (`340,249` raw − `3,702` duplicates − `900` test − `10,005` refund rows − `8,661` cancelled)
- **Night share & AOV (Q3, Q4):** `16.89%` of post-launch orders (`29,343 / 173,726`), AOV `₹475.08` (vs `₹575.30` day)
- **Night profitability (Q6, Q7):** **`−₹21.52/order`** (`−₹631,513.43` total over 56 nights; **Hyderabad** worst at `−₹52.14/order`, Gurugram `−₹50.65/order`). Only **`SBEN01`** (Bengaluru) breaks even today.
- **Free-delivery experiment (Q12):** **`+14.85%`** lift in night orders/assigned user (`p = 1.66e-10`), zero day cannibalization (`p = 0.28`), **but `−30.96%` drop in variable CM/assigned user** (`₹40.30 → ₹27.82`), costing an estimated **`₹263,313`** (`41.7%` of Night Owl's total loss).

---

## Project Structure

```text
Zippto Night Owl/
├── 1797833337810-zippto_night_owl_v1.1/   # Untouched original dataset (read-only)
├── DATA_AUDIT.md                          # Complete raw dataset audit & cleaning rules
├── FINAL_AUDIT_REPORT.md                  # Final audit checklist, reconciliation & verification
├── sql/
│   ├── 01_clean_orders.sql                # City map, UTC->IST, dedup, test quarantine
│   ├── 02_marts.sql                       # Dimensional model, -R refund split, 896 store-night spine
│   └── questions/q01..q12*.sql            # 12 standalone reproducible SQL queries
├── src/
│   ├── __init__.py
│   ├── config.py                          # Paths & source cost_sheet loader
│   ├── pipeline.py                        # DuckDB ETL + 13 fail-fast DQ assertions
│   ├── run_questions.py                   # Executes Q1–Q12 SQL & exports CSV/MD/JSON
│   ├── analytics.py                       # Deep dives: unit economics, SLA, refunds, RCT stats
│   └── forecast.py                        # Bonus 4-week night demand forecast + 14d backtest
├── output/
│   ├── answer_table.csv                   # Official Q1–Q12 answers + SQL
│   ├── answer_table.md                    # Formatted Q1–Q12 answer table with queries
│   ├── answers.json                       # Machine-readable Q1–Q12 outputs
│   ├── analysis_summary.json              # Verified analytics consumed by docs & UI
│   └── night_demand_forecast.json         # Bonus 4-week OLS forecast & holdout metrics
├── reports/
│   ├── CFO_MEMO.md                        # One-page CFO decision memo
│   ├── FINAL_REPORT.md                    # Full analytical & engineering report (M1–M7)
│   └── AI_JUDGMENT_LOG.md                 # AI usage, verification protocol & mistakes caught
├── app/
│   ├── __init__.py
│   ├── app.py                             # Streamlit 1.68 multipage dashboard (no login)
│   ├── data.py                            # Cached DuckDB query layer
│   └── app_pages/                         # 6 interactive pages (incl. break-even simulator)
├── notebooks/
│   └── zippto_night_owl_analysis.ipynb    # Reproducible walkthrough notebook
├── tests/
│   └── test_pipeline_and_metrics.py       # 10 pytest checks (raw CSV/JSON + forecast + AppTest)
├── .streamlit/config.toml                 # Dual light/dark BI theme (Geist, ECharts palette)
├── .gitignore
└── requirements.txt
```

---

## Quickstart (Reproduce Everything)

*Tested on Windows with Python 3.15.2 (macOS/Linux: use `source .venv/bin/activate`).*

```powershell
# 1. Create & activate virtual environment
python -m venv .venv
.venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Build & validate DuckDB warehouse (never modifies raw files)
python -m src.pipeline

# 4. Run all 12 official SQL questions, deep analytics & 4-week forecast
python -m src.run_questions
python -m src.analytics
python -m src.forecast

# 5. Run automated pytest verification suite (10 checks)
pytest -v

# 6. Launch interactive Streamlit dashboard (no login required)
streamlit run app/app.py --server.port 8501
```

---

## Key Methodological Notes
- **Original data integrity:** Nothing inside `1797833337810-zippto_night_owl_v1.1/` was modified.
- **Ambiguity transparency:** `DATA_AUDIT.md` and `output/answer_table.md` document exact sensitivities (`56` vs `57` nights, exact `cost_sheet.json` CM vs `22%` refund clawback, inclusive `<=` vs strict `<` SLA, and duplicate-count layers).
- **Git status note:** `git` was not installed on the local machine where this project was generated, so commit history was **not** faked or fabricated. After installing Git, initialize and commit cleanly in logical milestones:
  ```powershell
  git init
  git add .gitignore requirements.txt DATA_AUDIT.md 1797833337810-zippto_night_owl_v1.1/
  git commit -m "chore: add gitignore, dependencies, raw v1.1 dataset, and audit"
  git add sql/ src/
  git commit -m "feat: add reproducible DuckDB ETL pipeline, marts, forecast, and Q1-Q12 SQL"
  git add output/ reports/ notebooks/ tests/ FINAL_AUDIT_REPORT.md
  git commit -m "docs: add verified outputs, CFO memo, final report, AI log, and tests"
  git add .streamlit/ app/ README.md
  git commit -m "feat: add interactive Streamlit dashboard and submission README"
  ```
