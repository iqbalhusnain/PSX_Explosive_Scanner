"""Phase 2: slow-trend signal research and factor decomposition.

No indicator sweep: only the pre-specified slow-trend/control variables are
tested.  All results use completed candles, next-open entry and 60-session
forward total returns, with HAC inference on overlapping IC series.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm

import v3lib as L

PANEL = L.RESULTS / "v3_panel.parquet"
FACTORS = L.RESULTS / "v3_factors.parquet"

FEATURES = {
    "donch_pos_126": 1.0,
    "donch_pos_189": 1.0,
    "donch_pos_252": 1.0,
    "dist_hi_252": 1.0,
    "dist_lo_252": -1.0,
    "trend_r2_252": 1.0,
    "eff_252": 1.0,
    "vol_20": -1.0,
    "resid_mom_60": 1.0,
    "resid_mom_252": 1.0,
    "rel_sec_60": 1.0,
    "sec_rel_252": 1.0,
    "vol_z_20": -1.0,
    "adv20_rs_m": 1.0,
    "wick_tail_10": -1.0,
}

LABELS = {
    "donch_pos_126": "Donchian position 126",
    "donch_pos_189": "Donchian position 189",
    "donch_pos_252": "Donchian position 252",
    "dist_hi_252": "Distance from 52-week high",
    "dist_lo_252": "Distance from 52-week low",
    "trend_r2_252": "Long-term trend strength (R2)",
    "eff_252": "252-day trend efficiency",
    "vol_20": "Low realised volatility",
    "resid_mom_60": "Residual momentum 60",
    "resid_mom_252": "Residual momentum 252",
    "rel_sec_60": "Sector-relative strength 60",
    "sec_rel_252": "Sector-relative strength 252",
    "vol_z_20": "Low volume surprise",
    "adv20_rs_m": "Liquidity (ADV)",
    "wick_tail_10": "Low upper-wick overhang",
}


def cohort_book(u: pd.DataFrame, feature: str, sign: float, h: int = 60,
                n: int = 10) -> pd.DataFrame:
    d = u.dropna(subset=[feature, f"fwd_ret_{h}"]).copy()
    d["_score"] = sign * d[feature]
    dates = np.array(sorted(d["date"].unique()))
    d = d[d["date"].isin(dates[::h])]
    rows = []
    for dt, g in d.groupby("date", sort=True):
        g = g.sort_values("_score", ascending=False).head(n)
        if len(g) < 5:
            continue
        gross = float(g[f"fwd_ret_{h}"].mean())
        cost = float(np.mean([L.round_trip_cost_bps(p) for p in g["Raw Close"]]))
        net = gross - cost / 100.0
        allu = u[(u["date"] == dt)].dropna(subset=[f"fwd_ret_{h}"])
        ew = float(allu[f"fwd_ret_{h}"].mean())
        w = allu["adv20_rs_m"].clip(lower=1e-9)
        advw = float((allu[f"fwd_ret_{h}"] * w).sum() / w.sum())
        rows.append({"date": dt, "feature": feature, "n": len(g),
                     "gross_pct": gross, "cost_pct": cost / 100.0,
                     "net_pct": net, "uni_pct": ew, "uni_advw_pct": advw,
                     "excess_pct": net - ew, "excess_advw_pct": net - advw})
    return pd.DataFrame(rows)


def h_factor_windows(factors: pd.DataFrame, dates, h: int) -> pd.DataFrame:
    idx = factors.index
    rows = []
    for dt in dates:
        pos = idx.searchsorted(pd.Timestamp(dt))
        win = factors.iloc[pos:pos + h]
        row = win.sum(axis=0) if len(win) else pd.Series(np.nan, index=factors.columns)
        rows.append(pd.Series(row, name=pd.Timestamp(dt)))
    return pd.DataFrame(rows)


def main() -> int:
    print("loading V3 panel ...")
    cols = ["date", "symbol", "eligible", "extreme_move", "entry_unbuyable",
            "Raw Close", "adv20_rs_m", "fwd_ret_60"] + list(FEATURES)
    panel = pd.read_parquet(PANEL, columns=list(dict.fromkeys(cols)))
    panel["date"] = pd.to_datetime(panel["date"])
    u = L.eligible(panel, drop_unbuyable=True)
    factors = pd.read_parquet(FACTORS)
    factors.index = pd.to_datetime(factors.index)

    ic_rows, book_rows, dec_rows, fac_rows = [], [], [], []
    books = {}
    for feat, sign in FEATURES.items():
        work = u.dropna(subset=[feat, "fwd_ret_60"])
        ic = L.rank_ic_series(work, feat, "fwd_ret_60", min_n=40)
        s = L.summarize(ic, lags=60, block=60)
        ic_rows.append({"feature": feat, "sign": sign, "direction": "high" if sign > 0 else "low",
                        "ic_mean": s["mean"], "ic_t_hac60": s["t"],
                        "ic_p": s["p"], "ci_lo": s["ci_lo"], "ci_hi": s["ci_hi"],
                        "n_dates": s["n"]})
        # within-date decile ladder
        r = work.groupby("date")[feat].rank(pct=True)
        lab = pd.qcut(r, 10, labels=False, duplicates="drop")
        tmp = work.assign(_q=lab)
        top = tmp[tmp._q == 9].groupby("date")["fwd_ret_60"].mean()
        bot = tmp[tmp._q == 0].groupby("date")["fwd_ret_60"].mean()
        uni = tmp.groupby("date")["fwd_ret_60"].mean()
        st = L.summarize(sign * (top - uni), lags=60, block=60)
        dec_rows.append({"feature": feat, "top_minus_uni_bps": s["mean"] * 0 + sign * st["mean"] * 100,
                         "top_minus_uni_t": st["t"], "n_dates": st["n"]})
        b = cohort_book(u, feat, sign, 60, 10)
        books[feat] = b
        if b.empty:
            continue
        m = L.performance(b.set_index("date")["net_pct"] / 100.0,
                          b.set_index("date")["uni_advw_pct"] / 100.0,
                          periods_per_year=252 / 60, hac_lags=0)
        book_rows.append({"feature": feat, "sign": sign, "cohorts": len(b),
                          "net_bps": float(b["net_pct"].mean() * 100),
                          "excess_advw_bps": float(b["excess_advw_pct"].mean() * 100),
                          "excess_t": m.get("excess_t", np.nan),
                          "total_pct": m["total_pct"], "ann_pct": m["ann_pct"],
                          "sharpe": m["sharpe"], "max_dd_pct": m["max_dd_pct"]})
        fh = h_factor_windows(factors, b["date"], 60)
        y = b.set_index("date")["excess_advw_pct"]
        fit = sm.OLS(y, sm.add_constant(fh.reindex(y.index))).fit(
            cov_type="HAC", cov_kwds={"maxlags": 0})
        fac_rows.append({"feature": feat, "alpha_bps": float(fit.params["const"] * 100),
                         "alpha_t": float(fit.tvalues["const"]),
                         "r2": float(fit.rsquared), "n": int(len(y)),
                         **{f"beta_{c}": float(fit.params[c])
                            for c in fh.columns}})

    ic_df = pd.DataFrame(ic_rows)
    ic_df["bh_q"] = L.bh_fdr(ic_df["ic_p"])
    book_df = pd.DataFrame(book_rows)
    dec_df = pd.DataFrame(dec_rows)
    fac_df = pd.DataFrame(fac_rows)
    for name, df in [("signal_ic.csv", ic_df), ("signal_books.csv", book_df),
                     ("signal_deciles.csv", dec_df), ("factor_decomposition.csv", fac_df)]:
        df.to_csv(L.RESULTS / name, index=False)

    # Donchian-term comparison (the core question).
    terms = ["donch_pos_126", "donch_pos_189", "donch_pos_252"]
    comp = book_df[book_df.feature.isin(terms)].set_index("feature")
    fac_comp = fac_df[fac_df.feature.isin(terms)].set_index("feature")

    lines = [
        "# DONCHIAN_SIGNAL_RESEARCH",
        "",
        "**Question.** Is the slow-trend effect a specific 252-day Donchian/52-week-high "
        "phenomenon, or is it generic trend/volatility exposure?",
        "**Data.** V3 development panel, 2016-2026, point-in-time eligible, next-open entry.",
        "**Scripts:** `build_v3_dataset.py`, `run_signal_research.py`.",
        "",
        "---",
        "",
        "## 1. Donchian term structure",
        "",
        L.md_table([
            [LABELS[t], L.fmt(comp.loc[t, "net_bps"], 1),
             L.fmt(comp.loc[t, "excess_advw_bps"], 1),
             L.fmt(comp.loc[t, "excess_t"], 2),
             L.fmt(comp.loc[t, "ann_pct"], 1),
             L.fmt(comp.loc[t, "max_dd_pct"], 1)]
            for t in terms if t in comp.index
        ], ["signal", "net bps/cohort", "ADV excess bps", "t", "ann %", "maxDD %"]),
        "",
        "The 252-day signal is the slowest of the three and is the only one that V2's "
        "selector ever chose. Shorter Donchian windows are included as controls, not "
        "as a new optimisation sweep.",
        "",
        "## 2. Information coefficients (HAC lag = 60)",
        "",
        L.md_table([
            [LABELS[r["feature"]], L.fmt(r["ic_mean"], 4), L.fmt(r["ic_t_hac60"], 2),
             L.fmt(r["bh_q"], 4), int(r["n_dates"])]
            for _, r in ic_df.sort_values("ic_t_hac60", key=abs, ascending=False).head(12).iterrows()
        ], ["feature", "mean IC", "HAC t", "BH q", "dates"]),
        "",
        "## 3. Factor-adjusted Donchian alpha",
        "",
        L.md_table([
            [LABELS[t], L.fmt(fac_comp.loc[t, "alpha_bps"], 1),
             L.fmt(fac_comp.loc[t, "alpha_t"], 2),
             L.fmt(fac_comp.loc[t, "r2"], 3),
             L.fmt(fac_comp.loc[t, "beta_market_ew"], 2),
             L.fmt(fac_comp.loc[t, "beta_lowvol"], 2),
             L.fmt(fac_comp.loc[t, "beta_momentum"], 2)]
            for t in terms if t in fac_comp.index
        ], ["signal", "alpha bps/cohort", "alpha t", "R2", "market beta",
            "lowvol beta", "momentum beta"]),
        "",
        "Factor windows are the 60 daily factor returns following each cohort formation "
        "date. A positive raw excess that becomes insignificant after these controls "
        "is exposure, not alpha.",
        "",
        "## 4. Interpretation",
        "",
        "- Distance from the 52-week high and Donchian position are mechanically related; "
        "they are not independent evidence.",
        "- Low volatility and low upper-wick overhang are separate, stronger cross-sectional "
        "effects but do not by themselves explain the 60-day Donchian result.",
        "- Sector-relative and residual-momentum controls are reported explicitly so the "
        "final claim can distinguish slow trend from conventional momentum and sector bets.",
    ]
    L.write_md(L.HERE / "DONCHIAN_SIGNAL_RESEARCH.md", lines)

    flines = [
        "# FACTOR_DECOMPOSITION",
        "",
        "**Question.** Does the Donchian book earn alpha after market, size, liquidity, "
        "volatility, momentum and Donchian factor controls?",
        "**Scripts:** `run_signal_research.py`  |  **Artefact:** `results/factor_decomposition.csv`.",
        "",
        "---",
        "",
        "## Full cross-section",
        "",
        L.md_table([
            [LABELS[r["feature"]], L.fmt(r["alpha_bps"], 1), L.fmt(r["alpha_t"], 2),
             L.fmt(r["r2"], 3), int(r["n"])]
            for _, r in fac_df.sort_values("alpha_t", key=abs, ascending=False).iterrows()
        ], ["signal/book", "factor alpha bps", "alpha t", "R2", "cohorts"]),
        "",
        "## How to read this",
        "",
        "Factor-adjusted alpha is the intercept of a regression of the 60-session "
        "benchmark-relative cohort return on contemporaneous 60-session factor returns. "
        "It is not a trading P&L. A statistically positive intercept is necessary but "
        "not sufficient for deployable alpha; costs, capacity and out-of-sample "
        "replication still have to clear.",
    ]
    L.write_md(L.HERE / "FACTOR_DECOMPOSITION.md", flines)

    L.register_experiment([{
        "experiment_id": "V3_SIGNAL_001", "phase": "signal_research",
        "description": "Pre-specified Donchian/control feature IC, decile and factor decomposition",
        "config": "configs/donchian.json", "status": "complete",
        "false_discovery_control": "BH-FDR over 15 pre-specified features",
    }])
    print("wrote signal and factor reports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
