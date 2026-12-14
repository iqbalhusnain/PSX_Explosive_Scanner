"""Nested purged walk-forward diagnostic (V3).

IMPORTANT: the entire 2015-2026 store is development data.  This walk-forward
is a robustness diagnostic only; it is not an untouched holdout and cannot be
reported as out-of-sample discovery evidence.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import v3lib as L
import portfolio_v3 as P

PANEL = L.RESULTS / "v3_panel.parquet"
FACTORS = L.RESULTS / "v3_factors.parquet"
CFG = L.HERE / "configs" / "walkforward_v3.json"
START = "2018-01-01"


def load():
    import pyarrow.parquet as pq
    avail = set(pq.ParquetFile(PANEL).schema_arrow.names)
    cols = [c for c in P.REQUIRED if c in avail] if hasattr(P, "REQUIRED") else None
    panel = pd.read_parquet(PANEL, columns=cols)
    panel["date"] = pd.to_datetime(panel["date"])
    fac = pd.read_parquet(FACTORS)
    fac.index = pd.to_datetime(fac.index)
    return panel, fac


def metrics(prep_slice, fac, c):
    cfg = P.PortfolioConfig.from_dict(c)
    res = P.ContinuousBacktest(None, cfg, prepared=prep_slice).run()
    eq = res["equity"]
    bench = fac["market_advw"].reindex(eq.index).fillna(0.0) / 100.0
    p = L.performance(eq["ret"], bench=bench, factors=fac,
                      periods_per_year=252, hac_lags=5)
    trades = res["trades"]
    return p, eq, trades


def main() -> int:
    wcfg = L.read_json(CFG)
    panel, fac = load()
    full_prep = P.prepare_data(panel, start=START, score_col="score")
    cal = full_prep["calendar"]
    candidates = L.read_json(L.HERE / "configs" / "frozen_candidates.json")["candidates"]
    continuous = [c for c in candidates if c["type"] == "continuous"]
    purge = int(wcfg["purge_sessions"])

    L_outer = len(cal) // int(wcfg["n_outer_blocks"])
    rows, chosen_returns = [], []
    fold_log = []
    for k in range(int(wcfg["n_outer_blocks"])):
        lo = k * L_outer
        hi = (k + 1) * L_outer if k < int(wcfg["n_outer_blocks"]) - 1 else len(cal)
        test = cal[lo + purge:hi]
        train = cal[:max(0, lo - purge)]
        if len(test) < 60 or len(train) < int(wcfg["min_train_days"]):
            continue
        inner_len = len(train) // int(wcfg["n_inner_blocks"])
        inner_scores = {}
        for c in continuous:
            scores = []
            for m in range(int(wcfg["n_inner_blocks"])):
                ilo = m * inner_len
                ihi = (m + 1) * inner_len if m < int(wcfg["n_inner_blocks"]) - 1 else len(train)
                inner_test = train[ilo + purge:ihi]
                if len(inner_test) < 30:
                    continue
                sl = P.slice_prep(full_prep, inner_test[0], inner_test[-1])
                p, _, _ = metrics(sl, fac, c)
                scores.append(p.get("excess_bps", np.nan))
            inner_scores[c["id"]] = float(np.nanmean(scores)) if scores else np.nan
        best_id = max(inner_scores, key=lambda x: (
            inner_scores[x] if np.isfinite(inner_scores[x]) else -np.inf))
        fold_log.append({
            "fold": k + 1, "train_end": str(train[-1].date()),
            "test_start": str(test[0].date()), "test_end": str(test[-1].date()),
            "test_days": len(test), "inner_best": best_id,
            "inner_best_score_bps": inner_scores[best_id],
        })
        outer = P.slice_prep(full_prep, test[0], test[-1])
        for c in continuous:
            p, eq, tr = metrics(outer, fac, c)
            rows.append({
                "fold": k + 1, "candidate": c["id"],
                "selected": c["id"] == best_id,
                "inner_mean_excess_bps": inner_scores[c["id"]],
                "test_days": len(test),
                "ann_pct": p["ann_pct"], "sharpe": p["sharpe"],
                "max_dd_pct": p["max_dd_pct"], "mean_bps": p["mean_bps"],
                "excess_bps": p.get("excess_bps", np.nan),
                "excess_t": p.get("excess_t", np.nan),
                "alpha_bps": p.get("alpha_bps", np.nan),
                "alpha_t": p.get("alpha_t", np.nan),
                "n_trades": len(tr),
            })
            if c["id"] == best_id:
                chosen_returns.append(eq["ret"])
    folds = pd.DataFrame(fold_log)
    res = pd.DataFrame(rows)
    res.to_csv(L.RESULTS / "walkforward_v3_folds.csv", index=False)
    folds.to_csv(L.RESULTS / "walkforward_v3_selection.csv", index=False)

    pooled = pd.concat(chosen_returns).sort_index() if chosen_returns else pd.Series(dtype=float)
    if not pooled.empty:
        bench = fac["market_advw"].reindex(pooled.index).fillna(0.0) / 100.0
        pp = L.performance(pooled, bench=bench, factors=fac, periods_per_year=252, hac_lags=5)
    else:
        pp = {"n": 0}
    L.write_json(L.RESULTS / "walkforward_v3_summary.json", {
        "config": wcfg, "folds": fold_log,
        "pooled_selected": {k: (float(v) if isinstance(v, (float, np.floating)) else v)
                            for k, v in pp.items()},
        "all_cells": rows,
    })

    md = [
        "# WALK_FORWARD_REPORT_V3",
        "",
        "> **Diagnostic only.** All 2015-2026 data was used to develop V2 and V3. "
        "The nested purged walk-forward below cannot be interpreted as a fresh "
        "out-of-sample test or as discovery evidence.",
        "",
        "**Scripts:** `run_walkforward_v3.py`  |  **Config:** `configs/walkforward_v3.json`.",
        "**Artefacts:** `results/walkforward_v3_folds.csv`, "
        "`results/walkforward_v3_selection.csv`, `results/walkforward_v3_summary.json`.",
        "",
        "---",
        "",
        "## Design",
        "",
        f"- {wcfg['n_outer_blocks']} chronological outer blocks from {START}; "
        f"{wcfg['purge_sessions']} sessions purged at each boundary.",
        f"- {wcfg['n_inner_blocks']} inner blocks inside each training window select "
        "the candidate with the highest mean ADVW excess.",
        "- The frozen continuous candidates are the only trials allowed in the "
        "selector; all evaluated cells are recorded, not just the winners.",
        "- Each fold starts flat with unit capital; costs, locks and daily marking "
        "are identical to the continuous backtester.",
        "",
        "## Fold selection",
        "",
        L.md_table([[r["fold"], r["train_end"], r["test_start"], r["test_end"],
                     r["test_days"], r["inner_best"],
                     L.fmt(r["inner_best_score_bps"], 1)] for r in fold_log],
                   ["fold", "train end", "test start", "test end", "days",
                    "inner selection", "inner excess bps"]),
        "",
        "## Selected-candidate test results",
        "",
        L.md_table([[r["fold"], r["candidate"], L.fmt(r["ann_pct"], 1),
                     L.fmt(r["sharpe"], 2), L.fmt(r["max_dd_pct"], 1),
                     L.fmt(r["excess_bps"], 1), L.fmt(r["excess_t"], 2),
                     L.fmt(r["alpha_bps"], 1), L.fmt(r["alpha_t"], 2)]
                    for r in rows if r["selected"]],
                   ["fold", "candidate", "ann %", "Sharpe", "maxDD %",
                    "excess bps", "excess t", "alpha bps", "alpha t"]),
        "",
        "## Pooled selected-candidate series",
        "",
        L.md_table([
            ["days", str(pp.get("n", 0))],
            ["annualised return %", L.fmt(pp.get("ann_pct"), 2)],
            ["Sharpe", L.fmt(pp.get("sharpe"), 2)],
            ["daily maxDD %", L.fmt(pp.get("max_dd_pct"), 2)],
            ["benchmark excess bps/day", L.fmt(pp.get("excess_bps"), 2)],
            ["excess t (HAC 5)", L.fmt(pp.get("excess_t"), 2)],
            ["factor alpha bps/day", L.fmt(pp.get("alpha_bps"), 2)],
            ["factor alpha t", L.fmt(pp.get("alpha_t"), 2)],
        ], ["metric", "value"]),
        "",
        "## What this can and cannot establish",
        "",
        "A positive pooled number is a consistency check on the development sample, "
        "not validation. A negative or insignificant number is a warning that the "
        "effect is not stable even inside the development sample. Neither outcome "
        "replaces the prospective paper-trading protocol.",
    ]
    L.write_md(L.HERE / "WALK_FORWARD_REPORT_V3.md", md)
    L.register_experiment([{
        "experiment_id": "V3_WF_001", "phase": "walk_forward_diagnostic",
        "description": "Nested purged 5x3 walk-forward over frozen candidates; development data only",
        "config": "configs/walkforward_v3.json", "status": "complete",
        "interpretation": "diagnostic, not untouched out-of-sample",
    }])
    print("wrote walk-forward artefacts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
