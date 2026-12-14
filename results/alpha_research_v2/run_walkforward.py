"""Purged chronological walk-forward of the daily long-only books.

Nothing about a test block is allowed to influence the choice that is applied to
it. For every fold the procedure is:

1. build the book series for **every** candidate (strategy x horizon x size x
   long side) over the whole sample, which is a pure cross-sectional ranking
   and therefore cannot see the future;
2. keep training dates only, cut a purge of ``h + purge_sessions`` sessions
   before the test block so no forward window overlaps the test;
3. pick the candidate whose *training* excess over the ADV-weighted universe is
   largest, subject to training net > 0 and a training HAC t of at least 1.5; if
   nothing qualifies, hold cash;
4. apply that exact candidate to the test block, once.

Inference on the daily series uses HAC lags = h because consecutive formation
dates share h-1 days of forward window. The compounding P&L uses the
non-overlapping every-h-th subsample.

Outputs
-------
wf_selection.csv   one row per fold: what was chosen and how it did
wf_cells.csv       every candidate x fold: training and test statistics
wf_equity.csv      pooled out-of-sample equity, chained from the chosen cells
wf_summary.json    headline out-of-sample statistics
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import analysis as A
import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, "configs", "walkforward.json")
PORT = os.path.join(HERE, "configs", "portfolio.json")


def collect(series: pd.DataFrame, h: int) -> dict:
    if series.empty or len(series) < 3:
        return {"days": len(series), "net_bps": np.nan, "excess_bps": np.nan,
                "excess_advw_bps": np.nan, "excess_advw_t": np.nan,
                "net_t": np.nan, "cohorts": 0}
    s_ex = L.summarize(series["excess_advw_pct"], lags=h)
    s_net = L.summarize(series["net_pct"], lags=h)
    return {"days": int(len(series)),
            "net_bps": float(series["net_pct"].mean() * 100),
            "excess_bps": float(series["excess_pct"].mean() * 100),
            "excess_advw_bps": float(series["excess_advw_pct"].mean() * 100),
            "excess_advw_t": s_ex["t"], "net_t": s_net["t"],
            "cohorts": int(len(series) // h)}


def main() -> int:
    cfg = json.load(open(CFG, encoding="utf-8"))
    pcfg = json.load(open(PORT, encoding="utf-8"))
    strategies = pcfg["strategies"]
    horizons, sizes = cfg["horizons"], cfg["sizes"]

    need = {"vol_20"}
    for spec in strategies.values():
        need |= set(spec["features"])
    panel = L.load_panel(columns=["date", "symbol", "sector", "eligible",
                                 "Raw Close", "adv20_rs_m", "extreme_move",
                                 "entry_unbuyable"] + sorted(need) +
                                 [f"fwd_ret_{h}" for h in horizons])
    u = A.universe(panel).sort_values(["date", "symbol"]).reset_index(drop=True)
    u["cost_bps"] = A.cost_bps_map(u["Raw Close"], pcfg["half_spread_bps"])
    for name, spec in strategies.items():
        u[f"sc_{name}"] = A.composite_score(u, spec["features"]).to_numpy()
    dates = np.array(sorted(u["date"].unique()))
    print(f"universe {len(u):,} rows  {len(dates):,} dates  "
          f"{u.symbol.nunique()} symbols")

    start = int(np.searchsorted(dates, np.datetime64(pd.Timestamp(
        cfg["initial_train_end"]))))
    blocks = np.array_split(dates[start:], cfg["n_blocks"])
    print(f"train <= {pd.Timestamp(dates[start - 1]).date()}; "
          f"{len(blocks)} test blocks of ~{len(blocks[0])} sessions")

    # ---- build every candidate once ---------------------------------------
    series = {}
    for name in strategies:
        for h in horizons:
            for n in sizes:
                per = A.daily_book_pair(u, f"sc_{name}", h, n)
                if per.empty:
                    continue
                for side in (1, -1):
                    series[(name, h, n, side)] = A.signed_view(per, side)
    print(f"candidate books: {len(series)}")

    cells, picks, curves = [], [], []
    for b, block in enumerate(blocks, start=1):
        t0 = pd.Timestamp(block[0])
        t1 = pd.Timestamp(block[-1])
        cut_idx = max(0, int(np.searchsorted(dates, np.datetime64(t0)))
                      - cfg["purge_sessions"])
        train_cut = pd.Timestamp(dates[cut_idx])
        rows = []
        for (name, h, n, side), v in series.items():
            tr = v[v.index < train_cut]
            # drop the last h sessions of training: their forward window would
            # reach into the test block
            tr = tr.iloc[:-h] if len(tr) > h else tr.iloc[0:0]
            te = v[(v.index >= t0) & (v.index <= t1)]
            a = collect(tr, h)
            if a["days"] < cfg["min_train_days"] or a["cohorts"] < cfg["min_train_cohorts"]:
                continue
            z = collect(te, h)
            rows.append({"block": b, "test_start": t0, "test_end": t1,
                         "strategy": name, "horizon": h, "size": n, "side": side,
                         **{f"train_{k}": val for k, val in a.items()},
                         **{f"test_{k}": val for k, val in z.items()}})
        fold = pd.DataFrame(rows)
        ok = fold[fold["train_excess_advw_t"] >= cfg["selection"]["min_train_excess_t"]]
        if cfg["selection"]["require_train_net_positive"]:
            ok = ok[ok["train_net_bps"] > 0]
        if ok.empty:
            picks.append({"block": b, "test_start": t0, "test_end": t1,
                          "strategy": "CASH", "horizon": 0, "size": 0, "side": 0,
                          "train_excess_advw_bps": np.nan, "test_net_bps": 0.0,
                          "test_excess_advw_bps": 0.0, "test_excess_advw_t": np.nan,
                          "test_cohorts": 0, "chosen": False})
            cells.append(fold)
            continue
        best = ok.sort_values(["train_excess_advw_bps", "train_excess_advw_t",
                               "horizon", "strategy", "size"],
                              ascending=[False, False, True, True, True]).iloc[0]
        picks.append({"block": b, "test_start": t0, "test_end": t1,
                      "strategy": best["strategy"], "horizon": int(best["horizon"]),
                      "size": int(best["size"]), "side": int(best["side"]),
                      "train_excess_advw_bps": best["train_excess_advw_bps"],
                      "train_excess_advw_t": best["train_excess_advw_t"],
                      "train_net_bps": best["train_net_bps"],
                      "test_net_bps": best["test_net_bps"],
                      "test_excess_bps": best["test_excess_bps"],
                      "test_excess_advw_bps": best["test_excess_advw_bps"],
                      "test_excess_advw_t": best["test_excess_advw_t"],
                      "test_cohorts": best["test_cohorts"], "chosen": True})
        v = series[(best["strategy"], int(best["horizon"]), int(best["size"]),
                    int(best["side"]))]
        te = A.cohort_view(v[(v.index >= t0) & (v.index <= t1)], int(best["horizon"]))
        for dt, r in te.iterrows():
            curves.append({"block": b, "date": dt, "net_pct": r["net_pct"],
                           "uni_pct": r["uni_pct"],
                           "excess_advw_pct": r["excess_advw_pct"],
                           "strategy": best["strategy"],
                           "horizon": int(best["horizon"]),
                           "size": int(best["size"]), "side": int(best["side"])})
        cells.append(fold)
        print(f"block {b} {t0.date()}..{t1.date()}: {best['strategy']} "
              f"h={int(best['horizon'])} n={int(best['size'])} side={int(best['side'])} "
              f"| train ex {best['train_excess_advw_bps']:+.0f}bps "
              f"t {best['train_excess_advw_t']:+.2f} "
              f"| test net {best['test_net_bps']:+.0f}bps "
              f"ex {best['test_excess_advw_bps']:+.0f}bps "
              f"t {best['test_excess_advw_t']:+.2f}")

    sel = pd.DataFrame(picks)
    cell = pd.concat(cells, ignore_index=True)
    eqd = pd.DataFrame(curves)
    sel.to_csv(os.path.join(HERE, "wf_selection.csv"), index=False)
    cell.to_csv(os.path.join(HERE, "wf_cells.csv"), index=False)
    eqd.to_csv(os.path.join(HERE, "wf_equity.csv"), index=False)

    summary = {}
    if not eqd.empty:
        net = eqd["net_pct"].to_numpy() / 100.0
        eq = np.cumprod(1.0 + net)
        yrs = (eqd["date"].max() - eqd["date"].min()).days / 365.25
        summary["oos_cohorts"] = int(len(net))
        summary["oos_years"] = float(yrs)
        summary["oos_total_pct"] = float((eq[-1] - 1) * 100)
        summary["oos_ann_pct"] = float((eq[-1] ** (1 / max(yrs, 1e-9)) - 1) * 100)
        summary["oos_max_dd_pct"] = float((eq / np.maximum.accumulate(eq) - 1).min() * 100)
        summary["oos_mean_net_bps"] = float(eqd["net_pct"].mean() * 100)
        summary["oos_mean_excess_advw_bps"] = float(eqd["excess_advw_pct"].mean() * 100)
        summary["oos_mean_excess_advw_t"] = L.summarize(
            eqd["excess_advw_pct"], lags=0)["t"]
    traded = sel[sel.chosen]
    summary["folds"] = int(len(sel))
    summary["folds_traded"] = int(len(traded))
    summary["folds_positive_test_excess"] = int((traded["test_excess_advw_bps"] > 0).sum())
    summary["folds_positive_test_net"] = int((traded["test_net_bps"] > 0).sum())
    summary["mean_test_excess_advw_bps"] = float(traded["test_excess_advw_bps"].mean()) \
        if len(traded) else np.nan
    summary["mean_test_net_bps"] = float(traded["test_net_bps"].mean()) \
        if len(traded) else np.nan
    # selection skill: rank correlation of train and test excess within each fold
    rho = []
    for b, g in cell.groupby("block"):
        if len(g) > 10:
            rho.append(float(g["train_excess_advw_bps"].corr(
                g["test_excess_advw_bps"], method="spearman")))
    summary["mean_within_fold_train_test_rank_corr"] = float(np.nanmean(rho)) if rho else np.nan
    summary["all_cells_mean_test_excess_advw_bps"] = float(
        cell["test_excess_advw_bps"].mean())
    L.write_json(os.path.join(HERE, "wf_summary.json"), summary)
    print("\n" + json.dumps(summary, indent=2))
    print("\nselection table:")
    print(sel[["block", "test_start", "test_end", "strategy", "horizon", "size",
               "side", "train_excess_advw_bps", "train_excess_advw_t",
               "test_net_bps", "test_excess_advw_bps", "test_excess_advw_t"]]
          .round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
