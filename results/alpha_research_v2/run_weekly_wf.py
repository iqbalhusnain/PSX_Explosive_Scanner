"""Purged walk-forward for the weekly books.

Same discipline as the daily walk-forward: for each test block, every candidate (feature x
horizon x size x side) is scored on training weeks only, with ``h`` weeks purged before the
block so no forward window overlaps it.  The winner is applied to the test block once.

Outputs: weekly_wf.csv, weekly_wf_selection.csv, weekly_wf_equity.csv, weekly_wf.json
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import analysis as A
import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
HORIZONS = [1, 2, 4, 8, 12]
SIZES = [10, 20]
MIN_TRAIN_WEEKS = 100
MIN_TRAIN_COHORTS = 8
MIN_TRAIN_T = 1.5
N_BLOCKS = 4


def stat(v: pd.DataFrame, h: int) -> dict:
    if len(v) < 10:
        return {"weeks": len(v), "net_bps": np.nan, "ex_advw_bps": np.nan,
                "ex_advw_t": np.nan, "cohorts": 0, "cohort_net_bps": np.nan}
    coh = v.iloc[::h]
    return {"weeks": int(len(v)),
            "net_bps": float(v["net"].mean() * 100),
            "ex_advw_bps": float(v["ex_advw"].mean() * 100),
            "ex_advw_t": L.summarize(v["ex_advw"], lags=h)["t"],
            "cohorts": int(len(coh)),
            "cohort_net_bps": float(coh["net"].mean() * 100)}


def main() -> int:
    w = pd.read_parquet(os.path.join(HERE, "weekly_panel.parquet"))
    w["week"] = pd.to_datetime(w["week"])
    feats = json.load(open(os.path.join(HERE, "weekly_feature_list.json"),
                           encoding="utf-8"))["features"]
    e = w[w["eligible"]].copy()
    e["cost_bps"] = A.cost_bps_map(e["raw_close"])
    e["adv_rs_m"] = e["value_rs"] / 5.0 / 1e6
    e = e.sort_values(["week", "symbol"]).reset_index(drop=True)
    weeks = np.array(sorted(e["week"].unique()))
    start = int(np.searchsorted(weeks, np.datetime64("2019-01-01")))
    blocks = np.array_split(weeks[start:], N_BLOCKS)
    print(f"{len(weeks)} weeks, {len(blocks)} test blocks of ~{len(blocks[0])} weeks")

    series: dict[tuple, pd.DataFrame] = {}
    for f in feats:
        for h in HORIZONS:
            y = f"fwd_ret_{h}"
            d = e[["week", "symbol", f, y, "cost_bps", "entry_unbuyable", "adv_rs_m"]].dropna(
                subset=[f, y])
            d = d[~d["entry_unbuyable"].astype(bool)]
            if d.empty:
                continue
            d["rk_hi"] = d.groupby("week")[f].rank(ascending=False, method="first")
            d["rk_lo"] = d.groupby("week")[f].rank(ascending=True, method="first")
            dw = d.assign(_wy=d[y] * d["adv_rs_m"])
            uni = dw.groupby("week").agg(uni=(y, "mean"), _w=("adv_rs_m", "sum"),
                                         _wy=("_wy", "sum"))
            uni["advw"] = uni["_wy"] / uni["_w"].replace(0, np.nan)
            for n in SIZES:
                for side, col in ((1, "rk_hi"), (-1, "rk_lo")):
                    b = d[d[col] <= n]
                    per = b.groupby("week").agg(n=("symbol", "size"), gross=(y, "mean"),
                                                cost=("cost_bps", "mean"))
                    per = per.join(uni[["uni", "advw"]])
                    per = per[per["n"] >= 5]
                    if len(per) < 40:
                        continue
                    per["net"] = per["gross"] - per["cost"] / 100
                    per["ex_advw"] = per["net"] - per["advw"]
                    per["ex_uni"] = per["net"] - per["uni"]
                    series[(f, h, n, side)] = per
    print(f"candidate series {len(series)}")

    picks, cells, eq_rows = [], [], []
    for bi, block in enumerate(blocks, start=1):
        t0, t1 = pd.Timestamp(block[0]), pd.Timestamp(block[-1])
        rows = []
        for (f, h, n, side), per in series.items():
            cut = t0 - pd.Timedelta(weeks=h + 1)
            tr = per[(per.index < cut)]
            te = per[(per.index >= t0) & (per.index <= t1)]
            a = stat(tr, h)
            if a["weeks"] < MIN_TRAIN_WEEKS or a["cohorts"] < MIN_TRAIN_COHORTS:
                continue
            z = stat(te, h)
            rows.append({"block": bi, "test_start": t0, "test_end": t1, "feature": f,
                         "horizon": h, "size": n, "side": side,
                         **{f"train_{k}": v for k, v in a.items()},
                         **{f"test_{k}": v for k, v in z.items()}})
        fold = pd.DataFrame(rows)
        ok = fold[(fold["train_ex_advw_t"] >= MIN_TRAIN_T) & (fold["train_net_bps"] > 0)]
        cells.append(fold)
        if ok.empty:
            picks.append({"block": bi, "test_start": t0, "test_end": t1, "feature": "CASH",
                          "horizon": 0, "size": 0, "side": 0, "chosen": False,
                          "test_net_bps": 0.0, "test_ex_advw_bps": 0.0,
                          "test_cohort_net_bps": 0.0})
            continue
        b = ok.sort_values(["train_ex_advw_bps", "train_ex_advw_t"],
                           ascending=[False, False]).iloc[0]
        picks.append({"block": bi, "test_start": t0, "test_end": t1, "feature": b["feature"],
                      "horizon": int(b["horizon"]), "size": int(b["size"]),
                      "side": int(b["side"]), "chosen": True,
                      "train_net_bps": b["train_net_bps"],
                      "train_ex_advw_bps": b["train_ex_advw_bps"],
                      "train_ex_advw_t": b["train_ex_advw_t"],
                      "test_net_bps": b["test_net_bps"],
                      "test_ex_advw_bps": b["test_ex_advw_bps"],
                      "test_ex_advw_t": b["test_ex_advw_t"],
                      "test_cohort_net_bps": b["test_cohort_net_bps"],
                      "test_cohorts": b["test_cohorts"]})
        per = series[(b["feature"], int(b["horizon"]), int(b["size"]), int(b["side"]))]
        te = per[(per.index >= t0) & (per.index <= t1)].iloc[::int(b["horizon"])]
        for dt, r in te.iterrows():
            eq_rows.append({"block": bi, "week": dt, "net_pct": r["net"],
                            "ex_advw_pct": r["ex_advw"], "feature": b["feature"],
                            "horizon": int(b["horizon"]), "size": int(b["size"]),
                            "side": int(b["side"])})
        print(f"block {bi} {t0.date()}..{t1.date()}: {b['feature']} h={int(b['horizon'])} "
              f"n={int(b['size'])} side={int(b['side'])} | train ex {b['train_ex_advw_bps']:+.0f} "
              f"t {b['train_ex_advw_t']:+.2f} | test net {b['test_net_bps']:+.0f} "
              f"ex {b['test_ex_advw_bps']:+.0f}")

    sel = pd.DataFrame(picks)
    sel.to_csv(os.path.join(HERE, "weekly_wf_selection.csv"), index=False)
    pd.concat(cells, ignore_index=True).to_csv(os.path.join(HERE, "weekly_wf.csv"), index=False)
    eq = pd.DataFrame(eq_rows)
    eq.to_csv(os.path.join(HERE, "weekly_wf_equity.csv"), index=False)

    traded = sel[sel["chosen"]]
    out = {"blocks": len(sel), "traded": int(len(traded)),
           "positive_test_ex": int((traded["test_ex_advw_bps"] > 0).sum()),
           "positive_test_net": int((traded["test_net_bps"] > 0).sum()),
           "mean_test_net_bps": float(traded["test_net_bps"].mean()) if len(traded) else np.nan,
           "mean_test_ex_bps": float(traded["test_ex_advw_bps"].mean()) if len(traded) else np.nan}
    if not eq.empty:
        eq = eq.sort_values("week")
        n = eq["net_pct"].to_numpy() / 100
        cum = np.cumprod(1 + n)
        yrs = (eq["week"].max() - eq["week"].min()).days / 365.25
        out.update({"oos_weeks": int(len(eq)), "oos_years": float(yrs),
                    "oos_total_pct": float((cum[-1] - 1) * 100),
                    "oos_ann_pct": float((cum[-1] ** (1 / max(yrs, 1e-9)) - 1) * 100),
                    "oos_max_dd_pct": float((cum / np.maximum.accumulate(cum) - 1).min() * 100),
                    "oos_mean_net_bps": float(eq["net_pct"].mean() * 100),
                    "oos_mean_ex_advw_bps": float(eq["ex_advw_pct"].mean() * 100),
                    "oos_ex_t": L.summarize(eq["ex_advw_pct"], lags=0)["t"]})
    L.write_json(os.path.join(HERE, "weekly_wf.json"), out)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
