"""Monotonicity and net-of-cost screens for the weekly results.

Reads ``weekly_deciles.csv`` and ``weekly_books.csv``, adds a Spearman rank correlation between
decile number and mean forward return, and reports which feature x horizon cells are both
monotone and economically positive after costs.  Kept separate from ``run_weekly.py`` so the
screen can be re-specified without recomputing the panel.

Outputs: weekly_monotone.csv, weekly_screen.csv
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    dec = pd.read_csv(os.path.join(HERE, "weekly_deciles.csv"))
    books = pd.read_csv(os.path.join(HERE, "weekly_books.csv"))

    rows = []
    for (f, h), g in dec.groupby(["feature", "horizon"]):
        g = g.sort_values("decile")
        if len(g) < 10:
            continue
        rho = pd.Series(g["decile"]).corr(pd.Series(g["mean_pct"]), method="spearman")
        rows.append({"feature": f, "horizon": h, "mono_rho": rho,
                     "d1_pct": g["mean_pct"].iloc[0], "d10_pct": g["mean_pct"].iloc[-1],
                     "spread_pct": g["mean_pct"].iloc[-1] - g["mean_pct"].iloc[0],
                     "best_decile": int(g.loc[g["mean_pct"].idxmax(), "decile"]),
                     "worst_decile": int(g.loc[g["mean_pct"].idxmin(), "decile"])})
    mono = pd.DataFrame(rows)
    mono.to_csv(os.path.join(HERE, "weekly_monotone.csv"), index=False)

    m = mono.merge(books.groupby(["feature", "horizon"]).agg(
        best_net=("net_bps", "max"), best_ex=("ex_advw_bps", "max"),
        best_ex_t=("ex_advw_t", "max"), sizes=("size", "size")),
        left_on=["feature", "horizon"], right_index=True, how="left")
    m["monotone"] = m["mono_rho"].abs() >= 0.8
    m["economic"] = (m["best_net"] > 0) & (m["best_ex"] > 0)
    m = m.sort_values(["monotone", "best_ex"], ascending=False)
    m.to_csv(os.path.join(HERE, "weekly_screen.csv"), index=False)
    print("cells:", len(m), " monotone |rho|>=0.8:", int(m.monotone.sum()),
          " monotone & economic:", int((m.monotone & m.economic).sum()))
    print(m[m.monotone].head(20)[["feature", "horizon", "mono_rho", "d1_pct", "d10_pct",
                                  "spread_pct", "best_net", "best_ex", "best_ex_t"]]
          .round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
