"""Intraday research: entry realism, symbol-day features, and hourly bar tests.

Three separate questions, kept separate:

A. **Entry realism.**  Does the daily open behave like a price you can actually buy?  Compare
   the 09:30 print, the 09:45 close, the session VWAP and the 15:15 close on the same days.

B. **Symbol-day features.**  Overnight gap, first-hour return, last-hour return, VWAP deviation,
   volume profile, realised variance -> next session's returns under three entry conventions.

C. **Hourly bars.**  60-minute bars built from the 15-minute data, one-bar-ahead reversal and
   momentum IC by time of day, with the cost hurdle printed next to the signal.

Outputs: intraday_entry.csv, intraday_ic.csv, intraday_hourly.csv, intraday_meta.json
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
HALF_SPREAD_BPS = 10.0


def main() -> int:
    d = pd.read_parquet(os.path.join(HERE, "intraday_daily.parquet"))
    d["session"] = pd.to_datetime(d["session"])
    d = d.sort_values(["symbol", "session"]).reset_index(drop=True)
    by = d.groupby("symbol", sort=False)

    d["prev_close"] = by["close"].shift(1)
    d["gap"] = d["open_first"] / d["prev_close"] - 1
    d["first15"] = d["c1"] / d["open_first"] - 1
    d["open_to_close"] = d["close"] / d["open_first"] - 1
    d["c1_to_close"] = d["close"] / d["c1"] - 1
    d["vwap_to_close"] = d["close"] / d["vwap"] - 1
    d["range"] = (d["high"] - d["low"]) / d["close"]
    d["close_pos"] = (d["close"] - d["low"]) / (d["high"] - d["low"]).replace(0, np.nan)
    d["rv"] = np.sqrt(d["rv"])
    d["vol_share_1h"] = d["vol_first_hour"] / d["volume"].replace(0, np.nan)
    d["vwap_dev"] = d["close"] / d["vwap"] - 1

    # ---- A. entry realism ---------------------------------------------------
    rows = []
    # one-session-ahead conventions
    for entry, label in (("open_first", "09:30 print"),
                         ("c1", "09:45 close"),
                         ("vwap", "session VWAP")):
        r = d["close"] / d[entry] - 1
        rows.append({"entry": label, "window": "entry -> same-day 15:15 close",
                     "mean_bps": r.mean() * 1e4, "median_bps": r.median() * 1e4,
                     "t": L.summarize(r, lags=0)["t"], "n": int(r.notna().sum())})
    nxt = d.groupby("symbol", sort=False)["close"].shift(-1)
    for entry, label in (("open_first", "09:30 print"),
                         ("c1", "09:45 close"),
                         ("vwap", "session VWAP")):
        r = nxt / d[entry] - 1
        rows.append({"entry": label, "window": "entry -> next-day close",
                     "mean_bps": r.mean() * 1e4, "median_bps": r.median() * 1e4,
                     "t": L.summarize(r, lags=1)["t"], "n": int(r.notna().sum())})
    ent = pd.DataFrame(rows)
    ent.to_csv(os.path.join(HERE, "intraday_entry.csv"), index=False)
    print("entry realism (bps):\n", ent.round(2).to_string(index=False))

    # ---- B. symbol-day features --------------------------------------------
    # Only strictly-forward targets are used.  A target that starts from today's 09:45 close
    # would share the feature window and produce a mechanically inflated IC, so it is excluded.
    nxt = d.groupby("symbol", sort=False)["close"].shift(-1)
    nxt_c1 = d.groupby("symbol", sort=False)["c1"].shift(-1)
    nxt_open = d.groupby("symbol", sort=False)["open_first"].shift(-1)
    d["y_o2c"] = nxt / nxt_open - 1          # next 09:30 -> next 15:15
    d["y_c1o2c"] = nxt / nxt_c1 - 1          # next 09:45 -> next 15:15
    feats = ["gap", "first15", "open_to_close", "range", "close_pos", "rv",
             "vol_share_1h", "vwap_dev"]
    ic_rows, dec_rows = [], []
    for f in feats:
        for y in ("y_o2c", "y_c1o2c"):
            s = d[["session", f, y]].dropna()
            if len(s) < 500:
                continue
            xr = s.groupby("session")[f].rank()
            yr = s.groupby("session")[y].rank()
            xd = xr - xr.groupby(s["session"]).transform("mean")
            yd = yr - yr.groupby(s["session"]).transform("mean")
            num = (xd * yd).groupby(s["session"]).sum()
            den = np.sqrt((xd ** 2).groupby(s["session"]).sum()
                          * (yd ** 2).groupby(s["session"]).sum())
            ic = (num / den.replace(0, np.nan)).dropna()
            st = L.summarize(ic, lags=1)
            ic_rows.append({"feature": f, "target": y, "n_days": len(ic),
                            "ic": st["mean"], "t": st["t"],
                            "mean_target_bps": s[y].mean() * 1e4})
            # decile spread, gross and after one round trip
            s = s.copy()
            s["dec"] = s.groupby("session")[f].transform(
                lambda v: pd.qcut(v.rank(method="first"), 10, labels=False)
                if v.nunique() >= 10 else np.nan)
            g = s.dropna(subset=["dec"]).groupby("dec")[y].mean()
            if len(g) == 10:
                dec_rows.append({"feature": f, "target": y,
                                 "d1_bps": g.iloc[0] * 1e4, "d10_bps": g.iloc[-1] * 1e4,
                                 "spread_bps": (g.iloc[-1] - g.iloc[0]) * 1e4,
                                 "mono_rho": pd.Series(range(10)).corr(
                                     pd.Series(g.to_numpy()), method="spearman")})
    ic = pd.DataFrame(ic_rows)
    ic["q_bh"] = L.bh_fdr(L.t_to_p(ic["t"].to_numpy()))
    ic.to_csv(os.path.join(HERE, "intraday_ic.csv"), index=False)
    dec = pd.DataFrame(dec_rows)
    dec["cost_bps"] = float(L.round_trip_bps(float(d["close"].median()), HALF_SPREAD_BPS))
    dec["spread_net_bps"] = dec["spread_bps"] - dec["cost_bps"]
    dec.to_csv(os.path.join(HERE, "intraday_deciles.csv"), index=False)
    print("\nsymbol-day IC:\n", ic.reindex(ic["ic"].abs().sort_values(ascending=False).index)
          .head(10).round(3).to_string(index=False))
    print("\ndecile spread (top minus bottom, bps):\n",
          dec.sort_values("spread_bps").round(2).to_string(index=False))

    # ---- C. hourly bars -----------------------------------------------------
    b = pd.read_parquet(os.path.join(HERE, "intraday_bars.parquet"),
                        columns=["symbol", "session", "time", "open", "high", "low", "close",
                                 "volume"])
    b["session"] = pd.to_datetime(b["session"])
    b = b.sort_values(["symbol", "time"]).reset_index(drop=True)
    b["slot"] = b.groupby(["symbol", "session"]).cumcount()
    b["hour"] = b["slot"] // 4
    h = b.groupby(["symbol", "session", "hour"]).agg(
        open=("open", "first"), high=("high", "max"), low=("low", "min"),
        close=("close", "last"), volume=("volume", "sum"),
        t0=("time", "min")).reset_index()
    h = h.sort_values(["symbol", "t0"]).reset_index(drop=True)
    h["ret"] = h.groupby("symbol")["close"].pct_change()
    h["nxt"] = h.groupby("symbol")["ret"].shift(-1)
    h["prev"] = h["ret"]
    h["prev2"] = h.groupby("symbol")["ret"].shift(1) + h["ret"]
    h["rng"] = (h["high"] - h["low"]) / h["close"]
    h["cpos"] = (h["close"] - h["low"]) / (h["high"] - h["low"]).replace(0, np.nan)
    h["hod"] = h["t0"].dt.strftime("%H:%M")
    rows = []
    for f in ("prev", "prev2", "rng", "cpos"):
        for hod, g in h.groupby("hod"):
            s = g[[f, "nxt"]].dropna()
            if len(s) < 200:
                continue
            xr = s[f].rank()
            yr = s["nxt"].rank()
            xd = xr - xr.mean()
            yd = yr - yr.mean()
            den = np.sqrt((xd ** 2).sum() * (yd ** 2).sum())
            icv = (xd * yd).sum() / den if den else np.nan
            rows.append({"feature": f, "hour_slot": hod, "n": len(s), "ic": icv,
                         "mean_next_bps": s["nxt"].mean() * 1e4,
                         "sd_next_bps": s["nxt"].std() * 1e4})
    hb = pd.DataFrame(rows)
    hb.to_csv(os.path.join(HERE, "intraday_hourly.csv"), index=False)
    print("\nhourly next-bar stats (bps):\n",
          hb[hb.feature == "prev"].round(2).to_string(index=False))

    meta = {
        "symbol_days": int(len(d)),
        "sessions": int(d["session"].nunique()),
        "symbols": int(d["symbol"].nunique()),
        "entry_realism": ent.round(2).to_dict("records"),
        "mean_abs_hourly_move_bps": float(h["ret"].abs().mean() * 1e4),
        "mean_hourly_range_bps": float(h["rng"].mean() * 1e4),
        "round_trip_cost_bps_at_median_price": float(
            L.round_trip_bps(float(d["close"].median()), HALF_SPREAD_BPS)),
        "median_price": float(d["close"].median()),
        "best_symbol_day_ic": ic.reindex(ic["ic"].abs().sort_values(ascending=False).index)
        .head(3)[["feature", "target", "ic", "t"]].round(4).to_dict("records"),
    }
    L.write_json(os.path.join(HERE, "intraday_meta.json"), meta)
    print("\n" + json.dumps(meta, indent=2)[:1400])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
