"""ML model comparison with the same purge and protocol as the rule-based programme.

Four forecasters on identical data, folds and targets:

  * ``linear``   -- equal-weight rank composite of every feature (the naive baseline)
  * ``ridge``    -- L2 regression on within-date percentile ranks
  * ``lgbm``     -- LightGBM gradient boosting on the same ranks
  * ``xgb``      -- XGBoost, same settings family as lgbm
  * ``donch``    -- the single rule the daily walk-forward selected (benchmark, no fitting)

Protocol
--------
* features are converted to within-date percentile ranks in [-0.5, 0.5] and NaN -> 0.
  This is a per-row transform, so it leaks nothing.
* the target is the cross-sectionally demeaned forward return, so every model forecasts
  relative return and the book is always a rank-selection.
* expanding-window walk-forward: for test block ``b`` the training set is every date strictly
  before ``block_start - h`` sessions (``h`` sessions purged) and before the block.
* no hyperparameter search across folds; one setting per model, chosen a priori.
* costs: one round trip per name at formation price, ``costs.py`` at 10 bps half-spread.

Outputs
-------
model_results.csv     model x horizon x fold: IC, net book, excess, t
model_ic.csv          per-date test IC series for each model and horizon
model_equity.csv      cohort equity of the best model per horizon
models_meta.json
"""
from __future__ import annotations

import json
import os
import time

import numpy as np
import pandas as pd

import analysis as A
import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
HORIZONS = [5, 20]
N_BLOCKS = 5
MIN_TRAIN_DATES = 400
TOP_N = 10
HALF_SPREAD_BPS = 10.0

LGBM_PARAMS = dict(n_estimators=300, learning_rate=0.05, num_leaves=31,
                   min_child_samples=200, subsample=0.8, subsample_freq=1,
                   colsample_bytree=0.8, reg_lambda=1.0, n_jobs=4, verbose=-1)
XGB_PARAMS = dict(n_estimators=300, learning_rate=0.05, max_depth=5,
                  min_child_weight=50, subsample=0.8, colsample_bytree=0.8,
                  reg_lambda=1.0, n_jobs=4, tree_method="hist")


def rank_matrix(d: pd.DataFrame, feats: list[str]) -> np.ndarray:
    """Within-date percentile ranks in [-0.5, 0.5]; NaN -> 0 (the median rank)."""
    out = np.empty((len(d), len(feats)), dtype=np.float32)
    g = d.groupby("date", sort=False)
    for j, f in enumerate(feats):
        r = g[f].rank(method="average")
        n = g[f].transform("count")
        out[:, j] = (r / n - 0.5).fillna(0.0).to_numpy(dtype=np.float32)
    return out


def xsec_demean(d: pd.DataFrame, col: str) -> np.ndarray:
    v = d.groupby("date")[col].transform("mean")
    return (d[col] - v).to_numpy(dtype=np.float32)


def fit_predict(kind: str, Xtr, ytr, Xte):
    if kind == "ridge":
        from sklearn.linear_model import Ridge
        m = Ridge(alpha=100.0)
        m.fit(Xtr, ytr)
        return m.predict(Xte), m
    if kind == "lgbm":
        import lightgbm as lgb
        m = lgb.LGBMRegressor(**LGBM_PARAMS)
        m.fit(Xtr, ytr)
        return m.predict(Xte), m
    if kind == "xgb":
        import xgboost as xgb
        m = xgb.XGBRegressor(**XGB_PARAMS)
        m.fit(Xtr, ytr)
        return m.predict(Xte), m
    raise ValueError(kind)


