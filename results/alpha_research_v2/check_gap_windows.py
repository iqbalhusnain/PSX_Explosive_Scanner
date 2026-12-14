"""How much of the headline h=60 result depends on rows with a suspension inside the window?

A book that enters on a signal and exits 60 sessions later cannot actually exit if the name is
suspended mid-window. 6.27 % of eligible rows at h=60 have a gap > 1 session somewhere in their
forward window. This script rebuilds the two headline h=60 books twice: once as published, and
once with every gap-affected row removed, so the size of that exposure is a number rather than a
worry.

Output: gap_sensitivity.csv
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
H = 60
CASES = [("donch", 10), ("mom_20", 20), ("lowvol", 10)]


def main() -> int:
    cfg = json.load(open(CFG, encoding="utf-8"))
    strat = cfg["strategies"]
    need = set()
    for name, n in CASES:
        need |= set(strat[name]["features"])
    panel = L.load_panel(columns=["date", "symbol", "eligible", "Raw Close", "adv20_rs_m",
                                  "extreme_move", "entry_unbuyable", "Gap Sessions"]
                         + sorted(need) + [f"fwd_ret_{H}"])
    u = A.universe(panel).sort_values(["date", "symbol"]).reset_index(drop=True)
    u["cost_bps"] = A.cost_bps_map(u["Raw Close"], cfg["half_spread_bps"])

    # forward-window gap: shift Gap Sessions backwards within each symbol
    u = u.sort_values(["symbol", "date"]).reset_index(drop=True)
    gaps = [u.groupby("symbol")["Gap Sessions"].shift(-k) for k in range(1, H + 1)]
    u["gap_in_window"] = pd.concat(gaps, axis=1).max(axis=1).fillna(0) > 1
    u = u.sort_values(["date", "symbol"]).reset_index(drop=True)
    print(f"eligible rows {len(u):,}  gap-in-window {u['gap_in_window'].mean():.2%}")

    rows = []
    for name, n in CASES:
        u["_s"] = A.composite_score(u, strat[name]["features"]).to_numpy()
        for label, frame in (("as_published", u),
                             ("gap_rows_removed", u[~u["gap_in_window"]])):
            per = A.daily_book_pair(frame, "_s", H, n)
            v = A.signed_view(per, 1)
            if v.empty:
                continue
            coh = A.cohort_view(v, H)
            rows.append({
                "strategy": name, "top_n": n, "horizon": H, "variant": label,
                "days": len(v), "cohorts": len(coh),
                "net_bps": v["net_pct"].mean() * 100,
                "excess_advw_bps": v["excess_advw_pct"].mean() * 100,
                "excess_advw_t": L.summarize(v["excess_advw_pct"], lags=H)["t"],
                "cohort_net_bps": coh["net_pct"].mean() * 100,
            })
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(HERE, "gap_sensitivity.csv"), index=False)
    print(out.round(2).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
