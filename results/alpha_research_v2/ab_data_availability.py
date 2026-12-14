"""Inventory every local price store and measure usable daily history.

The V2 programme starts by answering three questions with evidence rather than
assumption:

1. How far back does daily OHLCV actually go, per symbol and per year?
2. How many symbols are liquid enough, in each year, to form a cross-section?
3. Is the daily store corporate-action adjusted, and how were gaps handled?

Outputs (all in this folder):
    daily_coverage.csv       one row per symbol
    daily_calendar.csv       one row per calendar year
    intraday_coverage.csv    one row per intraday store
    data_availability.json   the scalars quoted in DATA_AVAILABILITY.md

Usage::

    python ab_data_availability.py
"""
from __future__ import annotations

import glob
import json
import os

import numpy as np
import pandas as pd
import polars as pl

HERE = os.path.dirname(os.path.abspath(__file__))
DAILY_DIR = r"<DAILY_DATA_DIR>"
RAW_DIR = r"<RAW_DATA_DIR>"
ADJ_DIR = r"<ADJ_DATA_DIR>"
INTRADAY_DIRS = [
    r"<INTRADAY_DATA_DIR>",
    r"<RAW_DATA_DIR>",
]
LIQ_FLOOR_RS_M = 10.0          # 20-session ADV floor used by the scanner
MIN_BARS_YEAR = 60


def _daily_one(path: str) -> dict | None:
    try:
        df = pl.read_parquet(path)
    except Exception:
        return None
    need = {"Date", "Open", "High", "Low", "Close", "Volume"}
    if not need.issubset(set(df.columns)):
        return None
    df = df.select([c for c in
                    ["Date", "Open", "High", "Low", "Close", "Volume",
                     "Adj Close", "Adj Factor", "Gap Sessions"] if c in df.columns]
                   ).with_columns(pl.col("Date").cast(pl.Date)).sort("Date")
    if df.height == 0:
        return None
    sym = os.path.basename(path).replace(".parquet", "").upper()
    val = (pl.col("Close") * pl.col("Volume")).alias("val")
    d = df.with_columns(val)
    nz = d.filter(pl.col("Volume") > 0)
    return {
        "symbol": sym,
        "n_bars": d.height,
        "first": str(d["Date"].min()),
        "last": str(d["Date"].max()),
        "median_close": float(nz["Close"].median() or np.nan) if nz.height else np.nan,
        "median_val_rs_m": float(nz["val"].median() / 1e6) if nz.height else np.nan,
        "zero_vol_share": float((d["Volume"] == 0).mean()),
        "adj_changed": bool(
            ("Adj Factor" in d.columns) and (d["Adj Factor"] != 1.0).any()),
        "gap_sessions": int(d["Gap Sessions"].sum()) if "Gap Sessions" in d.columns else 0,
        "has_2020_plus": bool(d.filter(pl.col("Date") >= pl.date(2020, 1, 1)).height),
        "has_2015_plus": bool(d.filter(pl.col("Date") >= pl.date(2015, 1, 1)).height),
        "has_pre2010": bool(d.filter(pl.col("Date") < pl.date(2010, 1, 1)).height),
    }