def book_stats(te: pd.DataFrame, pred: np.ndarray, y: str, h: int) -> dict:
    d = te[["date", "symbol", y, "cost_bps", "entry_unbuyable", "adv20_rs_m"]].copy()
    d["pred"] = pred
    d = d.dropna(subset=[y])
    d = d[~d["entry_unbuyable"].fillna(False).astype(bool)]
    if d.empty:
        return {}
    d["rk"] = d.groupby("date")["pred"].rank(ascending=False, method="first")
    sel = d[d["rk"] <= TOP_N]
    per = sel.groupby("date").agg(n=("symbol", "size"), gross=(y, "mean"),
                                  cost=("cost_bps", "mean"))
    per = per[per["n"] >= 5]
    dw = d.assign(_wy=d[y] * d["adv20_rs_m"])
    uni = dw.groupby("date").agg(_w=("adv20_rs_m", "sum"), _wy=("_wy", "sum"))
    uni["advw"] = uni["_wy"] / uni["_w"].replace(0, np.nan)
    per = per.join(uni["advw"])
    per["net"] = per["gross"] - per["cost"] / 100
    per["ex_advw"] = per["net"] - per["advw"]
    coh = per.iloc[::h]
    if len(coh) < 5:
        return {"dates": int(len(per)), "cohorts": int(len(coh))}
    cum = np.cumprod(1 + coh["net"].to_numpy() / 100)
    yrs = max((coh.index[-1] - coh.index[0]).days / 365.25, 1e-9)
    return {
        "dates": int(len(per)), "cohorts": int(len(coh)),
        "gross_bps": float(per["gross"].mean() * 100),
        "cost_bps": float(per["cost"].mean() * 100),
        "net_bps": float(per["net"].mean() * 100),
        "cohort_net_bps": float(coh["net"].mean() * 100),
        "ex_advw_bps": float(per["ex_advw"].mean() * 100),
        "ex_advw_t": L.summarize(per["ex_advw"], lags=h)["t"],
        "hit": float((per["net"] > 0).mean()),
        "ann_pct": float((cum[-1] ** (1 / yrs) - 1) * 100) if cum[-1] > 0 else -100.0,
    }


