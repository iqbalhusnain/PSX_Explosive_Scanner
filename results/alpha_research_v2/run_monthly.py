"""Monthly signal tests: IC, decile ladders and top-N books.

Signal at the close of month *t*, entry at the open of month *t+1*, exit at the close of
month *t+h*.  Everything here is computed from the monthly panel only.

Book convention: top-10 names re-formed every month, held *h* months, compounded on
non-overlapping cohorts (every h-th month).  Costs: one round trip per name at formation,
from ``costs.py`` at 10 bps half-spread.  Excess is measured against the equal-weight and
ADV-weighted eligible universe *net of the same cost* (i.e. the benchmark is buy-and-hold
with no cost, which biases the comparison in the benchmark's favour).

Outputs
-------
monthly_ic.csv        feature x horizon: IC, HAC t, BH q, decile rho
monthly_books.csv     feature x horizon x size: gross/net/excess, ann, Sharpe, maxDD
monthly_equity.csv    cohort equity of the a-priori best book per horizon
monthly_meta.json
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import analysis as A
import v2lib as L

from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
HORIZONS = [1, 2, 3, 6, 12]
SIZES = [10, 20]
HALF_SPREAD_BPS = 10.0
# a-priori economic direction of each feature, fixed before looking at monthly results
APRIORI = {
    "ret_1": -1, "ret_2": -1, "ret_3": -1,          # short-horizon reversal
    "ret_6": +1, "ret_12": +1, "ret_24": +1,         # medium momentum
    "vol_3": -1, "vol_6": -1, "vol_12": -1,          # low volatility
    "ma_dist_3": +1, "ma_dist_6": +1, "ma_dist_12": +1,
    "range_pct": -1, "close_pos": +1,
    "donch_12": +1, "dist_high_12": -1,
    "liq_3": +1, "up_share_6": +1, "accel": -1,
}


def monthly_book(m: pd.DataFrame, score: str, h: int, top_n: int,
                 sign: int = 1) -> pd.DataFrame:
    y = f"fwd_ret_{h}"
    d = m.dropna(subset=[score, y]).copy()
    d["_sc"] = sign * d[score]
    d = d[~d["entry_unbuyable"].fillna(False).astype(bool)]
    d = d.assign(_rk=d.groupby("month")["_sc"].rank(ascending=False, method="first"))
    bk = d[d["_rk"] <= top_n]
    g = bk.groupby("month").agg(n=("symbol", "size"), gross_pct=(y, "mean"),
                                cost_bps=("cost_bps", "mean"),
                                adv_m=("adv_m", "median"))
    g = g[g["n"] >= max(4, top_n // 3)]
    w = d["adv_m"].clip(lower=1e-9)
    d = d.assign(_wy=d[y] * w, _w=w)
    u = d.groupby("month").agg(uni_pct=(y, "mean"), _wy=("_wy", "sum"),
                               _w=("_w", "sum"))
    u["uni_advw_pct"] = u["_wy"] / u["_w"]
    g = g.join(u[["uni_pct", "uni_advw_pct"]], how="left")
    g["cost_pct"] = g["cost_bps"] / 100.0
    g["net_pct"] = g["gross_pct"] - g["cost_pct"]
    g["excess_pct"] = g["net_pct"] - g["uni_pct"]
    g["excess_advw_pct"] = g["net_pct"] - g["uni_advw_pct"]
    return g


def metrics(cohorts: pd.DataFrame, h: int) -> dict:
    if cohorts.empty:
        return {"cohorts": 0}
    net = cohorts["net_pct"].to_numpy() / 100.0
    n = len(net)
    years = n * h / 12.0
    total = float(np.prod(1.0 + net) - 1.0)
    ann = (1.0 + total) ** (1.0 / max(years, 1e-9)) - 1.0 if years > 0 else np.nan
    eq = np.cumprod(1.0 + net)
    dd = float((eq / np.maximum.accumulate(eq) - 1.0).min())
    ex = cohorts["excess_advw_pct"]
    return {
        "cohorts": int(n), "years": round(years, 2),
        "gross_bps": float(cohorts["gross_pct"].mean() * 100.0),
        "cost_bps": float(cohorts["cost_bps"].mean()),
        "net_bps": float(cohorts["net_pct"].mean() * 100.0),
        "excess_ew_bps": float(cohorts["excess_pct"].mean() * 100.0),
        "excess_advw_bps": float(ex.mean() * 100.0),
        "excess_advw_t": L.summarize(ex, lags=h)["t"],
        "ann_pct": float(ann * 100.0),
        "sharpe": float(np.mean(net) / np.std(net, ddof=1) * np.sqrt(12.0 / h))
        if np.std(net, ddof=1) > 0 else np.nan,
        "max_dd_pct": dd * 100.0,
        "hit": float((net > 0).mean()),
        "avg_positions": float(cohorts["n"].mean()),
        "turnover_per_year": round(12.0 / h, 1),
    }


def main() -> int:
    m = pd.read_parquet(os.path.join(HERE, "monthly_panel.parquet"))
    m["month"] = pd.to_datetime(m["month"])
    m["date"] = m["month"]
    m = m[m["eligible"]].sort_values(["month", "symbol"]).reset_index(drop=True).copy()
    m["cost_bps"] = A.cost_bps_map(m["raw_close"], HALF_SPREAD_BPS).astype(float)
    fl = json.load(open(os.path.join(HERE, "monthly_feature_list.json"), encoding="utf-8"))
    feats = fl["features"]
    print(f"eligible rows {len(m):,}  months {m.month.nunique()}  "
          f"symbols {m.symbol.nunique()}")

    # ---- IC --------------------------------------------------------------
    ic_rows = []
    for f in feats:
        for h in HORIZONS:
            y = f"fwd_ret_{h}"
            s = L.rank_ic_series(m, f, y, min_n=25)
            st = L.summarize(s, lags=h)
            dec, spreads = L.decile_table(m, f, y, n_bins=10, min_n=25)
            rho = np.nan
            if len(dec) >= 8:
                rho = float(pd.Series(range(len(dec))).corr(
                    pd.Series(dec["mean"].to_numpy()), method="spearman"))
            ic_rows.append({"feature": f, "horizon": h, "ic_mean": st["mean"],
                            "ic_t": st["t"], "dates": st["n"],
                            "ci_lo": st["ci_lo"], "ci_hi": st["ci_hi"],
                            "decile_rho": rho, "apriori_sign": APRIORI.get(f, 0)})
    ic = pd.DataFrame(ic_rows)
    ok = ic["ic_t"].notna()
    ic.loc[ok, "p"] = 2 * stats.norm.sf(np.abs(ic.loc[ok, "ic_t"].astype(float)))
    ic.loc[ok, "q_bh"] = L.bh_fdr(ic.loc[ok, "p"])
    ic["sig2"] = ic["ic_t"].abs() >= 2
    ic["sig_bh"] = ic["q_bh"] < 0.05
    ic.to_csv(os.path.join(HERE, "monthly_ic.csv"), index=False)

    # ---- books -----------------------------------------------------------
    rows, eq_rows = [], []
    for f in feats:
        sign = APRIORI.get(f, 1)
        for h in HORIZONS:
            for n in SIZES:
                g = monthly_book(m, f, h, n, sign)
                if g.empty:
                    continue
                mt = metrics(g.iloc[::h], h)
                mt["excess_advw_t_cohort"] = mt.get("excess_advw_t", np.nan)
                mt["excess_advw_t"] = L.summarize(g["excess_advw_pct"], lags=h)["t"]
                mt["excess_ew_t"] = L.summarize(g["excess_pct"], lags=h)["t"]
                rows.append({"feature": f, "sign": sign, "horizon": h, "top_n": n, **mt})
                if n == 10:
                    cum = np.cumprod(1 + g.iloc[::h]["net_pct"].to_numpy() / 100.0)
                    for dt, v in zip(g.iloc[::h].index, cum):
                        eq_rows.append({"feature": f, "horizon": h, "month": dt,
                                        "equity": v})
    books = pd.DataFrame(rows)
    books.to_csv(os.path.join(HERE, "monthly_books.csv"), index=False)
    pd.DataFrame(eq_rows).to_csv(os.path.join(HERE, "monthly_equity.csv"), index=False)

    # ---- summary ---------------------------------------------------------
    top = ic.reindex(ic["ic_mean"].abs().sort_values(ascending=False).index).head(15)
    print("\nstrongest monthly IC cells:")
    print(top[["feature", "horizon", "ic_mean", "ic_t", "decile_rho", "q_bh"]]
          .round(3).to_string(index=False))
    print(f"\nIC cells {len(ic)}  |t|>=2 {int(ic.sig2.sum())}  BH-sig {int(ic.sig_bh.sum())}")
    bb = books.sort_values("excess_advw_bps", ascending=False).head(15)
    print("\nbest monthly books by ADV-weighted excess:")
    print(bb[["feature", "horizon", "top_n", "net_bps", "excess_advw_bps",
              "excess_advw_t", "ann_pct", "sharpe", "max_dd_pct"]]
          .round(2).to_string(index=False))
    print(f"\nbooks net>0: {int((books.net_bps > 0).sum())}/{len(books)}  "
          f"excess>0: {int((books.excess_advw_bps > 0).sum())}/{len(books)}")

    L.write_json(os.path.join(HERE, "monthly_meta.json"), {
        "rows": int(len(m)), "months": int(m.month.nunique()),
        "symbols": int(m.symbol.nunique()),
        "features": feats, "horizons": HORIZONS, "sizes": SIZES,
        "half_spread_bps": HALF_SPREAD_BPS,
        "ic_cells": int(len(ic)), "ic_sig2": int(ic.sig2.sum()),
        "ic_bh": int(ic.sig_bh.sum()),
        "books": int(len(books)),
        "books_net_pos": int((books.net_bps > 0).sum()),
        "books_excess_pos": int((books.excess_advw_bps > 0).sum()),
        "apriori": APRIORI,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
