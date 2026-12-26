"""Statistical 4-week night demand forecast (Bonus requirement).

Uses post-launch daily night delivered orders (56 days: 2026-09-28 to 2026-11-22 IST)
with an OLS day-of-week + linear trend model (numpy/scipy — no extra dependencies).

Evaluation:
  - Rolling holdout backtest: train on first 42 days (Weeks 9-14), predict final
    14 days (Weeks 15-16), reporting MAE, RMSE, and MAPE.
  - Forecast: refit on all 56 days, project next 28 days (Weeks 17-20:
    2026-11-23 to 2026-12-20 IST) with 80% and 95% prediction intervals.

IMPORTANT ASSUMPTION:
  Statistical baseline assuming unchanged pricing (50/50 free_delivery/control),
  16 active night stores, and no major holidays/promos. Not a causal forecast.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

from src.config import DB_PATH, OUTPUT_DIR


def _design_matrix(dates: pd.Series, t_idx: np.ndarray) -> np.ndarray:
    """Intercept + linear trend + 6 day-of-week indicators (Monday = baseline)."""
    dow = pd.to_datetime(dates).dt.day_of_week.to_numpy()
    cols = [np.ones(len(t_idx)), t_idx.astype(float)]
    for d in range(1, 7):  # Tue..Sun
        cols.append((dow == d).astype(float))
    return np.column_stack(cols)


def _fit_predict(
    train_dates: pd.Series,
    train_y: np.ndarray,
    future_dates: pd.Series,
    start_t: int,
) -> tuple[np.ndarray, np.ndarray, float, float]:
    n = len(train_y)
    t_train = np.arange(n, dtype=float)
    X_train = _design_matrix(train_dates, t_train)
    beta, *_ = np.linalg.lstsq(X_train, train_y, rcond=None)
    resid = train_y - X_train @ beta
    df = max(n - X_train.shape[1], 1)
    s2 = float(np.sum(resid ** 2) / df)

    t_fut = np.arange(start_t, start_t + len(future_dates), dtype=float)
    X_fut = _design_matrix(future_dates, t_fut)
    yhat = X_fut @ beta

    XtX_inv = np.linalg.pinv(X_train.T @ X_train)
    pred_se = np.sqrt(s2 * (1.0 + np.sum((X_fut @ XtX_inv) * X_fut, axis=1)))
    t80 = float(stats.t.ppf(0.90, df))
    t95 = float(stats.t.ppf(0.975, df))
    return yhat, pred_se, t80, t95


def generate_night_forecast(db_path: Path = DB_PATH) -> dict:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        daily = con.execute(
            """
            SELECT
                night_date_ist AS date,
                SUM(night_orders) AS night_orders
            FROM store_night_spine
            GROUP BY night_date_ist
            ORDER BY night_date_ist
            """
        ).df()
    finally:
        con.close()

    daily["date"] = pd.to_datetime(daily["date"])
    y = daily["night_orders"].to_numpy(dtype=float)

    # 1. Holdout backtest: train W9-W14 (42 days), evaluate W15-W16 (14 days)
    split = 42
    bt_pred, _, _, _ = _fit_predict(
        daily["date"].iloc[:split], y[:split], daily["date"].iloc[split:], start_t=split
    )
    bt_actual = y[split:]
    mae = float(np.mean(np.abs(bt_actual - bt_pred)))
    rmse = float(np.sqrt(np.mean((bt_actual - bt_pred) ** 2)))
    mape = float(np.mean(np.abs((bt_actual - bt_pred) / bt_actual)) * 100.0)

    # Also compute linear trend slope & p-value on all 56 days
    t_all = np.arange(len(y), dtype=float)
    X_all = _design_matrix(daily["date"], t_all)
    beta_all, *_ = np.linalg.lstsq(X_all, y, rcond=None)
    resid_all = y - X_all @ beta_all
    df_all = len(y) - X_all.shape[1]
    s2_all = float(np.sum(resid_all ** 2) / df_all)
    XtX_inv = np.linalg.pinv(X_all.T @ X_all)
    slope_se = math.sqrt(s2_all * float(XtX_inv[1, 1]))
    slope_t = float(beta_all[1] / slope_se)
    slope_p = float(2.0 * (1.0 - stats.t.cdf(abs(slope_t), df_all)))

    # 2. 28-day forward forecast (Weeks 17-20)
    last_date = daily["date"].max()
    fut_dates = pd.Series(pd.date_range(last_date + pd.Timedelta(days=1), periods=28, freq="D"))
    yhat, se, t80, t95 = _fit_predict(daily["date"], y, fut_dates, start_t=len(y))

    forecast_rows = []
    for d, m, s in zip(fut_dates, yhat, se):
        forecast_rows.append(
            {
                "date": d.strftime("%Y-%m-%d"),
                "dow": d.strftime("%a"),
                "week_num": int((d - pd.Timestamp("2026-08-03")).days // 7 + 1),
                "forecast_orders": round(max(0.0, float(m)), 1),
                "p10": round(max(0.0, float(m - t80 * s)), 1),
                "p90": round(max(0.0, float(m + t80 * s)), 1),
                "p025": round(max(0.0, float(m - t95 * s)), 1),
                "p975": round(max(0.0, float(m + t95 * s)), 1),
            }
        )

    fc_df = pd.DataFrame(forecast_rows)
    weekly_fc = (
        fc_df.groupby("week_num", as_index=False)
        .agg(
            start_date=("date", "min"),
            end_date=("date", "max"),
            forecast_orders=("forecast_orders", "sum"),
            p10=("p10", "sum"),
            p90=("p90", "sum"),
        )
    )
    weekly_fc["forecast_orders"] = weekly_fc["forecast_orders"].round(0).astype(int)
    weekly_fc["p10"] = weekly_fc["p10"].round(0).astype(int)
    weekly_fc["p90"] = weekly_fc["p90"].round(0).astype(int)

    history_rows = [
        {
            "date": r["date"].strftime("%Y-%m-%d"),
            "dow": r["date"].strftime("%a"),
            "week_num": int((r["date"] - pd.Timestamp("2026-08-03")).days // 7 + 1),
            "actual_orders": int(r["night_orders"]),
        }
        for _, r in daily.iterrows()
    ]

    out = {
        "model": "OLS: Linear Trend + Day-of-Week Seasonality (trained on 56 post-launch nights)",
        "assumption_note": (
            "Statistical baseline assuming unchanged delivery-fee mix (50/50 free_delivery/control), "
            "16 active night stores, and no holiday/promo shocks. Not a causal forecast. "
            "Weekly p10/p90 are conservative sums of daily 80% prediction bounds."
        ),
        "trend": {
            "daily_slope_orders_per_day": round(float(beta_all[1]), 3),
            "daily_rate_change_per_week": round(float(beta_all[1] * 7.0), 2),
            "weekly_total_slope_orders": round(float(beta_all[1] * 49.0), 2),
            "t_stat": round(slope_t, 3),
            "p_value": round(slope_p, 5),
        },
        "backtest_14d_holdout": {
            "train_period": f"{daily['date'].iloc[0].strftime('%Y-%m-%d')} to {daily['date'].iloc[split - 1].strftime('%Y-%m-%d')}",
            "test_period": f"{daily['date'].iloc[split].strftime('%Y-%m-%d')} to {daily['date'].iloc[-1].strftime('%Y-%m-%d')}",
            "mae_orders_per_day": round(mae, 2),
            "rmse_orders_per_day": round(rmse, 2),
            "mape_pct": round(mape, 2),
        },
        "total_4w_forecast_orders": int(round(fc_df["forecast_orders"].sum())),
        "weekly_forecast": weekly_fc.to_dict(orient="records"),
        "daily_forecast": forecast_rows,
        "daily_history": history_rows,
    }
    (OUTPUT_DIR / "night_demand_forecast.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    return out


def main() -> None:
    res = generate_night_forecast()
    print("Model:", res["model"])
    print("Trend:", res["trend"])
    print("14-day holdout backtest:", res["backtest_14d_holdout"])
    print("Weekly forecast (W17-W20):")
    for w in res["weekly_forecast"]:
        print(" ", w)
    print("Total 4-week forecast orders:", res["total_4w_forecast_orders"])


if __name__ == "__main__":
    main()
