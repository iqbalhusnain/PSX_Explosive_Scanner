"""Daily cross-sectional IC, deciles and long-only spreads for every feature.

Statistics per (feature, horizon):

  * Spearman rank IC inside every session, aggregated to a date series (one
    session per date is already the case for daily data);
  * HAC t-stat with lag = horizon, because an h-session forward return
    mechanically overlaps the next h-1 sessions;
  * moving-block bootstrap 95 % CI for the mean IC;
  * decile ladder of the forward return, top-minus-bottom spread and the
    long-only top-decile excess over the equal-weight universe (i.e. the
    market-adjusted long-only return);
  * Benjamini-Hochberg q-values over every cell in the sweep.

Direction is never assumed: a cell earns a direction only if |t| >= 2, and the
long-only number is then reported for that direction.

Outputs
-------
daily_ic.csv        one row per feature x horizon
daily_deciles.csv   one row per feature x horizon x decile
daily_ic_meta.json  sweep metadata
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
HORIZONS = [1, 2, 3, 5, 10, 15, 20, 40, 60]
MIN_N = 50
N_BINS = 10


def group_center(x: np.ndarray, gid: np.ndarray, ng: int) -> np.ndarray:
    cnt = np.bincount(gid, minlength=ng).astype(float)
    cnt[cnt == 0] = np.nan
    mean = np.bincount(gid, weights=x, minlength=ng) / cnt
    return x - mean[gid]


def ic_from_centered(xc: np.ndarray, yc: np.ndarray, gid: np.ndarray, ng: int):
    cnt = np.bincount(gid, minlength=ng)
    num = np.bincount(gid, weights=xc * yc, minlength=ng)
    dx = np.bincount(gid, weights=xc * xc, minlength=ng)
    dy = np.bincount(gid, weights=yc * yc, minlength=ng)
    with np.errstate(invalid="ignore", divide="ignore"):
        ic = num / np.sqrt(dx * dy)
    ok = (cnt >= MIN_N) & np.isfinite(ic)
    return pd.Series(ic[ok], index=np.arange(ng)[ok])


def main() -> int:
    with open(os.path.join(HERE, "feature_list.json"), encoding="utf-8") as fh:
        fl = json.load(fh)
    feats = fl["all_features"]
    panel = L.load_panel(columns=["date", "symbol", "eligible"] + feats +
                                 [f"fwd_ret_{h}" for h in HORIZONS])
    panel = panel[panel["eligible"]].sort_values(["date", "symbol"]).reset_index(drop=True)
    print(f"eligible rows {len(panel):,}  dates {panel.date.nunique():,}  features {len(feats)}")

    gid, uniq = pd.factorize(panel["date"], sort=True)
    ng = len(uniq)
    dates = pd.to_datetime(uniq)

    # within-date ranks, centred: one pass over the frame
    cols = feats + [f"fwd_ret_{h}" for h in HORIZONS]
    ranks = panel.groupby("date", sort=True)[cols].rank(method="average")
    centered = {}
    for c in cols:
        x = ranks[c].to_numpy(dtype=np.float64)
        x = np.where(np.isfinite(x), x, np.nan)
        centered[c] = group_center(x, gid, ng)

    rows, dec_rows = [], []
    for h in HORIZONS:
        y = f"fwd_ret_{h}"
        yc = centered[y]
        for f in feats:
            xc = centered[f]
            ic = ic_from_centered(xc, yc, gid, ng)
            s = L.summarize(ic, lags=h)
            rows.append({
                "feature": f, "horizon": h, "n_dates": s["n"],
                "ic_mean": s["mean"], "ic_median": float(ic.median()) if len(ic) else np.nan,
                "ic_std": s["std"], "icir": s["ir"], "ic_t": s["t"],
                "ic_pct_pos": s["pct_pos"], "ic_ci_lo": s["ci_lo"],
                "ic_ci_hi": s["ci_hi"],
            })

            # decile ladder on raw forward returns
            n_in = panel.groupby("date")["date"].transform("size").to_numpy()
            q = np.clip(np.floor((ranks[f].to_numpy() - 1) / n_in * N_BINS),
                        0, N_BINS - 1)
            yv = panel[y].to_numpy(dtype=np.float64)
            ok = np.isfinite(q) & np.isfinite(yv) & np.isfinite(ranks[f].to_numpy())
            per = pd.DataFrame({"gid": gid[ok], "q": q[ok].astype(int), "y": yv[ok]})
            wide = per.groupby(["gid", "q"])["y"].mean().unstack()
            wide = wide.reindex(columns=range(N_BINS))
            width = wide.notna().sum(axis=1)
            wide = wide[width == N_BINS]
            if wide.empty:
                continue
            uni = per.groupby("gid")["y"].mean()
            for k in range(N_BINS):
                dec_rows.append({"feature": f, "horizon": h, "decile": k,
                                 "mean_pct": float(wide[k].mean()),
                                 "mean_bps": float(wide[k].mean()) * 100.0,
                                 "n_dates": int(wide[k].notna().sum())})
            top = wide[N_BINS - 1] - uni
            bot = wide[0] - uni
            spread = wide[N_BINS - 1] - wide[0]
            for nm, ser in (("top_excess", top), ("bottom_excess", bot),
                            ("spread", spread)):
                ss = L.summarize(ser, lags=h)
                rows[-1].update({f"{nm}_bps": ss["mean"] * 100.0,
                                 f"{nm}_t": ss["t"],
                                 f"{nm}_ci_lo": ss["ci_lo"] * 100.0,
                                 f"{nm}_ci_hi": ss["ci_hi"] * 100.0})

    res = pd.DataFrame(rows)
    res["family"] = res["feature"].map(
        {f: fam for fam, fs in fl["families"].items() for f in fs})
    res["direction"] = np.where(res["ic_t"].abs() >= 2.0,
                                np.where(res["ic_t"] > 0, "long_high", "long_low"),
                                "none")
    res["long_dir_excess_bps"] = np.where(
        res["direction"] == "long_high", res["top_excess_bps"],
        np.where(res["direction"] == "long_low", res["bottom_excess_bps"], np.nan))
    res["long_dir_t"] = np.where(
        res["direction"] == "long_high", res["top_excess_t"],
        np.where(res["direction"] == "long_low", res["bottom_excess_t"], np.nan))
    res["q_bh"] = L.bh_fdr(L.t_to_p(res["ic_t"].to_numpy()))
    res["sig_bh"] = res["q_bh"] < 0.05
    res["abs_ic_t"] = res["ic_t"].abs()
    res = res.sort_values(["horizon", "abs_ic_t"], ascending=[True, False])
    res.to_csv(os.path.join(HERE, "daily_ic.csv"), index=False)
    dec = pd.DataFrame(dec_rows)
    dec.to_csv(os.path.join(HERE, "daily_deciles.csv"), index=False)

    meta = {"rows": int(len(panel)), "dates": int(ng),
            "first": str(dates.min().date()), "last": str(dates.max().date()),
            "features": len(feats), "horizons": HORIZONS,
            "cells": int(len(res)), "direction_cells": int((res.direction != "none").sum()),
            "bh_significant": int(res.sig_bh.sum())}
    L.write_json(os.path.join(HERE, "daily_ic_meta.json"), meta)
    print(json.dumps(meta, indent=2))

    print("\nbest cells by |IC t| at each horizon:")
    for h in HORIZONS:
        best = res[res.horizon == h].iloc[0]
        print(f"  h={h:2d}  {best.feature:20s} IC {best.ic_mean:+.4f} "
              f"t {best.ic_t:+.2f}  long {best.long_dir_excess_bps:+.1f} bps "
              f"(t {best.long_dir_t:+.2f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