def main() -> int:
    t0 = time.time()
    fl = json.load(open(os.path.join(HERE, "feature_list.json"), encoding="utf-8"))
    feats = [f for f in fl["all_features"]]
    cols = ["date", "symbol", "eligible", "Raw Close", "adv20_rs_m", "entry_unbuyable",
            "donch_pos_252"] + feats + [f"fwd_ret_{h}" for h in HORIZONS]
    d = pd.read_parquet(os.path.join(HERE, "daily_research.parquet"),
                        columns=[c for c in dict.fromkeys(cols)])
    d["date"] = pd.to_datetime(d["date"])
    d = d[d["eligible"]].copy()
    d = d.sort_values(["date", "symbol"]).reset_index(drop=True)
    d["cost_bps"] = A.cost_bps_map(d["Raw Close"], HALF_SPREAD_BPS).astype(np.float64)
    print(f"rows {len(d):,}  dates {d.date.nunique():,}  feats {len(feats)}")

    dates = np.array(sorted(d["date"].unique()))
    start = int(np.searchsorted(dates, np.datetime64("2018-01-01")))
    blocks = np.array_split(dates[start:], N_BLOCKS)
    print(f"{len(blocks)} test blocks of ~{len(blocks[0])} dates from "
          f"{pd.Timestamp(blocks[0][0]).date()} to {pd.Timestamp(blocks[-1][-1]).date()}")

    X_all = rank_matrix(d, feats)
    print(f"rank matrix {X_all.shape} built in {time.time() - t0:.0f}s")

    rows, ic_rows, eq_rows = [], [], []
    for h in HORIZONS:
        y = f"fwd_ret_{h}"
        keep = d[y].notna().to_numpy()
        yv = xsec_demean(d, y)
        print(f"\n=== h={h}: {keep.sum():,} labelled rows ===")
        models = ["linear", "ridge", "lgbm", "xgb"]
        # treat the rule benchmark separately (its own column, no fitting)
        for bi, block in enumerate(blocks, start=1):
            t_start = pd.Timestamp(block[0])
            t_end = pd.Timestamp(block[-1])
            cut = t_start - pd.Timedelta(days=int(h * 1.6) + 5)
            tr_mask = (d["date"] < cut).to_numpy() & keep
            te_mask = ((d["date"] >= t_start) & (d["date"] <= t_end)).to_numpy() & keep
            n_tr = int(tr_mask.sum())
            if n_tr < 20000 or te_mask.sum() < 500:
                print(f"  block {bi}: skipped (train {n_tr})")
                continue
            Xtr, ytr = X_all[tr_mask], yv[tr_mask]
            Xte = X_all[te_mask]
            te = d.loc[te_mask]
            # ---- linear composite: sign fitted on training data only
            lin_w = Xtr.T @ np.where(np.isfinite(ytr), ytr, 0.0)
            pre_lin_tr = Xtr @ lin_w
            pre_lin_te = Xte @ lin_w
            # ---- gradient models
            for kind in models:
                t1 = time.time()
                if kind == "linear":
                    pred = pre_lin_te
                else:
                    pred, _ = fit_predict(kind, Xtr, ytr, Xte)
                st = book_stats(te, pred, y, h)
                # per-date rank IC
                tmp = te[["date", y]].copy()
                tmp["pred"] = pred
                tmp = tmp.dropna()
                ic = tmp.groupby("date").apply(
                    lambda g: g["pred"].corr(g[y], method="spearman")
                    if len(g) >= 20 else np.nan, include_groups=False)
                ic = ic.dropna()
                ist = L.summarize(ic, lags=h)
                rows.append({"model": kind, "horizon": h, "block": bi,
                             "test_start": t_start, "test_end": t_end,
                             "train_rows": n_tr, **st,
                             "ic": ist["mean"], "ic_t": ist["t"]})
                for dt, v in ic.items():
                    ic_rows.append({"model": kind, "horizon": h, "block": bi,
                                    "date": dt, "ic": v})
                print(f"  block {bi} {t_start.date()}: {kind:6s} "
                      f"IC {ist['mean']:+.3f} (t {ist['t']:+.1f})  "
                      f"net {st.get('net_bps', float('nan')):+7.1f}  "
                      f"ex {st.get('ex_advw_bps', float('nan')):+7.1f}  "
                      f"[{time.time() - t1:.0f}s]")
            # ---- rule benchmark
            pred = te["donch_pos_252"].fillna(0.0).to_numpy(dtype=np.float32)
            st = book_stats(te, pred, y, h)
            tmp = te[["date", y]].copy()
            tmp["pred"] = pred
            tmp = tmp.dropna()
            ic = tmp.groupby("date").apply(
                lambda g: g["pred"].corr(g[y], method="spearman")
                if len(g) >= 20 else np.nan, include_groups=False).dropna()
            ist = L.summarize(ic, lags=h)
            rows.append({"model": "donch", "horizon": h, "block": bi,
                         "test_start": t_start, "test_end": t_end,
                         "train_rows": n_tr, **st, "ic": ist["mean"], "ic_t": ist["t"]})
            print(f"  block {bi} {t_start.date()}: donch  IC {ist['mean']:+.3f} "
                  f"(t {ist['t']:+.1f})  net {st.get('net_bps', float('nan')):+7.1f}  "
                  f"ex {st.get('ex_advw_bps', float('nan')):+7.1f}")
            eq_rows.append({"model": "donch", "horizon": h, "block": bi,
                            "net_bps": st.get("net_bps", np.nan)})

    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(HERE, "model_results.csv"), index=False)
    pd.DataFrame(ic_rows).to_csv(os.path.join(HERE, "model_ic.csv"), index=False)

    # pooled summary per model x horizon
    agg = res.groupby(["model", "horizon"]).agg(
        blocks=("block", "size"),
        ic=("ic", "mean"), ic_mean_t=("ic_t", "mean"),
        net_bps=("net_bps", "mean"), ex_bps=("ex_advw_bps", "mean"),
        ex_t_mean=("ex_advw_t", "mean"),
        positive_blocks=("ex_advw_bps", lambda s: int((s > 0).sum())),
        ann_pct=("ann_pct", "mean")).reset_index()
    agg.to_csv(os.path.join(HERE, "model_summary.csv"), index=False)
    print("\npooled model summary:")
    print(agg.round(3).to_string(index=False))

    meta = {
        "rows": int(len(d)), "dates": int(d["date"].nunique()),
        "features": len(feats), "blocks": N_BLOCKS, "horizons": HORIZONS,
        "top_n": TOP_N, "half_spread_bps": HALF_SPREAD_BPS,
        "protocol": "expanding window, h-session purge, within-date rank features, "
                    "cross-sectionally demeaned target, no hyperparameter search",
        "lgbm_params": LGBM_PARAMS, "xgb_params": XGB_PARAMS,
        "runtime_s": round(time.time() - t0, 1),
    }
    L.write_json(os.path.join(HERE, "models_meta.json"), meta)
    print(f"\ndone in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
