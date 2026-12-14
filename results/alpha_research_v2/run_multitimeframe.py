"""Multi-timeframe interaction tests.

The rule for the whole programme: a signal may only use a *completed* candle of its own
timeframe, and no signal is ever resampled from a faster timeframe.  What this script adds
is the interaction between timeframes:

  * a weekly signal evaluated with a **daily entry** (weekly state known at Friday's close,
    entry at the next daily open),
  * a daily signal **conditioned on** the last completed weekly bar (confirmation filters),
  * a weekly market-timing overlay on a daily book (cash when the weekly index is below its
    30-week average),
  * a cross-timeframe agreement table: does the same economic concept measured at 15
    minutes, 1 day, 1 week and 1 month point the same way?

Outputs
-------
mtf_weekly_on_daily.csv   weekly features -> daily forward returns
mtf_conditional.csv       daily feature IC split by weekly state
mtf_gated_books.csv       base vs weekly-gated books
mtf_agreement.csv         matched concepts across timeframes
mtf_meta.json
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import analysis as A
import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
HALF_SPREAD_BPS = 10.0
WEEKLY_STATE = ["ret_4", "ret_12", "ret_26", "vol_12", "ma_dist_12",
                "ma_dist_26", "donch_52", "dist_high_52", "liq_12", "up_share_12",
                "gap_pct"]
DAILY_FEATURES = ["mom_20", "mom_120", "wick_tail_10", "gap_1_pct", "clv_1",
                  "vol_20", "vol_60", "donch_pos_252", "dist_hi_252", "beta_120"]
DAILY_TARGETS = [5, 20, 60]


def metrics(g: pd.DataFrame, h: int) -> dict:
    coh = g.iloc[::h]
    if coh.empty:
        return {"cohorts": 0}
    return A.metrics_from(coh, h, lags=h)


def main() -> int:
    # ------------------------------------------------------------------ load
    dcols = (["date", "symbol", "sector", "eligible", "Raw Close", "adv20_rs_m",
              "entry_unbuyable", "adj_close"] + DAILY_FEATURES
             + [f"fwd_ret_{h}" for h in DAILY_TARGETS] + ["fwd_ret_1"])
    d = pd.read_parquet(os.path.join(HERE, "daily_research.parquet"),
                        columns=list(dict.fromkeys(dcols)))
    d["date"] = pd.to_datetime(d["date"])
    d = d[d["eligible"]].sort_values(["date", "symbol"]).reset_index(drop=True)
    d["cost_bps"] = A.cost_bps_map(d["Raw Close"], HALF_SPREAD_BPS).astype(float)
    print(f"eligible daily rows {len(d):,}  dates {d.date.nunique():,}")

    w = pd.read_parquet(os.path.join(HERE, "weekly_panel.parquet"),
                        columns=["symbol", "week", "eligible"] + WEEKLY_STATE)
    w["week"] = pd.to_datetime(w["week"])
    w = w.sort_values(["symbol", "week"])
    w["usable"] = w["week"] + pd.Timedelta(days=7)   # bar is complete at week end
    ren = {c: f"w_{c}" for c in WEEKLY_STATE}
    w = w.rename(columns=ren)
    d = pd.merge_asof(d.sort_values(["date", "symbol"]),
                      w.sort_values(["usable", "symbol"]),
                      left_on="date", right_on="usable", by="symbol",
                      direction="backward", allow_exact_matches=False)
    print(f"weekly state attached: {d['w_ma_dist_26'].notna().mean():.1%} of rows")

    # weekly market timing state (from the equal-weight daily index)
    mk = pd.read_parquet(os.path.join(HERE, "daily_market.parquet"),
                         columns=["date", "ew_index"])
    mk["date"] = pd.to_datetime(mk["date"])
    mk = mk.sort_values("date")
    mk["week"] = (mk["date"] - pd.to_timedelta(mk["date"].dt.dayofweek, unit="D"))
    wk = mk.groupby("week").agg(ew_close=("ew_index", "last")).reset_index()
    wk["usable"] = wk["week"] + pd.Timedelta(days=7)
    wk["wm_above_30"] = (wk["ew_close"] > wk["ew_close"].rolling(30).mean()).astype(float)
    wk["wm_ret_12"] = wk["ew_close"] / wk["ew_close"].shift(12) - 1.0
    wk.loc[:29, ["wm_above_30", "wm_ret_12"]] = np.nan
    d = pd.merge_asof(d.sort_values("date"),
                      wk.sort_values("usable")[["usable", "wm_above_30", "wm_ret_12"]],
                      left_on="date", right_on="usable", direction="backward",
                      allow_exact_matches=False)
    print(f"weekly market state attached: {d['wm_above_30'].notna().mean():.1%}")

    # ------------------------------------------------------ 1. weekly -> daily
    rows = []
    for f in WEEKLY_STATE:
        for h in DAILY_TARGETS:
            s = L.rank_ic_series(d, f"w_{f}", f"fwd_ret_{h}", min_n=25)
            st = L.summarize(s, lags=h)
            rows.append({"feature": f, "horizon": h, "ic": st["mean"], "t": st["t"],
                         "dates": st["n"], "ci_lo": st["ci_lo"], "ci_hi": st["ci_hi"]})
    wo = pd.DataFrame(rows)
    from scipy import stats
    ok = wo["t"].notna()
    wo.loc[ok, "p"] = 2 * stats.norm.sf(np.abs(wo.loc[ok, "t"].astype(float)))
    wo.loc[ok, "q_bh"] = L.bh_fdr(wo.loc[ok, "p"])
    wo.to_csv(os.path.join(HERE, "mtf_weekly_on_daily.csv"), index=False)
    print("\nweekly feature -> daily 5-session return (top 10 by |t|):")
    print(wo[wo.horizon == 5].reindex(
        wo[wo.horizon == 5]["t"].abs().sort_values(ascending=False).index)
        .head(10)[["feature", "ic", "t", "q_bh"]].round(3).to_string(index=False))

    # -------------------------------------- 2. daily IC by weekly confirmation
    cond_rows = []
    d["w_state"] = np.where(d["w_ma_dist_26"] > 0, "weekly_up",
                            np.where(d["w_ma_dist_26"] < 0, "weekly_dn", "missing"))
    for f in DAILY_FEATURES:
        for h in (5, 20, 60):
            s_all = L.rank_ic_series(d, f, f"fwd_ret_{h}", min_n=25)
            s_up = L.rank_ic_series(d[d.w_state == "weekly_up"], f, f"fwd_ret_{h}", min_n=25)
            s_dn = L.rank_ic_series(d[d.w_state == "weekly_dn"], f, f"fwd_ret_{h}", min_n=25)
            for label, s in (("all", s_all), ("weekly_up", s_up), ("weekly_dn", s_dn)):
                st = L.summarize(s, lags=h)
                cond_rows.append({"feature": f, "horizon": h, "state": label,
                                  "ic": st["mean"], "t": st["t"], "dates": st["n"]})
    cond = pd.DataFrame(cond_rows)
    cond.to_csv(os.path.join(HERE, "mtf_conditional.csv"), index=False)
    print("\ndaily IC split by weekly uptrend (h=20):")
    print(cond[cond.horizon == 20].pivot(index="feature", columns="state",
                                         values="ic").round(3).to_string())

    # ------------------------------------------------------ 3. gated books
    specs = [
        # name, score expression, ascending rank, sign, h, n, gate
        ("donch_60", "donch_pos_252", 1, 60, 10, "weekly_up"),
        ("mom_120_60", "mom_120", 1, 60, 10, "weekly_up"),
        ("lowvol_60", "vol_20", -1, 60, 10, None),
        ("wick_rev_60", "wick_tail_10", -1, 60, 10, "weekly_dn"),
        ("donch_20", "donch_pos_252", 1, 20, 10, "weekly_up"),
    ]
    gate_rows = []
    for name, score, sign, h, n, gate in specs:
        d["_score"] = sign * d[score]
        base = A.daily_books(d, "_score", h, n)
        gm = metrics(base, h)
        gate_rows.append({"book": name, "variant": "base", "h": h, "n": n,
                          "exposure": 1.0, **gm})
        if gate:
            d["_gated"] = np.where(d["w_state"] == gate, d["_score"], np.nan)
            gb = A.daily_books(d, "_gated", h, n)
            gm2 = metrics(gb, h)
            gate_rows.append({"book": name, "variant": f"name:{gate}", "h": h, "n": n,
                              "exposure": float(gb["n"].mean() / max(base["n"].mean(), 1e-9)),
                              **gm2})
        # weekly market timing overlay
        g = base.copy()
        off = d.drop_duplicates("date").set_index("date")["wm_above_30"]
        g["on"] = g.index.map(off).astype(float).fillna(1.0)
        for c in ("gross_pct", "cost_pct", "net_pct", "excess_pct", "excess_advw_pct"):
            g[c] = g[c] * g["on"]
        g["exposure"] = g["on"]
        gm3 = metrics(g, h)
        gate_rows.append({"book": name, "variant": "timing:week30", "h": h, "n": n,
                          "exposure": float(g["on"].mean()), **gm3})
    gb = pd.DataFrame(gate_rows)
    gb.to_csv(os.path.join(HERE, "mtf_gated_books.csv"), index=False)
    print("\nbase vs weekly-gated books:")
    print(gb[["book", "variant", "h", "exposure", "net_bps", "excess_advw_bps",
              "excess_advw_t", "ann_return_pct", "sharpe", "max_dd_pct"]]
          .round(2).to_string(index=False))

    # -------------------------------------------- 4. cross-timeframe agreement
    # within-date rank correlation between the daily and weekly construction of a concept
    pairs = [("reversal", "mom_20", "w_ret_4"),
             ("momentum", "mom_120", "w_ret_26"),
             ("volatility", "vol_20", "w_vol_12"),
             ("trend", "donch_pos_252", "w_donch_52"),
             ("overhang", "wick_tail_10", "w_range_pct"),
             ("gap", "gap_1_pct", "w_gap_pct")]
    agree = []
    for concept, dc, wc in pairs:
        if wc not in d.columns:
            continue
        sub = d[["date", dc, wc]].dropna()
        ra = sub.groupby("date")[dc].rank()
        rb = sub.groupby("date")[wc].rank()
        ra = ra - ra.groupby(sub["date"]).transform("mean")
        rb = rb - rb.groupby(sub["date"]).transform("mean")
        num = (ra * rb).groupby(sub["date"]).sum()
        den = np.sqrt((ra ** 2).groupby(sub["date"]).sum()
                      * (rb ** 2).groupby(sub["date"]).sum())
        xs = float((num / den.replace(0, np.nan)).mean())
        agree.append({"concept": concept, "daily_feature": dc,
                      "weekly_feature": wc.replace("w_", ""),
                      "xs_rank_corr": xs, "rows": int(len(sub))})
    ag = pd.DataFrame(agree)
    ag.to_csv(os.path.join(HERE, "mtf_agreement.csv"), index=False)
    print("\ncross-timeframe agreement (within-date rank correlation):")
    print(ag.round(3).to_string(index=False))

    # ---------------------------------------------------------------- meta
    L.write_json(os.path.join(HERE, "mtf_meta.json"), {
        "daily_rows": int(len(d)),
        "weekly_features": WEEKLY_STATE,
        "daily_features": DAILY_FEATURES,
        "daily_targets": DAILY_TARGETS,
        "weekly_on_daily_cells": int(len(wo)),
        "weekly_on_daily_bh": int((wo["q_bh"] < 0.05).sum()),
        "gated_books": int(len(gb)),
        "agreement_pairs": int(len(ag)),
        "rule": "weekly state uses only weeks whose Monday+7 <= signal date; "
                "daily targets enter at the next daily open",
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
