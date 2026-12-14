"""Monthly bars, aggregated from the daily store, with monthly-only features and targets.

Same discipline as the weekly build: a monthly bar is an aggregation of the same trades
(first daily open, last daily close, extremes, summed value).  **No signal is ever
resampled across timeframes** - every feature below is computed from the monthly series
only, and every target is a forward *monthly* return.

Basis: total-return (`adj_*`) prices.  Signal at the close of month *t*, entry at the open
of month *t+1*, exit at the close of month *t+h*.

Outputs
-------
monthly_panel.parquet
monthly_feature_list.json
monthly_quality.json
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
HORIZONS = [1, 2, 3, 6, 12]
MIN_MONTH_HISTORY = 36          # 3 years of monthly bars
MIN_MONTH_VALUE_RS = 200e6      # ~Rs 10 m/day x 20 sessions
MIN_PRICE = 10.0


def main() -> int:
    d = pd.read_parquet(os.path.join(HERE, "daily_research.parquet"),
                        columns=["date", "symbol", "sector", "eligible", "Raw Close",
                                 "adj_open", "adj_high", "adj_low", "adj_close",
                                 "value_rs", "extreme_move"])
    d["date"] = pd.to_datetime(d["date"])
    d = d.sort_values(["symbol", "date"])
    d["month"] = d["date"].values.astype("datetime64[M]").astype("datetime64[ns]")
    g = d.groupby(["symbol", "month"])
    m = g.agg(sector=("sector", "last"),
              open=("adj_open", "first"), high=("adj_high", "max"),
              low=("adj_low", "min"), close=("adj_close", "last"),
              raw_close=("Raw Close", "last"),
              value_rs=("value_rs", "sum"),
              days=("date", "size"),
              eligible_days=("eligible", "sum"),
              extreme=("extreme_move", "sum")).reset_index()
    m = m.sort_values(["symbol", "month"]).reset_index(drop=True)
    for c in ("extreme", "days"):
        m[c] = m[c].astype("int64")
    print(f"monthly rows {len(m):,}  symbols {m.symbol.nunique():,}  "
          f"months {m.month.nunique():,}")

    by = m.groupby("symbol", sort=False)

    def lag(s: pd.Series, k: int) -> pd.Series:
        return s.groupby(m["symbol"]).shift(k)

    def roll(s: pd.Series, k: int, fn: str) -> pd.Series:
        return s.groupby(m["symbol"]).transform(lambda x, k=k, fn=fn: getattr(x.rolling(k), fn)())

    m["ret_1"] = m["close"] / lag(m["close"], 1) - 1.0
    for k in (2, 3, 6, 12, 24):
        m[f"ret_{k}"] = m["close"] / lag(m["close"], k) - 1.0
    for k in (3, 6, 12):
        m[f"vol_{k}"] = roll(m["ret_1"], k, "std")
        m[f"ma_dist_{k}"] = m["close"] / roll(m["close"], k, "mean") - 1.0
    m["range_pct"] = (m["high"] - m["low"]) / m["close"].replace(0, np.nan)
    m["close_pos"] = (m["close"] - m["low"]) / (m["high"] - m["low"]).replace(0, np.nan)
    rmax = roll(m["close"], 12, "max")
    rmin = roll(m["close"], 12, "min")
    m["donch_12"] = (m["close"] - rmin) / (rmax - rmin).replace(0, np.nan)
    m["dist_high_12"] = m["close"] / rmax - 1.0
    m["liq_3"] = np.log1p(roll(m["value_rs"], 3, "mean"))
    m["adv_m"] = m["value_rs"] / m["days"].replace(0, np.nan) / 1e6
    m["up_share_6"] = roll(m["ret_1"].gt(0).astype(float), 6, "mean")
    m["accel"] = m["ret_3"] - m["ret_6"]

    entry = m["open"].groupby(m["symbol"]).shift(-1)
    for h in HORIZONS:
        exit_ = m["close"].groupby(m["symbol"]).shift(-h)
        m[f"fwd_ret_{h}"] = (exit_ / entry - 1.0) * 100.0
    m["entry_unbuyable"] = (entry / m["close"] - 1.0).abs() >= 0.15
    m["bar_no"] = by.cumcount() + 1
    m["eligible"] = ((m["bar_no"] >= MIN_MONTH_HISTORY)
                     & (m["days"] >= 10)
                     & (m["raw_close"] >= MIN_PRICE)
                     & (roll(m["value_rs"], 3, "mean") >= MIN_MONTH_VALUE_RS)
                     & (m["extreme"] == 0))

    feats = ["ret_1", "ret_2", "ret_3", "ret_6", "ret_12", "ret_24",
             "vol_3", "vol_6", "vol_12", "ma_dist_3", "ma_dist_6", "ma_dist_12",
             "range_pct", "close_pos", "donch_12", "dist_high_12", "liq_3",
             "up_share_6", "accel"]
    targets = [f"fwd_ret_{h}" for h in HORIZONS]
    for c in feats + targets:
        m[c] = m[c].astype("float32")
    m.to_parquet(os.path.join(HERE, "monthly_panel.parquet"), compression="zstd")

    e = m[m["eligible"]]
    q = {
        "monthly_rows": int(len(m)),
        "symbols": int(m["symbol"].nunique()),
        "months": int(m["month"].nunique()),
        "first_month": str(m["month"].min().date()),
        "last_month": str(m["month"].max().date()),
        "eligible_rows": int(len(e)),
        "eligible_months": int(e["month"].nunique()),
        "eligible_symbols": int(e["symbol"].nunique()),
        "names_per_month_median": float(e.groupby("month").size().median()),
        "names_per_month_min": int(e.groupby("month").size().min()),
        "names_per_month_max": int(e.groupby("month").size().max()),
        "median_monthly_value_rs_m": float(e["value_rs"].median() / 1e6),
        "median_price": float(e["raw_close"].median()),
        "entry_unbuyable_share": float(e["entry_unbuyable"].mean()),
        "features": feats,
        "targets": targets,
        "min_month_history": MIN_MONTH_HISTORY,
        "min_month_value_rs": MIN_MONTH_VALUE_RS,
    }
    L.write_json(os.path.join(HERE, "monthly_quality.json"), q)
    L.write_json(os.path.join(HERE, "monthly_feature_list.json"),
                 {"features": feats, "targets": targets})
    print(json.dumps(q, indent=2)[:1200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
