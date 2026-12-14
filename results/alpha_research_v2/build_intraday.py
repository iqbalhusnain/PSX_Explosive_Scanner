"""Intraday panel: 15-minute bars collapsed to one row per symbol-day, plus bar-level features.

Why collapse: the questions V2 can actually answer with 13 months of 15-minute data are about
*execution*, not about a new alpha.  Sharing one row per symbol-day lets the intraday store be
joined to the daily panel and compared on identical days.

Only symbols with a dense grid are kept (>= 200 sessions and >= 60 % of sessions with 22-26
bars), because a symbol with 6 bars a day cannot be entered at "the first 15-minute close" in any
meaningful sense.

Session definition: bars stamped 09:30 .. 15:15 inclusive (24 bars).  09:15 pre-open bars and
15:30+ bars are dropped; short sessions are kept and flagged.

Outputs
-------
intraday_daily.parquet   one row per (symbol, session)
intraday_bars.parquet    the 15-minute bars of the kept symbols (long format)
intraday_quality.json
"""
from __future__ import annotations

import glob
import json
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = r"<INTRADAY_DATA_DIR>"
MIN_SESSIONS = 200
MIN_DENSE_SHARE = 0.60


def load_symbol(path: str) -> pd.DataFrame:
    t = pq.read_table(path).to_pandas().reset_index()
    t = t.rename(columns={"index": "time"})
    t["time"] = pd.to_datetime(t["time"])
    t["symbol"] = os.path.basename(path)[:-8]
    return t


def main() -> int:
    files = sorted(glob.glob(os.path.join(SRC, "*.parquet")))
    keep = pd.read_csv(os.path.join(HERE, "intraday_completeness.csv"))
    keep = keep[(keep["sessions"] >= MIN_SESSIONS) & (keep["share22_26"] >= MIN_DENSE_SHARE)]
    symbols = set(keep["symbol"])
    print(f"candidate symbols {len(symbols)}")

    bars_all, days_all, dropped = [], [], 0
    for f in files:
        sym = os.path.basename(f)[:-8]
        if sym not in symbols:
            continue
        t = load_symbol(f)
        hm = t["time"].dt.strftime("%H:%M")
        t = t[(hm >= "09:30") & (hm <= "15:15")].copy()
        t["session"] = t["time"].dt.date
        t["minute"] = t["time"].dt.hour * 60 + t["time"].dt.minute
        t = t[t["close"] > 0]
        if t.empty:
            dropped += 1
            continue
        g = t.groupby("session", sort=True)
        d = pd.DataFrame({
            "open_first": g["open"].first(),
            "c1": g["close"].first(),
            "high": g["high"].max(),
            "low": g["low"].min(),
            "close": g["close"].last(),
            "volume": g["volume"].sum(),
            "bars": g["close"].size(),
            "first_min": g["minute"].min(),
            "last_min": g["minute"].max(),
        }).reset_index()
        # VWAP over the day using typical price, and volume in the first hour
        t["tp"] = (t["high"] + t["low"] + t["close"]) / 3.0
        t["pv"] = t["tp"] * t["volume"]
        vw = t.groupby("session").agg(pv=("pv", "sum"), vol=("volume", "sum"))
        vw["vwap"] = vw["pv"] / vw["vol"].replace(0, np.nan)
        d = d.merge(vw[["vwap"]], left_on="session", right_index=True)
        v1 = t[t["minute"] <= 10 * 60].groupby("session")["volume"].sum()
        d = d.merge(v1.rename("vol_first_hour"), left_on="session", right_index=True)
        # realised variance from 15-minute log returns
        t["lr"] = np.log(t["close"]).groupby(t["session"]).diff()
        rv = t.groupby("session")["lr"].apply(lambda s: float((s.dropna() ** 2).sum()))
        d = d.merge(rv.rename("rv"), left_on="session", right_index=True)
        d["symbol"] = sym
        days_all.append(d)
        bars_all.append(t[["symbol", "time", "session", "open", "high", "low", "close",
                           "volume"]])
        if len(days_all) % 25 == 0:
            print(f"  {len(days_all)} symbols, {sum(len(x) for x in days_all):,} days")

    dd = pd.concat(days_all, ignore_index=True)
    dd["session"] = pd.to_datetime(dd["session"])
    dd = dd.sort_values(["symbol", "session"]).reset_index(drop=True)
    dd.to_parquet(os.path.join(HERE, "intraday_daily.parquet"), compression="zstd")

    bb = pd.concat(bars_all, ignore_index=True)
    bb.to_parquet(os.path.join(HERE, "intraday_bars.parquet"), compression="zstd")

    per = dd.groupby("session").size()
    q = {
        "symbols": int(dd["symbol"].nunique()),
        "sessions": int(dd["session"].nunique()),
        "symbol_days": int(len(dd)),
        "bars": int(len(bb)),
        "first_session": str(dd["session"].min().date()),
        "last_session": str(dd["session"].max().date()),
        "names_per_session_median": float(per.median()),
        "names_per_session_min": int(per.min()),
        "full_24bar_share": float((dd["bars"] == 24).mean()),
        "median_bars": float(dd["bars"].median()),
        "share_first_bar_0930": float((dd["first_min"] == 570).mean()),
        "share_last_bar_1515": float((dd["last_min"] == 915).mean()),
        "dropped_symbols": int(dropped),
        "volume_first_hour_share": float(
            (dd["vol_first_hour"] / dd["volume"].replace(0, np.nan)).median()),
    }
    with open(os.path.join(HERE, "intraday_quality.json"), "w", encoding="utf-8") as fh:
        json.dump(q, fh, indent=2)
    print(json.dumps(q, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