def daily_inventory() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    paths = sorted(glob.glob(os.path.join(DAILY_DIR, "*.parquet")))
    rows = [r for p in paths if (r := _daily_one(p))]
    cov = pd.DataFrame(rows).sort_values("symbol").reset_index(drop=True)

    # union calendar from the store itself
    dates = []
    for p in paths:
        try:
            dates.append(pl.read_parquet(p, columns=["Date"])["Date"].cast(pl.Date))
        except Exception:
            continue
    all_dates = pl.concat(dates).unique().sort()
    cal = pd.DataFrame({"date": all_dates.to_list()})
    cal["date"] = pd.to_datetime(cal["date"])
    cal["year"] = cal["date"].dt.year
    by_year = (cal.groupby("year").size().rename("sessions").reset_index())

    # per-year cross-section width and liquidity
    yrows = []
    for p in paths:
        try:
            d = pl.read_parquet(p, columns=["Date", "Close", "Volume"])
            d = d.with_columns(pl.col("Date").cast(pl.Date))
        except Exception:
            continue
        d = d.with_columns((pl.col("Close") * pl.col("Volume") / 1e6).alias("val"))
        d = d.with_columns(pl.col("Date").dt.year().alias("year"))
        g = d.group_by("year").agg(
            n_bars=pl.len(),
            med_val=pl.col("val").median(),
            med_close=pl.col("Close").median(),
        )
        g = g.with_columns(pl.lit(os.path.basename(p)).alias("symbol"))
        yrows.append(g.to_pandas())
    per_year = pd.concat(yrows, ignore_index=True)
    per_year = per_year[per_year.n_bars >= MIN_BARS_YEAR]
    agg = (per_year.groupby("year")
           .agg(symbols=("symbol", "nunique"),
                liq_symbols=("med_val", lambda s: int((s >= LIQ_FLOOR_RS_M).sum())),
                median_val_rs_m=("med_val", "median"),
                median_close=("med_close", "median"))
           .reset_index())
    cal_year = by_year.merge(agg, on="year", how="left")
    cal_year = cal_year.rename(columns={"year": "year"})
    return cov, cal_year, {"store": DAILY_DIR}


def intraday_inventory() -> pd.DataFrame:
    rows = []
    for d in INTRADAY_DIRS:
        files = glob.glob(os.path.join(d, "**", "*.parquet"), recursive=True)
        if not files:
            continue
        info = {"dir": d, "files": len(files)}
        try:
            s = pl.read_parquet(files[0])
            info["cols"] = ",".join(s.columns)
            tcol = next((c for c in ("Datetime", "datetime", "Timestamp", "date")
                         if c in s.columns), None)
            if tcol:
                info["first"] = str(s[tcol].min())
                info["last"] = str(s[tcol].max())
                ts = s[tcol].sort()
                diffs = ts.diff().drop_nulls()
                # modal spacing in minutes
                if diffs.len():
                    mode = diffs.dt.total_minutes().mode().to_list()
                    info["modal_minutes"] = float(mode[0]) if mode else np.nan
        except Exception as e:                      # pragma: no cover
            info["error"] = str(e)[:120]
        rows.append(info)
    return pd.DataFrame(rows)


def main() -> int:
    cov, cal, meta = daily_inventory()
    intr = intraday_inventory()
    cov.to_csv(os.path.join(HERE, "daily_coverage.csv"), index=False)
    cal.to_csv(os.path.join(HERE, "daily_calendar.csv"), index=False)
    if not intr.empty:
        intr.to_csv(os.path.join(HERE, "intraday_coverage.csv"), index=False)

    meta.update({
        "n_symbols": int(len(cov)),
        "n_with_2020_plus": int(cov["has_2020_plus"].sum()),
        "n_with_2015_plus": int(cov["has_2015_plus"].sum()),
        "n_pre2010": int(cov["has_pre2010"].sum()),
        "first_date": str(cov["first"].min()),
        "last_date": str(cov["last"].max()),
        "median_bars": float(cov["n_bars"].median()),
        "adj_changed_symbols": int(cov["adj_changed"].sum()),
        "total_gap_sessions": int(cov["gap_sessions"].sum()),
    })
    with open(os.path.join(HERE, "data_availability.json"), "w",
              encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)

    print(f"daily symbols: {len(cov)}  first {meta['first_date']}  "
          f"last {meta['last_date']}")
    print(f"symbols with pre-2010 data: {meta['n_pre2010']}, "
          f"2015+: {meta['n_with_2015_plus']}, 2020+: {meta['n_with_2020_plus']}")
    print(f"adjusted symbols: {meta['adj_changed_symbols']}, "
          f"median bars/symbol: {meta['median_bars']:.0f}")
    print("\nper-year cross-section:")
    print(cal.to_string(index=False))
    if not intr.empty:
        print("\nintraday stores:")
        print(intr.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
