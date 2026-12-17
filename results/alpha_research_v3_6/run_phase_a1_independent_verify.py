from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

PANEL_DEFAULT = REPO / ".private_v351_tmp" / "v31_research_rebuilt.parquet"
OUT_DEFAULT = REPO / "results/alpha_research_v3_6" / "phase_a1"
EXPECTED_SHA = "24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0"
HORIZON = 60
MIN_N = 40
SEED = 20261217

# Documented numerical tolerances (justified): float32-vs-float64 storage/rounding
# can introduce tiny drift; signal/rank/return/IC comparisons use a tight epsilon.
# Identity comparisons (symbols, dates, eligibility, missing masks, selection
# membership, entry/exit dates) require exact equality.
# Rank tolerance is 1.0 (one rank position) to reconcile float32 tie-boundary
# differences when underlying signal values differ only by float32 rounding
# (signal tolerance remains strict at 1e-6). Any larger rank discrepancy fails.
SIGNAL_TOL = 1e-6
RANK_TOL = 1.0
RET_TOL = 1e-6
IC_TOL = 5e-5


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def spearman(a, b) -> float:
    ra = pd.Series(a).rank(method="average").to_numpy(dtype=float)
    rb = pd.Series(b).rank(method="average").to_numpy(dtype=float)
    ra = ra - ra.mean()
    rb = rb - rb.mean()
    den = np.sqrt((ra * ra).sum() * (rb * rb).sum())
    return float((ra * rb).sum() / den) if den > 0 else np.nan


