"""Family-level daily alpha: composites, stability, regime and liquidity detail.

For every feature family the script forms an equal-weight composite of the
family's within-date percentile ranks. The **sign** is chosen on the first half
of the sample only and never revisited; everything reported on the second half
is therefore out-of-sample with respect to the sign choice.

Outputs
-------
fam_composite.csv   family x horizon: train IC, test IC, test decile spread,
                    test long-only excess, cost of the names selected, net
fam_stability.csv   family x calendar year IC (h=5)
fam_regime.csv      family x regime IC (h=5)
decile_detail.csv   decile ladder with median price / ADV / cost per decile
                    for the strongest individual features
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import analysis as A
import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
HORIZONS = [1, 2, 3, 5, 10, 20, 60]
TOP_DETAIL = ["gap_1_pct", "ret_1", "range_5_pct", "vol_of_vol_20", "wick_tail_10",
              "mom_60", "rel_mkt_60", "dist_hi_252", "amihud_20", "vr_20"]


def family_frame(u: pd.DataFrame, feats: list[str]) -> pd.DataFrame:
    out = u[["date", "symbol", "sector", "Raw Close", "adv20_rs_m", "vol_20",
             "mkt_above_ma200", "mkt_vol_20", "breadth_50"] +
            [f"fwd_ret_{h}" for h in HORIZONS]].copy()
    for f in feats:
        if f not in u.columns:
            continue
        out[f] = u[f]
    return out


def main() -> int:
    with open(os.path.join(HERE, "feature_list.json"), encoding="utf-8") as fh:
        fl = json.load(fh)
    feats = fl["all_features"]
    market = L.load_market()
    panel = L.load_panel(columns=["date", "symbol", "sector", "eligible",
                                 "Raw Close", "adv20_rs_m", "vol_20",
                                 "extreme_move", "entry_unbuyable"] + feats +
                                 [f"fwd_ret_{h}" for h in HORIZONS])
    panel = panel.merge(market[["mkt_above_ma200", "mkt_vol_20", "breadth_50"]],
                        left_on="date", right_index=True, how="left")
    u = A.universe(panel)
    u = u.dropna(subset=["mkt_above_ma200"])
    print(f"universe rows {len(u):,}  dates {u.date.nunique():,}")

    dates = np.array(sorted(u["date"].unique()))
    split = dates[len(dates) // 2]
    print(f"train < {pd.Timestamp(split).date()}  test >=")

    # ---- family composites -------------------------------------------------
    rows = []
    for fam, fs in fl["families"].items():
        fs = [f for f in fs if f in u.columns]
        if not fs:
            continue
        sub = u[["date", "symbol", "Raw Close"] + fs +
                [f"fwd_ret_{h}" for h in HORIZONS]].copy()
        score = A.composite_score(sub, {f: 1.0 for f in fs})
        sub["_score"] = score
        tr = sub[sub["date"] < split]
        sign = 1.0 if L.summarize(
            L.rank_ic_series(tr, "_score", "fwd_ret_5"), lags=5)["mean"] > 0 else -1.0
        sub["_signed"] = score * sign
        tr = sub[sub["date"] < split]
        te = sub[sub["date"] >= split]
        for h in HORIZONS:
            y = f"fwd_ret_{h}"
            ic_tr = L.rank_ic_series(tr, "_signed", y, min_n=50)
            ic_te = L.rank_ic_series(te, "_signed", y, min_n=50)
            st = L.summarize(ic_te, lags=h)
            per = te[["date", "_signed", y, "Raw Close"]].dropna()
            per["q"] = per.groupby("date")["_signed"].transform(
                lambda s: np.floor((s.rank(method="first") - 1) / len(s) * 10)).astype(int)
            top = per[per["q"] == 9].groupby("date").agg(
                ret=(y, "mean"), px=("Raw Close", "median"))
            uni = per.groupby("date")[y].mean()
            exc = (top["ret"] - uni.reindex(top.index)).dropna()
            cst = float(np.mean([L.round_trip_bps(p) for p in top["px"].dropna()]))
            rows.append({
                "family": fam, "horizon": h, "sign": sign,
                "train_ic": L.summarize(ic_tr, lags=h)["mean"],
                "train_t": L.summarize(ic_tr, lags=h)["t"],
                "test_ic": st["mean"], "test_t": st["t"],
                "test_ci_lo": st["ci_lo"], "test_ci_hi": st["ci_hi"],
                "test_top_excess_bps": float(exc.mean() * 100),
                "test_excess_t": L.summarize(exc, lags=h)["t"],
                "cost_bps": cst,
                "net_bps": float(exc.mean() * 100) - cst,
                "median_px": float(top["px"].median()),
                "n_dates": st["n"],
            })
    comp = pd.DataFrame(rows)
    comp.to_csv(os.path.join(HERE, "fam_composite.csv"), index=False)

    # ---- yearly stability of each family composite (h=5) -------------------
    stab = []
    for fam, fs in fl["families"].items():
        fs = [f for f in fs if f in u.columns]
        if not fs:
            continue
        sub = u[["date", "symbol"] + fs + ["fwd_ret_5"]].copy()
        sc = A.composite_score(sub, {f: 1.0 for f in fs})
        sign = float(comp[(comp.family == fam) & (comp.horizon == 5)]["sign"].iloc[0])
        sub["_s"] = sc * sign
        sub["year"] = sub["date"].dt.year
        for yr, g in sub.groupby("year"):
            ic = L.rank_ic_series(g, "_s", "fwd_ret_5", min_n=50)
            st = L.summarize(ic, lags=5)
            stab.append({"family": fam, "year": int(yr), "ic": st["mean"],
                         "t": st["t"], "n_dates": st["n"]})
    pd.DataFrame(stab).to_csv(os.path.join(HERE, "fam_stability.csv"), index=False)

    # ---- regime splits -----------------------------------------------------
    u2 = u.copy()
    u2["vol_regime"] = pd.qcut(u2["mkt_vol_20"], 3, labels=["low", "mid", "high"])
    u2["breadth_regime"] = pd.qcut(u2["breadth_50"], 3, labels=["low", "mid", "high"])
    u2["trend_regime"] = np.where(u2["mkt_above_ma200"] > 0, "bull", "bear")
    reg_rows = []
    for fam, fs in fl["families"].items():
        fs = [f for f in fs if f in u2.columns]
        if not fs:
            continue
        sub = u2[["date", "symbol", "fwd_ret_5", "vol_regime", "breadth_regime",
                  "trend_regime"] + fs].copy()
        sub["_s"] = A.composite_score(sub, {f: 1.0 for f in fs}) * float(
            comp[(comp.family == fam) & (comp.horizon == 5)]["sign"].iloc[0])
        for by in ("trend_regime", "vol_regime", "breadth_regime"):
            t = A.ic_by(sub, "_s", "fwd_ret_5", by)
            for _, r in t.iterrows():
                reg_rows.append({"family": fam, "split": by,
                                 "level": str(r[by]), "ic": r["ic_mean"],
                                 "t": r["ic_t"], "n_dates": r["n_dates"]})
    pd.DataFrame(reg_rows).to_csv(os.path.join(HERE, "fam_regime.csv"), index=False)

    # ---- decile detail for headline features ------------------------------
    det = []
    for f in TOP_DETAIL:
        if f not in u.columns:
            continue
        for h in (1, 5, 20):
            d = A.decile_detail(u, f, h)
            if d.empty:
                continue
            d["feature"] = f
            d["horizon"] = h
            det.append(d)
    if det:
        pd.concat(det).to_csv(os.path.join(HERE, "decile_detail.csv"), index=False)

    # ---- console summary ---------------------------------------------------
    print("\nfamily composite, out-of-sample half, sorted by net at h=5:")
    print(comp[comp.horizon == 5][["family", "sign", "test_ic", "test_t",
                                   "test_top_excess_bps", "cost_bps", "net_bps"]]
          .sort_values("net_bps", ascending=False).to_string(index=False))
    print("\nbest family/horizon cells by net:")
    print(comp.sort_values("net_bps", ascending=False)
          [["family", "horizon", "test_ic", "test_t", "test_top_excess_bps",
            "cost_bps", "net_bps"]].head(12).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
