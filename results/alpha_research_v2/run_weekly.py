"""Weekly-only research: rank IC, deciles, long books, sign stability.

No daily feature is used and no daily signal is resampled.  Every score is computed from the
weekly OHLCV series produced by ``build_weekly.py``; every target is a forward weekly return
entered at the next week's open.

Outputs
-------
weekly_ic.csv        feature x horizon: IC, HAC t (lag h), BH q, first/second-half IC
weekly_deciles.csv   decile mean forward return and excess, per feature x horizon
weekly_books.csv     top-n long books, cost, net, excess, split-sample stability
weekly_equity.csv    cohort equity curves for the books that clear a net-positive screen
weekly_meta.json
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import v2lib as L
import analysis as A

HERE = os.path.dirname(os.path.abspath(__file__))
HORIZONS = [1, 2, 4, 8, 12]
SIZES = [10, 20]
HALF_SPREAD_BPS = 10.0


def rank_ic(df: pd.DataFrame, x: str, y: str, key: str = "week") -> pd.Series:
    s = df[[key, x, y]].dropna()
    if s.empty:
        return pd.Series(dtype=float)
    xr = s.groupby(key)[x].rank()
    yr = s.groupby(key)[y].rank()
    xd = xr - xr.groupby(s[key]).transform("mean")
    yd = yr - yr.groupby(s[key]).transform("mean")
    num = (xd * yd).groupby(s[key]).sum()
    den = np.sqrt((xd ** 2).groupby(s[key]).sum() * (yd ** 2).groupby(s[key]).sum())
    return (num / den.replace(0, np.nan)).dropna()


def main() -> int:
    w = pd.read_parquet(os.path.join(HERE, "weekly_panel.parquet"))
    w["week"] = pd.to_datetime(w["week"])
    meta = json.load(open(os.path.join(HERE, "weekly_feature_list.json"), encoding="utf-8"))
    feats = meta["features"]
    e = w[w["eligible"]].copy()
    e["cost_bps"] = A.cost_bps_map(e["raw_close"], HALF_SPREAD_BPS)
    e["adv_rs_m"] = e["value_rs"] / 5.0 / 1e6
    weeks = np.array(sorted(e["week"].unique()))
    split = weeks[int(len(weeks) * 0.6)]
    print(f"eligible {len(e):,} rows, {len(weeks)} weeks, split at {pd.Timestamp(split).date()}")

    # ---- IC -----------------------------------------------------------------
    rows = []
    for f in feats:
        for h in HORIZONS:
            y = f"fwd_ret_{h}"
            ic = rank_ic(e, f, y)
            if len(ic) < 20:
                continue
            st = L.summarize(ic, lags=h)
            ic1 = rank_ic(e[e["week"] < split], f, y)
            ic2 = rank_ic(e[e["week"] >= split], f, y)
            rows.append({"feature": f, "horizon": h, "n_weeks": len(ic),
                         "ic": st["mean"], "t": st["t"],
                         "ic_first60": ic1.mean() if len(ic1) else np.nan,
                         "ic_last40": ic2.mean() if len(ic2) else np.nan,
                         "sign_agree": np.sign(ic1.mean()) == np.sign(ic2.mean())
                         if len(ic1) and len(ic2) else False})
    ic = pd.DataFrame(rows)
    ic["q_bh"] = L.bh_fdr(L.t_to_p(ic["t"].to_numpy()))
    ic.to_csv(os.path.join(HERE, "weekly_ic.csv"), index=False)
    print(f"IC cells {len(ic)}; |t|>=2 {int((ic['t'].abs()>=2).sum())}; "
          f"BH<0.05 {int((ic['q_bh']<0.05).sum())}; sign-agree {ic['sign_agree'].mean():.0%}")

    # ---- deciles ------------------------------------------------------------
    dec = []
    for f in feats:
        for h in HORIZONS:
            y = f"fwd_ret_{h}"
            d = e[["week", f, y]].dropna()
            if d.empty:
                continue
            d["dec"] = d.groupby("week")[f].transform(
                lambda s: pd.qcut(s.rank(method="first"), 10, labels=False)
                if s.nunique() >= 10 else np.nan)
            g = d.dropna(subset=["dec"]).groupby("dec")[y].agg(["mean", "size"])
            base = d[y].mean()
            for k, r in g.iterrows():
                dec.append({"feature": f, "horizon": h, "decile": int(k) + 1,
                            "mean_pct": r["mean"], "n": int(r["size"]),
                            "excess_pct": r["mean"] - base})
    pd.DataFrame(dec).to_csv(os.path.join(HERE, "weekly_deciles.csv"), index=False)

    # ---- long books ---------------------------------------------------------
    books, equity = [], []
    for f in feats:
        for h in HORIZONS:
            y = f"fwd_ret_{h}"
            for n in SIZES:
                for side, tag in ((1, "top"), (-1, "bot")):
                    d = e[["week", "symbol", f, y, "cost_bps", "entry_unbuyable",
                           "adv_rs_m"]].dropna(subset=[f, y])
                    d = d[~d["entry_unbuyable"].astype(bool)]
                    if d.empty:
                        continue
                    d["rk"] = d.groupby("week")[f].rank(ascending=(side < 0), method="first")
                    b = d[d["rk"] <= n]
                    per = b.groupby("week").agg(n=("symbol", "size"), gross=(y, "mean"),
                                                cost=("cost_bps", "mean"))
                    dw = d.assign(_wy=d[y] * d["adv_rs_m"])
                    uni = dw.groupby("week").agg(uni=(y, "mean"), _w=("adv_rs_m", "sum"),
                                                _wy=("_wy", "sum"))
                    uni["advw"] = uni["_wy"] / uni["_w"].replace(0, np.nan)
                    per = per.join(uni[["uni", "advw"]])
                    per = per[per["n"] >= 5]
                    if len(per) < 20:
                        continue
                    per["net"] = per["gross"] - per["cost"] / 100
                    per["ex_uni"] = per["net"] - per["uni"]
                    per["ex_advw"] = per["net"] - per["advw"]
                    coh = per.iloc[::h]
                    ann = (1 + coh["net"].mean() / 100) ** (52 / h) - 1
                    books.append({
                        "feature": f, "horizon": h, "size": n, "side": tag,
                        "weeks": len(per), "cohorts": len(coh),
                        "gross_bps": per["gross"].mean() * 100,
                        "cost_bps": per["cost"].mean(),
                        "net_bps": per["net"].mean() * 100,
                        "cohort_net_bps": coh["net"].mean() * 100,
                        "ex_uni_bps": per["ex_uni"].mean() * 100,
                        "ex_advw_bps": per["ex_advw"].mean() * 100,
                        "ex_advw_t": L.summarize(per["ex_advw"], lags=h)["t"],
                        "ex_advw_t_lag0": L.summarize(coh["ex_advw"], lags=0)["t"],
                        "ann_pct": ann * 100,
                        "hit": float((coh["net"] > 0).mean()),
                        "first60_net_bps": per[per.index < split]["net"].mean() * 100,
                        "last40_net_bps": per[per.index >= split]["net"].mean() * 100,
                    })
                    if len(coh) >= 12:
                        eq = (1 + coh["net"] / 100).cumprod()
                        for dt, v in eq.items():
                            equity.append({"feature": f, "horizon": h, "size": n,
                                           "side": tag, "week": dt, "equity": v})
    bk = pd.DataFrame(books)
    bk.to_csv(os.path.join(HERE, "weekly_books.csv"), index=False)
    pd.DataFrame(equity).to_csv(os.path.join(HERE, "weekly_equity.csv"), index=False)

    good = bk[(bk["net_bps"] > 0) & (bk["ex_advw_bps"] > 0) &
              (bk["first60_net_bps"] > 0) & (bk["last40_net_bps"] > 0)]
    out = {
        "cells": int(len(ic)),
        "cells_t_ge_2": int((ic["t"].abs() >= 2).sum()),
        "cells_bh_5pct": int((ic["q_bh"] < 0.05).sum()),
        "sign_agreement_share": float(ic["sign_agree"].mean()),
        "best_ic_cells": ic.reindex(ic["ic"].abs().sort_values(ascending=False).index)
        .head(8)[["feature", "horizon", "ic", "t", "q_bh", "ic_first60", "ic_last40"]]
        .round(4).to_dict("records"),
        "books": int(len(bk)),
        "books_net_and_excess_positive": int(((bk["net_bps"] > 0) &
                                              (bk["ex_advw_bps"] > 0)).sum()),
        "books_stable_both_halves": int(len(good)),
        "best_books": good.sort_values("ex_advw_bps", ascending=False).head(10)[
            ["feature", "horizon", "size", "side", "net_bps", "ex_advw_bps",
             "ex_advw_t", "ann_pct", "first60_net_bps", "last40_net_bps"]
        ].round(2).to_dict("records"),
    }
    L.write_json(os.path.join(HERE, "weekly_meta.json"), out)
    print(json.dumps(out, indent=2)[:2500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
