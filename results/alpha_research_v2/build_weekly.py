"""Weekly bars, built from the daily store, then weekly-only features and targets.

Why build from daily rather than re-download: a weekly bar is just an aggregation of the same
trades.  `open` is the first daily open of the week, `close` the last daily close, `high`/`low`
the extremes, and volume the sum.  No signal is ever resampled across timeframes: every feature
below is computed from the weekly series only, and every target is a forward weekly return.

Basis: total-return (`adj_*`) prices throughout.  Entry is the **next week's open**, exit the
close of week `t+h`.

Outputs
-------
weekly_panel.parquet    one row per (symbol, week)
weekly_feature_list.json
weekly_quality.json
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
HORIZONS = [1, 2, 4, 8, 12]
MIN_WEEK_HISTORY = 52
MIN_WEEK_VALUE_RS = 50e6      # ~Rs 10m/day
MIN_PRICE = 10.0


def main() -> int:
    d = pd.read_parquet(os.path.join(HERE, "daily_research.parquet"),
                        columns=["date", "symbol", "sector", "eligible", "Raw Close",
                                 "adj_open", "adj_high", "adj_low", "adj_close",
                                 "value_rs", "extreme_move", "entry_unbuyable"])
    d["date"] = pd.to_datetime(d["date"])
    d = d.sort_values(["symbol", "date"])
    d["week"] = (d["date"]
                 - pd.to_timedelta(d["date"].dt.dayofweek, unit="D")).dt.normalize()
    g = d.groupby(["symbol", "week"])
    w = g.agg(sector=("sector", "last"),
              open=("adj_open", "first"), high=("adj_high", "max"),
              low=("adj_low", "min"), close=("adj_close", "last"),
              raw_close=("Raw Close", "last"),
              value_rs=("value_rs", "sum"),
              days=("date", "size"),
              eligible_days=("eligible", "sum"),
              extreme=("extreme_move", "sum")).reset_index()
    w = w.sort_values(["symbol", "week"]).reset_index(drop=True)
    w["extreme"] = w["extreme"].astype("int64")
    w["days"] = w["days"].astype("int64")
    print(f"weekly rows {len(w):,}  symbols {w.symbol.nunique():,}  weeks {w.week.nunique():,}")

    by = w.groupby("symbol", sort=False)
    def lag(s: pd.Series, k: int) -> pd.Series:
        return s.groupby(w["symbol"]).shift(k)

    w["ret_1"] = w["close"] / lag(w["close"], 1) - 1.0
    for k in (2, 4, 8, 12, 26, 52):
        w[f"ret_{k}"] = w["close"] / lag(w["close"], k) - 1.0
    for k in (4, 12, 26):
        w[f"vol_{k}"] = (w["ret_1"].groupby(w["symbol"])
                         .transform(lambda s, k=k: s.rolling(k).std()))
        w[f"ma_dist_{k}"] = w["close"] / (w["close"].groupby(w["symbol"])
                                          .transform(lambda s, k=k: s.rolling(k).mean())) - 1.0
    w["range_pct"] = (w["high"] - w["low"]) / w["close"].replace(0, np.nan)
    w["gap_pct"] = w["open"] / lag(w["close"], 1) - 1.0
    w["close_pos"] = (w["close"] - w["low"]) / (w["high"] - w["low"]).replace(0, np.nan)
    rmax = w["close"].groupby(w["symbol"]).transform(lambda s: s.rolling(52).max())
    rmin = w["close"].groupby(w["symbol"]).transform(lambda s: s.rolling(52).min())
    w["donch_52"] = (w["close"] - rmin) / (rmax - rmin).replace(0, np.nan)
    w["dist_high_52"] = w["close"] / rmax - 1.0
    w["liq_12"] = np.log1p(w["value_rs"].groupby(w["symbol"])
                           .transform(lambda s: s.rolling(12).mean()))
    w["turnover_12"] = np.log1p(w["value_rs"] / w["value_rs"].groupby(w["symbol"])
                                .transform(lambda s: s.rolling(12).mean()))
    w["skew_12"] = (w["ret_1"].groupby(w["symbol"])
                    .transform(lambda s: s.rolling(12).skew()))
    w["max_ret_12"] = (w["ret_1"].groupby(w["symbol"])
                       .transform(lambda s: s.rolling(12).max()))
    w["up_share_12"] = (w["ret_1"].gt(0).astype(float).groupby(w["symbol"])
                        .transform(lambda s: s.rolling(12).mean()))
    w["accel"] = w["ret_4"] - w["ret_12"]

    # targets: next week's open -> close of week t+h
    entry = w["open"].groupby(w["symbol"]).shift(-1)
    for h in HORIZONS:
        exit_ = w["close"].groupby(w["symbol"]).shift(-h)
        w[f"fwd_ret_{h}"] = (exit_ / entry - 1.0) * 100.0

    w["entry_unbuyable"] = (w["open"].groupby(w["symbol"]).shift(-1)
                            / w["close"] - 1.0) >= 0.075
    w["bar_no"] = by.cumcount() + 1
    w["eligible"] = ((w["bar_no"] >= MIN_WEEK_HISTORY)
                     & (w["days"] >= 3)
                     & (w["raw_close"] >= MIN_PRICE)
                     & (w["value_rs"].groupby(w["symbol"])
                        .transform(lambda s: s.rolling(12).mean()) >= MIN_WEEK_VALUE_RS)
                     & (w["extreme"] == 0))

    feats = ["ret_1", "ret_2", "ret_4", "ret_8", "ret_12", "ret_26", "ret_52",
             "vol_4", "vol_12", "vol_26", "range_pct", "gap_pct", "close_pos",
             "ma_dist_4", "ma_dist_12", "ma_dist_26", "donch_52", "dist_high_52",
             "liq_12", "turnover_12", "skew_12", "max_ret_12", "up_share_12", "accel"]
    targets = [f"fwd_ret_{h}" for h in HORIZONS]
    for c in feats + targets:
        w[c] = w[c].astype("float32")
    w.to_parquet(os.path.join(HERE, "weekly_panel.parquet"), compression="zstd")

    e = w[w["eligible"]]
    q = {
        "weekly_rows": int(len(w)),
        "symbols": int(w["symbol"].nunique()),
        "weeks": int(w["week"].nunique()),
        "first_week": str(w["week"].min().date()),
        "last_week": str(w["week"].max().date()),
        "eligible_rows": int(len(e)),
        "eligible_weeks": int(e["week"].nunique()),
        "eligible_symbols": int(e["symbol"].nunique()),
        "names_per_week_median": float(e.groupby("week").size().median()),
        "names_per_week_min": int(e.groupby("week").size().min()),
        "names_per_week_max": int(e.groupby("week").size().max()),
        "median_weekly_value_rs_m": float(e["value_rs"].median() / 1e6),
        "median_price": float(e["raw_close"].median()),
        "entry_unbuyable_share": float(e["entry_unbuyable"].mean()),
        "features": feats,
        "targets": targets,
        "min_week_history": MIN_WEEK_HISTORY,
        "min_week_value_rs": MIN_WEEK_VALUE_RS,
    }
    L.write_json(os.path.join(HERE, "weekly_quality.json"), q)
    L.write_json(os.path.join(HERE, "weekly_feature_list.json"),
                 {"features": feats, "targets": targets})
    print(json.dumps(q, indent=2)[:1200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
