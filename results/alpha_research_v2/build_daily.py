"""Build the daily OHLCV panel and its data-quality record.

Source: ``D:\\PSX\\yf_stock_prices_clean`` -- one parquet per symbol, already
split-adjusted (``Close``) and total-return adjusted (``Adj Close``), with the
unadjusted prices preserved in ``Raw *`` and an explicit ``Adj Factor`` and
``Gap Sessions`` column.

What this script settles, with evidence rather than assumption:

* which sessions are real PSX sessions (calendar = dates on which at least
  ``CAL_MIN_SYMBOLS`` symbols have a bar);
* that ``Adj Close`` -- not ``Close`` -- is the correct return series, because
  ``Close`` is only split-adjusted: LUCK on 2025-04-10 shows -79 % from ``Raw
  Close`` and +1 % from ``Adj Close``;
* how much of the store still contains unadjusted corporate actions, and which
  symbols are affected;
* point-in-time coverage of a tradeable universe (ADV, price, own history).

Outputs
-------
daily_panel.parquet      one row per (symbol, date), all raw columns + returns
daily_calendar.csv       sessions and cross-section width
daily_quality.csv        per-symbol quality record
daily_quality.json       scalars quoted in DATA_AVAILABILITY.md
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
CAL_MIN_SYMBOLS = 100

KEEP = ["Date", "Open", "High", "Low", "Close", "Adj Close", "Adj Factor",
        "Raw Open", "Raw High", "Raw Low", "Raw Close", "Volume", "Raw Volume",
        "Gap Sessions"]


def load_one(path: str) -> pl.DataFrame | None:
    try:
        d = pl.read_parquet(path)
    except Exception:
        return None
    if "Date" not in d.columns:
        return None
    d = d.with_columns(pl.col("Date").cast(pl.Date))
    cols = [c for c in KEEP if c in d.columns]
    d = d.select(cols).drop_nulls(["Date", "Raw Close"]).sort("Date")
    d = d.unique(subset=["Date"], keep="last")
    if d.height < 5:
        return None
    for c in ("Raw Open", "Raw High", "Raw Low", "Raw Close", "Adj Close",
              "Open", "High", "Low", "Close"):
        if c in d.columns:
            d = d.with_columns(pl.col(c).cast(pl.Float64))
    if "Volume" not in d.columns:
        d = d.with_columns(pl.lit(0.0).alias("Volume"))
    if "Raw Volume" not in d.columns:
        d = d.with_columns(pl.col("Volume").alias("Raw Volume"))
    if "Adj Factor" not in d.columns:
        d = d.with_columns(pl.lit(1.0).alias("Adj Factor"))
    if "Gap Sessions" not in d.columns:
        d = d.with_columns(pl.lit(0).alias("Gap Sessions"))
    d = d.with_columns([
        pl.lit(os.path.basename(path)[:-8].upper()).alias("symbol"),
        pl.col("Volume").cast(pl.Float64),
        pl.col("Raw Volume").cast(pl.Float64),
        pl.col("Adj Factor").cast(pl.Float64),
        pl.col("Gap Sessions").cast(pl.Int32),
        (pl.col("Raw Close") * pl.col("Raw Volume")).alias("value_rs"),
    ])
    return d


def main() -> int:
    paths = sorted(glob.glob(os.path.join(DAILY_DIR, "*.parquet")))
    frames = [f for p in paths if (f := load_one(p)) is not None]
    panel = pl.concat(frames, how="diagonal_relaxed")
    panel = panel.with_columns(pl.col("Date").alias("date")).drop("Date")

    # ---- calendar: only sessions with a real cross-section -----------------
    cal = (panel.group_by("date").agg(n=pl.len()).sort("date"))
    good = cal.filter(pl.col("n") >= CAL_MIN_SYMBOLS)
    dropped_dates = cal.filter(pl.col("n") < CAL_MIN_SYMBOLS)
    panel = panel.filter(pl.col("date").is_in(good["date"].implode()))

    # ---- returns: total-return series, not the split-only close ------------
    panel = panel.sort(["symbol", "date"]).with_columns([
        (pl.col("Adj Close") / pl.col("Adj Close").shift(1).over("symbol") - 1.0)
        .alias("ret1"),
        (pl.col("Raw Close") / pl.col("Raw Close").shift(1).over("symbol") - 1.0)
        .alias("ret1_raw"),
        (pl.col("Raw Open") / pl.col("Raw Close").shift(1).over("symbol") - 1.0)
        .alias("gap1"),
        (pl.col("Raw Close") / pl.col("Raw Open") - 1.0).alias("intraday1"),
        pl.int_range(pl.len()).over("symbol").alias("bar_no"),
    ])
    panel = panel.with_columns([
        pl.col("ret1").clip(-0.25, 0.25).alias("ret1_w"),
        (pl.col("ret1").abs() > 0.25).alias("extreme_move"),
        (pl.col("Raw Volume") <= 0).alias("zero_vol"),
        (pl.col("Adj Factor") != pl.col("Adj Factor").shift(1).over("symbol"))
        .fill_null(False).alias("adj_event"),
    ])

    # ---- per-symbol quality record ----------------------------------------
    q = (panel.group_by("symbol").agg(
        n_bars=pl.len(),
        first=pl.col("date").min(),
        last=pl.col("date").max(),
        n_extreme=pl.col("extreme_move").sum(),
        zero_vol_share=(pl.col("Raw Volume") <= 0).mean(),
        adj_events=pl.col("adj_event").sum(),
        median_price=pl.col("Raw Close").median(),
        median_value_rs=pl.col("value_rs").median(),
        gap_sessions=pl.col("Gap Sessions").sum(),
    ).sort("symbol"))
    q = q.with_columns((pl.col("n_extreme") >= 3).alias("chronic_extremes"))

    # unadjusted corporate actions: |ret| > 35 % with no Adj Factor change and
    # a price ratio close to a simple split/bonus fraction
    ev = panel.filter(
        (pl.col("ret1").abs() > 0.35) & (~pl.col("adj_event"))
    ).with_columns(
        ratio=(1.0 + pl.col("ret1")),
    ).with_columns(
        near_simple=pl.min_horizontal(*[
            ((pl.col("ratio") - f).abs() / f) for f in
            (2.0, 3.0, 4.0, 5.0, 10.0, 0.5, 1 / 3, 0.25, 0.2, 0.1)
        ]) < 0.03
    )

    q.write_csv(os.path.join(HERE, "daily_quality.csv"))
    ev.select(["symbol", "date", "ret1", "ret1_raw", "ratio", "near_simple",
               "Raw Close"]).write_csv(os.path.join(HERE, "daily_unadjusted_events.csv"))
    good.select(["date", "n"]).write_csv(os.path.join(HERE, "daily_calendar.csv"))

    panel.write_parquet(os.path.join(HERE, "daily_panel.parquet"), compression="zstd")

    # ---- scalars -----------------------------------------------------------
    meta = {
        "source": DAILY_DIR,
        "symbols_in_store": len(paths),
        "symbols_kept": int(panel["symbol"].n_unique()),
        "rows": int(panel.height),
        "sessions": int(panel["date"].n_unique()),
        "first_date": str(panel["date"].min()),
        "last_date": str(panel["date"].max()),
        "dropped_thin_dates": int(dropped_dates.height),
        "duplicate_symbol_dates": int(panel.height - panel.select(["symbol", "date"]).unique().height),
        "symbols_with_adj_factor": int((q["adj_events"] > 0).sum()),
        "unadjusted_extreme_events": int(ev.height),
        "unadjusted_extreme_symbols": int(ev["symbol"].n_unique()),
        "unadjusted_near_simple": int(ev["near_simple"].sum()),
        "chronic_extreme_symbols": int(q["chronic_extremes"].sum()),
        "zero_volume_share": float(panel["zero_vol"].mean()),
        "median_price_rs": float(panel["Raw Close"].median()),
        "median_adv_rs_m": float(panel["value_rs"].median() / 1e6),
        "median_bars_per_symbol": float(q["n_bars"].median()),
        "share_price_under_20": float((panel["Raw Close"] <= 20).mean()),
    }

    # per-year width of a tradeable universe
    adv = (panel.sort(["symbol", "date"]).with_columns(
        pl.col("value_rs").rolling_mean(20).over("symbol").alias("adv20"),
        pl.col("date").dt.year().alias("year"),
    ))
    rows = []
    for adv_floor in (5e6, 10e6, 20e6):
        for px in (10.0, 20.0):
            sel = adv.filter((pl.col("adv20") >= adv_floor) &
                             (pl.col("Raw Close") >= px) &
                             (pl.col("bar_no") >= 250))
            g = sel.group_by("year").agg(syms=pl.col("symbol").n_unique()).sort("year")
            for r in g.iter_rows(named=True):
                rows.append({"adv_floor_rs": adv_floor, "min_price": px,
                             "year": int(r["year"]), "symbols": int(r["syms"])})
    pd.DataFrame(rows).to_csv(os.path.join(HERE, "universe_width.csv"), index=False)

    with open(os.path.join(HERE, "daily_quality.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)

    print(json.dumps(meta, indent=2))
    print("\nworst unadjusted-looking events:")
    print(ev.sort(pl.col("ret1").abs(), descending=True)
            .select(["symbol", "date", "ret1", "ret1_raw", "near_simple", "Raw Close"])
            .head(12).to_pandas().to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