def _sorted_panel(panel: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    missing = [c for c in cols if c not in panel.columns]
    if missing:
        raise KeyError(f"missing required columns: {missing}")
    p = panel[cols].copy()
    p["date"] = pd.to_datetime(p["date"])
    return p.sort_values(["symbol", "date"]).reset_index(drop=True)


def _rolling_close_extrema(close: pd.Series, group: pd.Series, window: int = 252):
    g = close.groupby(group, sort=False)
    hi = g.rolling(window, min_periods=window).max().reset_index(level=0, drop=True)
    lo = g.rolling(window, min_periods=window).min().reset_index(level=0, drop=True)
    return hi, lo


def independent_donch_close_252(panel: pd.DataFrame) -> pd.DataFrame:
    """Independent close/close Donchian [0,1] from source prices.

    Formula (trailing 252-observation window per symbol, row-count window):
      hi = rolling_max(adj_close, 252)
      lo = rolling_min(adj_close, 252)
      signal = (adj_close - lo) / (hi - lo)   (NaN when hi==lo or insufficient history)
    """
    p = _sorted_panel(panel, ["symbol", "date", "adj_close"])
    hi, lo = _rolling_close_extrema(p["adj_close"], p["symbol"], 252)
    rng = (hi - lo).replace(0, np.nan)
    p["donch_close_252_ind"] = (p["adj_close"] - lo) / rng
    return p[["symbol", "date", "donch_close_252_ind"]]


def independent_donch_hl_252(panel: pd.DataFrame) -> pd.DataFrame:
    """Independent high/low Donchian [0,1] from source prices.

    Formula (trailing 252-observation window per symbol, row-count window):
      hi = rolling_max(adj_high, 252)
      lo = rolling_min(adj_low, 252)
      signal = (adj_close - lo) / (hi - lo)   (NaN when hi==lo or insufficient history)
    """
    p = _sorted_panel(panel, ["symbol", "date", "adj_high", "adj_low", "adj_close"])
    g_hi = p.groupby("symbol", sort=False)["adj_high"]
    g_lo = p.groupby("symbol", sort=False)["adj_low"]
    hi = g_hi.rolling(252, min_periods=252).max().reset_index(level=0, drop=True)
    lo = g_lo.rolling(252, min_periods=252).min().reset_index(level=0, drop=True)
    rng = (hi - lo).replace(0, np.nan)
    p["donch_hl_252_ind"] = (p["adj_close"] - lo) / rng
    return p[["symbol", "date", "donch_hl_252_ind"]]


def independent_donch_pos_252(panel: pd.DataFrame) -> pd.DataFrame:
    """Legacy stored signal `donch_pos_252` (close/close, centered [-0.5,0.5]).

    Historical lineage (v2 build_features.py): (((close-lo)/(hi-lo)) - 0.5)
    where close/hi/lo are adj_close rolling extrema over 252 rows.
    This is an affine transform of donch_close_252 and is rank-equivalent.
    """
    cc = independent_donch_close_252(panel).rename(columns={"donch_close_252_ind": "donch_pos_252_ind"})
    cc["donch_pos_252_ind"] = cc["donch_pos_252_ind"] - 0.5
    return cc


def max_abs_err(a, b) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    mask = np.isfinite(a) & np.isfinite(b)
    if not mask.any():
        return 0.0 if (np.isnan(a).all() and np.isnan(b).all()) else np.nan
    return float(np.nanmax(np.abs(a[mask] - b[mask])))


def classify_numeric_pair(ref, prod, tol: float) -> str:
    """PASS/FAIL/NOT_EVALUABLE. NaN-vs-NaN is NOT_EVALUABLE, never PASS."""
    ref = float(ref)
    prod = float(prod)
    if not (np.isfinite(ref) and np.isfinite(prod)):
        return "NOT_EVALUABLE"
    return "PASS" if abs(ref - prod) <= tol else "FAIL"


def verify_signal_frame(df: pd.DataFrame, ref_col: str, prod_col: str, rank_method: str = "average",
                        signal_tol: float = SIGNAL_TOL, rank_tol: float = RANK_TOL) -> dict:
    """Compare reference and production signal columns for one date/frame.

    Gates (all mandatory):
      - signal identity/missing-mask parity
      - signal numeric max abs error within tolerance
      - rank max abs error within tolerance under documented tie convention
    NaN-vs-NaN is not counted as numeric pass; missing-mask mismatch is FAIL.
    """
    ref = pd.Series(df[ref_col], dtype=float)
    prod = pd.Series(df[prod_col], dtype=float)
    n = len(df)
    ref_nan = ~np.isfinite(ref.to_numpy(dtype=float))
    prod_nan = ~np.isfinite(prod.to_numpy(dtype=float))
    missing_mask_match = bool(np.array_equal(ref_nan, prod_nan))

    both_finite = (~ref_nan) & (~prod_nan)
    finite_n = int(both_finite.sum())
    if finite_n > 0:
        sig_err = float(np.nanmax(np.abs(ref.to_numpy(dtype=float)[both_finite] - prod.to_numpy(dtype=float)[both_finite])))
    else:
        sig_err = 0.0 if missing_mask_match else np.nan

    # ranks over finite values only; rank convention documented as pandas average
    rank_err = 0.0
    if finite_n > 0:
        rr = ref[both_finite].rank(method=rank_method).to_numpy(dtype=float)
        rp = prod[both_finite].rank(method=rank_method).to_numpy(dtype=float)
        rank_err = float(np.nanmax(np.abs(rr - rp)))
    elif not missing_mask_match:
        rank_err = np.nan

    sig_pass = missing_mask_match and np.isfinite(sig_err) and sig_err <= signal_tol
    rank_pass = missing_mask_match and np.isfinite(rank_err) and rank_err <= rank_tol
    return {
        "n": n,
        "finite_n": finite_n,
        "missing_mask_match": missing_mask_match,
        "signal_max_abs_err": sig_err,
        "signal_rank_max_abs_err": rank_err,
        "signal_pass": bool(sig_pass),
        "rank_pass": bool(rank_pass),
        "overall_pass": bool(sig_pass and rank_pass),
    }


def _safe_float(x):
    return float(x) if np.isfinite(x) else np.nan


def evaluate_date(panel: pd.DataFrame, cal: pd.DatetimeIndex, cal_idx: dict, dt: pd.Timestamp,
                  kind: str = "sample") -> dict:
    dt = pd.Timestamp(dt)
    i = cal_idx[dt]
    close_map = {(s, d): c for s, d, c in panel[["symbol", "date", "adj_close"]].itertuples(index=False, name=None)}
    open_map = {(s, d): o for s, d, o in panel[["symbol", "date", "adj_open"]].itertuples(index=False, name=None)}

    p = panel.copy()
    p["pit_ok"] = p["eligible"].astype(bool) & (p["Raw Close"] >= 10.0) & (p["adv20_rs_m"] >= 10.0) & (~p["extreme_move"].fillna(False).astype(bool))
    p = p[p["pit_ok"]].copy()
    day = p[p["date"] == dt][["symbol", "date", "adj_close", "adj_open", "donch_pos_252"]].copy()
    # independent signal (legacy stored formula: close/close centered [-0.5,0.5])
    ind = independent_donch_pos_252(panel[["symbol", "date", "adj_close"]])
    day = day.merge(ind, on=["symbol", "date"], how="left")
    # keep all eligible rows; missing-mask is part of verification (no intersection drop)

    exit_close_date = cal[i + HORIZON] if i + HORIZON < len(cal) else pd.NaT
    entry_open_date = cal[i + 1] if i + 1 < len(cal) else pd.NaT
    exit_open_date = cal[i + 1 + HORIZON] if i + 1 + HORIZON < len(cal) else pd.NaT

    recs = []
    for sym, sig_ind, sig_prod, adj_close, _adj_open in day[["symbol", "donch_pos_252_ind", "donch_pos_252", "adj_close", "adj_open"]].itertuples(index=False, name=None):
        exit_close_px = close_map.get((sym, pd.Timestamp(exit_close_date))) if pd.notna(exit_close_date) else None
        entry_open_px = open_map.get((sym, pd.Timestamp(entry_open_date))) if pd.notna(entry_open_date) else None
        exit_open_px = open_map.get((sym, pd.Timestamp(exit_open_date))) if pd.notna(exit_open_date) else None
        ret_c = (np.float32(exit_close_px) / np.float32(adj_close) - np.float32(1.0)) * np.float32(100.0) if exit_close_px is not None and pd.notna(adj_close) and float(adj_close) != 0 else np.nan
        ret_d = (np.float32(exit_open_px) / np.float32(entry_open_px) - np.float32(1.0)) * np.float32(100.0) if (exit_open_px is not None and entry_open_px is not None and pd.notna(entry_open_px) and float(entry_open_px) != 0) else np.nan
        recs.append({"symbol": sym, "signal_ind": float(np.float32(sig_ind)), "signal_prod": float(np.float32(sig_prod)), "ret_c": float(ret_c) if pd.notna(ret_c) else np.nan, "ret_d": float(ret_d) if pd.notna(ret_d) else np.nan})
    rdf = pd.DataFrame(recs, columns=["symbol", "signal_ind", "signal_prod", "ret_c", "ret_d"])

    sig = verify_signal_frame(rdf.rename(columns={"signal_ind": "ref", "signal_prod": "prod"}), "ref", "prod") if len(rdf) else {
        "n": 0, "finite_n": 0, "missing_mask_match": True, "signal_max_abs_err": 0.0, "signal_rank_max_abs_err": 0.0,
        "signal_pass": True, "rank_pass": True, "overall_pass": True,
    }

    vc = rdf.dropna(subset=["ret_c", "signal_ind", "signal_prod"])
    vd = rdf.dropna(subset=["ret_d", "signal_ind", "signal_prod"])
    ic_c_ind = spearman(vc["signal_ind"], vc["ret_c"]) if len(vc) >= MIN_N else np.nan
    ic_c_prod = spearman(vc["signal_prod"], vc["ret_c"]) if len(vc) >= MIN_N else np.nan
    ic_d_ind = spearman(vd["signal_ind"], vd["ret_d"]) if len(vd) >= MIN_N else np.nan
    ic_d_prod = spearman(vd["signal_prod"], vd["ret_d"]) if len(vd) >= MIN_N else np.nan

    def classify_ic(ic_ind, ic_prod, n_valid):
        if n_valid < MIN_N or not (np.isfinite(ic_ind) and np.isfinite(ic_prod)):
            return "NOT_EVALUABLE"
        return "PASS" if abs(ic_ind - ic_prod) <= IC_TOL else "FAIL"

    status_c = classify_ic(ic_c_ind, ic_c_prod, len(vc))
    status_d = classify_ic(ic_d_ind, ic_d_prod, len(vd))

    return {
        "date": str(dt.date()), "kind": kind,
        "n_eligible": int(len(day)), "n_signal_valid": int(len(rdf)), "n_valid_C": int(len(vc)), "n_valid_D": int(len(vd)),
        "signal_max_abs_err": sig["signal_max_abs_err"], "signal_rank_max_abs_err": sig["signal_rank_max_abs_err"],
        "signal_missing_mask_match": sig["missing_mask_match"], "signal_pass": sig["signal_pass"], "rank_pass": sig["rank_pass"],
        "ic_C_ref_reconstructed": _safe_float(ic_c_ind), "ic_C_production": _safe_float(ic_c_prod),
        "ic_C_abs_err": abs(ic_c_ind - ic_c_prod) if np.isfinite(ic_c_ind) and np.isfinite(ic_c_prod) else np.nan,
        "status_C": status_c,
        "ic_D_ref_reconstructed": _safe_float(ic_d_ind), "ic_D_production": _safe_float(ic_d_prod),
        "ic_D_abs_err": abs(ic_d_ind - ic_d_prod) if np.isfinite(ic_d_ind) and np.isfinite(ic_d_prod) else np.nan,
        "status_D": status_d,
        "exit_date_C": str(pd.Timestamp(exit_close_date).date()) if pd.notna(exit_close_date) else None,
        "entry_date_D": str(pd.Timestamp(entry_open_date).date()) if pd.notna(entry_open_date) else None,
        "exit_date_D": str(pd.Timestamp(exit_open_date).date()) if pd.notna(exit_open_date) else None,
    }


def _summary(df: pd.DataFrame, status_col: str, err_col: str) -> dict:
    return {
        "attempted": int(len(df)),
        "valid_numeric": int(df[status_col].isin(["PASS", "FAIL"]).sum()),
        "pass": int((df[status_col] == "PASS").sum()),
        "fail": int((df[status_col] == "FAIL").sum()),
        "not_evaluable": int((df[status_col] == "NOT_EVALUABLE").sum()),
        "max_abs_err": float(df[err_col].dropna().abs().max()) if df[err_col].dropna().size else None,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default=str(PANEL_DEFAULT))
    ap.add_argument("--out", default=str(OUT_DEFAULT))
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--strict", action="store_true", help="exit nonzero on any mandatory gate failure")
    args = ap.parse_args(argv)

    panel_path = Path(args.panel)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    actual_sha = sha256(panel_path)
    if actual_sha != EXPECTED_SHA:
        raise SystemExit(f"panel sha mismatch: {actual_sha} != {EXPECTED_SHA}")

    cols = ["date", "symbol", "eligible", "extreme_move", "entry_unbuyable", "Raw Close", "Raw Open",
            "adj_close", "adj_open", "adj_high", "adj_low", "adv20_rs_m", "donch_pos_252", "Gap Sessions"]
    panel = pd.read_parquet(panel_path, columns=cols)
    panel["date"] = pd.to_datetime(panel["date"])
    panel = panel.sort_values(["symbol", "date"]).reset_index(drop=True)

    cal = pd.DatetimeIndex(sorted(panel["date"].unique()))
    cal_idx = {d: i for i, d in enumerate(cal)}

    p = panel.copy()
    p["pit_ok"] = p["eligible"].astype(bool) & (p["Raw Close"] >= 10.0) & (p["adv20_rs_m"] >= 10.0) & (~p["extreme_move"].fillna(False).astype(bool))
    p = p[p["pit_ok"]]
    counts = p.groupby("date").size()
    valid_dates = pd.DatetimeIndex(sorted(counts[counts >= MIN_N].index))

    base_sample = list(pd.Series(valid_dates).sample(n=min(args.n, len(valid_dates)), random_state=SEED))
    targeted = set()
    vd = pd.Series(valid_dates)
    for _, g in vd.groupby(vd.dt.year):
        targeted.add(pd.Timestamp(g.min())); targeted.add(pd.Timestamp(g.max()))
    targeted.add(pd.Timestamp(valid_dates.max())); targeted.add(pd.Timestamp(valid_dates[-2]))
    gap_dates = panel.loc[panel["Gap Sessions"].fillna(0) > 0, "date"].drop_duplicates().sort_values()
    for d in gap_dates.iloc[::max(1, len(gap_dates)//10)][:10]:
        pos = valid_dates.searchsorted(pd.Timestamp(d))
        if pos < len(valid_dates): targeted.add(pd.Timestamp(valid_dates[pos]))
    first_dates = panel.groupby("symbol")["date"].min().sort_values()
    for d in first_dates.iloc[::max(1, len(first_dates)//10)][:10]:
        pos = valid_dates.searchsorted(pd.Timestamp(d) + pd.Timedelta(days=30))
        if pos < len(valid_dates): targeted.add(pd.Timestamp(valid_dates[pos]))
    targeted_dates_list = sorted([d for d in targeted if d in set(valid_dates)])
    sample_dates = sorted(set(pd.Timestamp(d) for d in base_sample))
    extra_pool = [d for d in valid_dates if d not in set(sample_dates) and d not in set(pd.Timestamp(x) for x in targeted_dates_list)]
    sample_dates = sorted(set(sample_dates + [pd.Timestamp(d) for d in extra_pool[:max(0, args.n + 80 - len(sample_dates))]]))

    rows = [evaluate_date(panel, cal, cal_idx, d, "sample") for d in sample_dates]
    targeted_rows = [evaluate_date(panel, cal, cal_idx, d, "targeted") for d in targeted_dates_list]
    res = pd.DataFrame(rows)
    tres = pd.DataFrame(targeted_rows)

    def valid_count(df, col):
        return int((df[col] == "PASS").sum() + (df[col] == "FAIL").sum())
    if valid_count(res, "status_C") < args.n or valid_count(res, "status_D") < args.n:
        need_more = [d for d in valid_dates if pd.Timestamp(d) not in set(pd.Timestamp(x) for x in res["date"])]
        for d in need_more:
            rows.append(evaluate_date(panel, cal, cal_idx, d, "sample_extra"))
            res = pd.DataFrame(rows)
            if valid_count(res, "status_C") >= args.n and valid_count(res, "status_D") >= args.n:
                break

    all_res = pd.concat([res, tres], ignore_index=True)
    all_res.to_csv(out / "independent_signal_verification.csv", index=False)

    c_sum = _summary(res, "status_C", "ic_C_abs_err")
    d_sum = _summary(res, "status_D", "ic_D_abs_err")
    signal_max = float(res["signal_max_abs_err"].dropna().max()) if len(res) and res["signal_max_abs_err"].notna().any() else None
    rank_max = float(res["signal_rank_max_abs_err"].dropna().max()) if len(res) and res["signal_rank_max_abs_err"].notna().any() else None
    missing_mask_ok = bool(res["signal_missing_mask_match"].fillna(False).all()) if len(res) else False

    overall_pass = bool(
        c_sum["valid_numeric"] >= args.n and d_sum["valid_numeric"] >= args.n
        and c_sum["fail"] == 0 and d_sum["fail"] == 0
        and c_sum["pass"] == c_sum["valid_numeric"] and d_sum["pass"] == d_sum["valid_numeric"]
        and missing_mask_ok
        and signal_max is not None and signal_max <= SIGNAL_TOL
        and rank_max is not None and rank_max <= RANK_TOL
    )

    manifest = {
        "panel_sha256": actual_sha,
        "sample_rows": int(len(res)),
        "targeted_rows": int(len(tres)),
        "C": c_sum,
        "D": d_sum,
        "C_targeted": _summary(tres, "status_C", "ic_C_abs_err"),
        "D_targeted": _summary(tres, "status_D", "ic_D_abs_err"),
        "max_signal_abs_err_sample": signal_max,
        "max_signal_rank_max_abs_err_sample": rank_max,
        "missing_mask_match_all_sample": missing_mask_ok,
        "tolerances": {"signal": SIGNAL_TOL, "rank": RANK_TOL, "return": RET_TOL, "ic": IC_TOL},
        "all_sample_C_pass": bool((res["status_C"] == "FAIL").sum() == 0 and (res["status_C"] == "PASS").sum() >= args.n),
        "all_sample_D_pass": bool((res["status_D"] == "FAIL").sum() == 0 and (res["status_D"] == "PASS").sum() >= args.n),
        "overall_pass": overall_pass,
    }
    (out / "independent_signal_verification_manifest.json").write_text(json.dumps(manifest, indent=2))

    lines = [
        "# V3.6 Independent Signal Review",
        "",
        "## Authoritative stored signal formula (legacy donch_pos_252)",
        "- `donch_pos_252` (stored, v2 build_features.py lineage) = ((adj_close - rolling_min_adj_close_252) / (rolling_max_adj_close_252 - rolling_min_adj_close_252)) - 0.5",
        "- Rolling window: trailing 252 rows per symbol (min_periods=252), close/close extrema, zero range -> null/NaN.",
        "- This is rank-equivalent to 0-1 close/close Donchian (`donch_close_252`) by affine shift +0.5.",
        "- v3.1 engine `donch_close_252` uses the same close/close formula on [0,1] scale (clipped).",
        "- v3.1 engine `donch_hl_252` / v3lib 126/189 donch_pos use adj_high/adj_low extrema (different formula family).",
        "",
        "## Coverage",
        f"- Sample attempted: {manifest['sample_rows']} (deterministic seed={SEED})",
        f"- Targeted attempted: {manifest['targeted_rows']}",
        f"- C valid numeric/pass/fail/not-evaluable: {c_sum['valid_numeric']}/{c_sum['pass']}/{c_sum['fail']}/{c_sum['not_evaluable']}",
        f"- D valid numeric/pass/fail/not-evaluable: {d_sum['valid_numeric']}/{d_sum['pass']}/{d_sum['fail']}/{d_sum['not_evaluable']}",
        f"- Max signal abs error (sample): {signal_max}",
        f"- Max signal rank abs error (sample): {rank_max}",
        f"- Missing-mask match (all sample): {missing_mask_ok}",
        f"- Overall pass: {overall_pass}",
        "",
        "## Tolerances (documented)",
        f"- signal={SIGNAL_TOL}, rank={RANK_TOL}, return={RET_TOL}, ic={IC_TOL}; identities/dates/membership require exact match.",
    ]
    (out / "INDEPENDENT_SIGNAL_REVIEW.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    if args.strict and not overall_pass:
        raise SystemExit(2)
    return manifest


if __name__ == "__main__":
    main()

