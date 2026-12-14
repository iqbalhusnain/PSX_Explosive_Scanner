"""Long-only cohort portfolios on the daily universe, net of PSX costs.

Every strategy here is defined *a priori*; nothing is tuned on the reported
metrics. Each is run at four holding periods and two book sizes, and each is
reported over the full sample and over three chronological thirds.

The comparison is deliberately double-barrelled:

* excess versus the **equal-weight eligible universe** -- what a long-only
  claim must beat if it is to be called stock selection at all;
* excess versus the **ADV-weighted universe**, a proxy for a cap-weighted
  benchmark built only from data we have (we do not have a KSE-100 history in
  this environment). A book that beats equal weight but not ADV weight is a
  size bet, not alpha, and the report says so.

Outputs
-------
port_results.csv              one row per strategy x horizon x book size x fold
portfolio_equity_curves.csv   net equity of every configuration
trade_logs/port_<cfg>.csv     holdings of a representative configuration
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import analysis as A
import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, "configs", "portfolio.json")
TRADE_DIR = os.path.join(HERE, "trade_logs")
FEATS = None


def thirds(dates: np.ndarray) -> list[tuple[str, np.datetime64, np.datetime64]]:
    q = np.array_split(dates, 3)
    return [(f"fold{i+1}", a[0], a[-1]) for i, a in enumerate(q)]


def main() -> int:
    cfg = json.load(open(CFG, encoding="utf-8"))
    with open(os.path.join(HERE, "feature_list.json"), encoding="utf-8") as fh:
        need = set(json.load(fh)["all_features"])
    for s in cfg["strategies"].values():
        need |= set(s["features"])
    need |= {"vol_20", "amihud_20"}

    panel = L.load_panel(columns=["date", "symbol", "sector", "eligible",
                                 "Raw Close", "adv20_rs_m", "extreme_move",
                                 "entry_unbuyable"] + sorted(need) +
                                 [f"fwd_ret_{h}" for h in cfg["horizons"]])
    u = A.universe(panel)
    u = u.sort_values(["date", "symbol"]).reset_index(drop=True)
    dates = np.array(sorted(u["date"].unique()))
    folds = thirds(dates)
    print(f"universe {len(u):,} rows  {len(dates)} dates  "
          f"{u.symbol.nunique()} symbols")

    rows, curves, best_trades = [], [], {}
    for name, spec in cfg["strategies"].items():
        feats = spec["features"]
        score = A.composite_score(u, feats)
        u["_score"] = score.to_numpy()
        for h in cfg["horizons"]:
            for n in cfg["top_n"]:
                res = A.cohort_sim(u, "_score", h, top_n=n,
                                   half_spread_bps=cfg["half_spread_bps"])
                m = A.metrics(res["cohorts"], h)
                if not m.get("periods"):
                    continue
                rows.append({"strategy": name, "features": json.dumps(feats),
                             "horizon": h, "top_n": n, "fold": "full", **m})
                eq = res["equity"]
                for dt, v in eq.items():
                    curves.append({"strategy": name, "horizon": h, "top_n": n,
                                   "date": dt, "equity": float(v)})
                # chronological thirds on the same cohort stream
                c = res["cohorts"].copy()
                for fname, lo, hi in folds:
                    sub = c[(c["date"] >= pd.Timestamp(lo)) & (c["date"] <= pd.Timestamp(hi))]
                    if len(sub) < 3:
                        continue
                    mm = A.metrics(sub, h)
                    rows.append({"strategy": name, "features": json.dumps(feats),
                                 "horizon": h, "top_n": n, "fold": fname, **mm})
                if n == 10 and h in (5, 20):
                    best_trades[(name, h, n)] = res["trades"]

    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(HERE, "port_results.csv"), index=False)
    pd.DataFrame(curves).to_csv(os.path.join(HERE, "portfolio_equity_curves.csv"),
                                index=False)
    os.makedirs(TRADE_DIR, exist_ok=True)
    for (name, h, n), t in best_trades.items():
        if len(t):
            t.to_csv(os.path.join(TRADE_DIR, f"port_{name}_h{h}_n{n}.csv"), index=False)

    # benchmarks over the same period
    m = L.load_market()
    m = m.loc[(m.index >= dates[0]) & (m.index <= dates[-1])]
    ew = (1 + m["ew_ret"]).cumprod()
    advw = u.groupby("date").apply(
        lambda g: (g["ret1"] * g["adv20_rs_m"]).sum() / g["adv20_rs_m"].sum(),
        include_groups=False)
    advw = (1 + advw).cumprod()
    pd.DataFrame({"date": ew.index, "ew_bench": ew.to_numpy(),
                  "advw_bench": advw.reindex(ew.index).to_numpy()}).to_csv(
        os.path.join(HERE, "benchmark_equity.csv"), index=False)
    bench = {"ew_total_pct": float(ew.iloc[-1] - 1) * 100,
             "advw_total_pct": float(advw.dropna().iloc[-1] - 1) * 100,
             "ew_ann_pct": float(ew.iloc[-1] ** (252 / len(ew)) - 1) * 100,
             "advw_ann_pct": float(advw.dropna().iloc[-1] ** (252 / len(advw.dropna())) - 1) * 100}
    L.write_json(os.path.join(HERE, "benchmark_summary.json"), bench)
    print("\nbenchmarks:", json.dumps(bench, indent=2))

    full = res[res.fold == "full"].copy()
    print("\nfull-sample results, sorted by net bps:")
    cols = ["strategy", "horizon", "top_n", "gross_bps", "cost_bps", "net_bps",
            "excess_bps", "excess_t", "excess_advw_bps", "excess_advw_t",
            "sharpe", "max_dd_pct", "hit_rate"]
    print(full.sort_values("net_bps", ascending=False)[cols].head(20)
          .round(2).to_string(index=False))
    print("\nbest by excess vs ADV-weighted benchmark:")
    print(full.sort_values("excess_advw_bps", ascending=False)[cols].head(12)
          .round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
