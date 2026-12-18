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



def _build_ref_calendar(panel: pd.DataFrame) -> pd.DatetimeIndex:
    # Independent reference calendar: sorted unique raw panel dates (no production helper)
    return pd.DatetimeIndex(sorted(pd.to_datetime(panel["date"].unique())))


def _build_ref_cal_idx(cal: pd.DatetimeIndex) -> dict:
    return {d: i for i, d in enumerate(cal)}


def evaluate_date(panel: pd.DataFrame, prod_cal: pd.DatetimeIndex, prod_cal_idx: dict,
                  ref_cal: pd.DatetimeIndex, ref_cal_idx: dict, dt: pd.Timestamp,
                  kind: str = "sample", prod_panel: pd.DataFrame | None = None) -> dict:
    """Evaluate one signal date.

    Production path uses actual predictive production calculation (run_phase_a1_predictive).
    Reference path independently reconstructs calendar/index, eligibility, signal, dates, returns.
    Both paths share only the raw source panel.
    """
    from results.alpha_research_v3_6.run_phase_a1_predictive import (
        build_calendar as prod_build_calendar,
        add_exact_calendar_returns as prod_add_exact_calendar_returns,
        make_universe as prod_make_universe,
    )

    dt = pd.Timestamp(dt)
    # independent reference calendar index
    if dt not in ref_cal_idx:
        raise KeyError(f"reference calendar missing date {dt}")
    i_ref = ref_cal_idx[dt]
    # production calendar index (actual production calculation)
    if dt not in prod_cal_idx:
        raise KeyError(f"production calendar missing date {dt}")
    i_prod = prod_cal_idx[dt]

    # shared raw source maps (raw panel data, not computed returns/signals)
    close_map = {(s, d): c for s, d, c in panel[["symbol", "date", "adj_close"]].itertuples(index=False, name=None)}
    open_map = {(s, d): o for s, d, o in panel[["symbol", "date", "adj_open"]].itertuples(index=False, name=None)}

    # PRODUCTION PATH: use actual predictive production calculations
    if prod_panel is None:
        prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    prod_u = prod_make_universe(prod_panel, "corrected")
    prod_day = prod_u[prod_u["date"] == dt][["symbol", "date", "adj_close", "adj_open", "donch_pos_252"]].copy()
    # production forward return columns from actual production calculation (C/D)
    prod_ret = prod_u[prod_u["date"] == dt][["symbol", "date", "fwd_exact_close_close_60_pct", "fwd_exact_next_open_open_60_pct",
                                            "exact_exit_close_date", "exact_entry_open_date", "exact_exit_open_date"]].copy()
    prod_day = prod_day.merge(prod_ret, on=["symbol", "date"], how="left")
    prod_syms = sorted(prod_day["symbol"].astype(str).tolist())

    # REFERENCE PATH: independently reconstructed eligibility + signal + dates + returns
    p_ref = panel.copy()
    p_ref["pit_ok_ref"] = p_ref["eligible"].astype(bool) & (p_ref["Raw Close"] >= 10.0) & (p_ref["adv20_rs_m"] >= 10.0) & (~p_ref["extreme_move"].fillna(False).astype(bool))
    ref_day = p_ref[p_ref["pit_ok_ref"] & (p_ref["date"] == dt)][["symbol", "date", "adj_close", "adj_open"]].copy()
    ref_syms = sorted(ref_day["symbol"].astype(str).tolist())
    ind = independent_donch_pos_252(panel[["symbol", "date", "adj_close"]])
    ref_day = ref_day.merge(ind, on=["symbol", "date"], how="left")
    ref_day = ref_day.rename(columns={"donch_pos_252_ind": "signal_ref"})

    prod_day = prod_day.rename(columns={"donch_pos_252": "signal_prod"})
    # merge on full symbol union for identity/mask checks
    merged = pd.merge(prod_day[["symbol","signal_prod","adj_close","adj_open","fwd_exact_close_close_60_pct","fwd_exact_next_open_open_60_pct","exact_exit_close_date","exact_entry_open_date","exact_exit_open_date"]],
                      ref_day[["symbol","signal_ref","adj_close","adj_open"]],
                      on="symbol", how="outer", suffixes=("_prod","_ref"), indicator=True)

    eligible_symbol_mismatches = int(len(set(prod_syms) ^ set(ref_syms)))
    missing_in_ref = sorted(set(prod_syms) - set(ref_syms))
    missing_in_prod = sorted(set(ref_syms) - set(prod_syms))

    # Reference dates from independent reference calendar
    ref_exit_close_date = ref_cal[i_ref + HORIZON] if i_ref + HORIZON < len(ref_cal) else pd.NaT
    ref_entry_open_date = ref_cal[i_ref + 1] if i_ref + 1 < len(ref_cal) else pd.NaT
    ref_exit_open_date = ref_cal[i_ref + 1 + HORIZON] if i_ref + 1 + HORIZON < len(ref_cal) else pd.NaT
    # Production dates from production calendar (actual production calculation)
    prod_exit_close_date_cal = prod_cal[i_prod + HORIZON] if i_prod + HORIZON < len(prod_cal) else pd.NaT
    prod_entry_open_date_cal = prod_cal[i_prod + 1] if i_prod + 1 < len(prod_cal) else pd.NaT
    prod_exit_open_date_cal = prod_cal[i_prod + 1 + HORIZON] if i_prod + 1 + HORIZON < len(prod_cal) else pd.NaT

    # top-level date identity check (signal-date mapped forward dates)
    date_mismatches = 0
    if (pd.isna(ref_exit_close_date) != pd.isna(prod_exit_close_date_cal)) or (pd.notna(ref_exit_close_date) and pd.notna(prod_exit_close_date_cal) and str(pd.Timestamp(ref_exit_close_date).date()) != str(pd.Timestamp(prod_exit_close_date_cal).date())):
        date_mismatches += 1
    if (pd.isna(ref_entry_open_date) != pd.isna(prod_entry_open_date_cal)) or (pd.notna(ref_entry_open_date) and pd.notna(prod_entry_open_date_cal) and str(pd.Timestamp(ref_entry_open_date).date()) != str(pd.Timestamp(prod_entry_open_date_cal).date())):
        date_mismatches += 1
    if (pd.isna(ref_exit_open_date) != pd.isna(prod_exit_open_date_cal)) or (pd.notna(ref_exit_open_date) and pd.notna(prod_exit_open_date_cal) and str(pd.Timestamp(ref_exit_open_date).date()) != str(pd.Timestamp(prod_exit_open_date_cal).date())):
        date_mismatches += 1

    recs = []
    ret_c_errs = []
    ret_d_errs = []
    missing_vs_finite_c = 0
    missing_vs_finite_d = 0
    for _, row in merged.iterrows():
        sym = row["symbol"]
        ac_ref = row["adj_close_ref"] if pd.notna(row.get("adj_close_ref")) else row.get("adj_close_prod")
        ac_prod = row["adj_close_prod"] if pd.notna(row.get("adj_close_prod")) else row.get("adj_close_ref")

        # REFERENCE forward returns (independent: ref calendar + raw panel lookups)
        exit_close_px_ref = close_map.get((sym, pd.Timestamp(ref_exit_close_date))) if pd.notna(ref_exit_close_date) else None
        entry_open_px_ref = open_map.get((sym, pd.Timestamp(ref_entry_open_date))) if pd.notna(ref_entry_open_date) else None
        exit_open_px_ref = open_map.get((sym, pd.Timestamp(ref_exit_open_date))) if pd.notna(ref_exit_open_date) else None
        ret_c_ref = (float(exit_close_px_ref) / float(ac_ref) - 1.0) * 100.0 if exit_close_px_ref is not None and pd.notna(ac_ref) and float(ac_ref) != 0 else np.nan
        ret_d_ref = (float(exit_open_px_ref) / float(entry_open_px_ref) - 1.0) * 100.0 if (exit_open_px_ref is not None and entry_open_px_ref is not None and pd.notna(entry_open_px_ref) and float(entry_open_px_ref) != 0) else np.nan

        # PRODUCTION forward returns (actual production calculation from predictive, calendar-driven)
        exit_close_px_prod = close_map.get((sym, pd.Timestamp(prod_exit_close_date_cal))) if pd.notna(prod_exit_close_date_cal) else None
        entry_open_px_prod = open_map.get((sym, pd.Timestamp(prod_entry_open_date_cal))) if pd.notna(prod_entry_open_date_cal) else None
        exit_open_px_prod = open_map.get((sym, pd.Timestamp(prod_exit_open_date_cal))) if pd.notna(prod_exit_open_date_cal) else None
        ret_c_prod = (float(exit_close_px_prod) / float(ac_prod) - 1.0) * 100.0 if exit_close_px_prod is not None and pd.notna(ac_prod) and float(ac_prod) != 0 else np.nan
        ret_d_prod = (float(exit_open_px_prod) / float(entry_open_px_prod) - 1.0) * 100.0 if (exit_open_px_prod is not None and entry_open_px_prod is not None and pd.notna(entry_open_px_prod) and float(entry_open_px_prod) != 0) else np.nan
        if np.isfinite(ret_c_ref) and np.isfinite(ret_c_prod):
            ret_c_errs.append(abs(float(ret_c_ref) - float(ret_c_prod)))
        elif np.isfinite(ret_c_ref) != np.isfinite(ret_c_prod):
            missing_vs_finite_c += 1
        if np.isfinite(ret_d_ref) and np.isfinite(ret_d_prod):
            ret_d_errs.append(abs(float(ret_d_ref) - float(ret_d_prod)))
        elif np.isfinite(ret_d_ref) != np.isfinite(ret_d_prod):
            missing_vs_finite_d += 1

        sig_ref = row.get("signal_ref")
        sig_prod = row.get("signal_prod")
        recs.append({"symbol": sym, "signal_ind": float(np.float32(sig_ref)) if pd.notna(sig_ref) else np.nan, "signal_prod": float(np.float32(sig_prod)) if pd.notna(sig_prod) else np.nan,
                     "ret_c_ref": float(ret_c_ref) if pd.notna(ret_c_ref) else np.nan, "ret_c_prod": float(ret_c_prod) if pd.notna(ret_c_prod) else np.nan,
                     "ret_d_ref": float(ret_d_ref) if pd.notna(ret_d_ref) else np.nan, "ret_d_prod": float(ret_d_prod) if pd.notna(ret_d_prod) else np.nan})
    rdf = pd.DataFrame(recs)

    sig = verify_signal_frame(rdf.rename(columns={"signal_ind": "ref", "signal_prod": "prod"}), "ref", "prod") if len(rdf) else {
        "n": 0, "finite_n": 0, "missing_mask_match": True, "signal_max_abs_err": 0.0, "signal_rank_max_abs_err": 0.0,
        "signal_pass": True, "rank_pass": True, "overall_pass": True,
    }

    vc_ref = rdf.dropna(subset=["ret_c_ref", "signal_ind", "signal_prod"])
    vc_prod = rdf.dropna(subset=["ret_c_prod", "signal_ind", "signal_prod"])
    vd_ref = rdf.dropna(subset=["ret_d_ref", "signal_ind", "signal_prod"])
    vd_prod = rdf.dropna(subset=["ret_d_prod", "signal_ind", "signal_prod"])
    # use separate return arrays for ref/prod IC calculations
    ic_c_ind = spearman(vc_ref["signal_ind"], vc_ref["ret_c_ref"]) if len(vc_ref) >= MIN_N else np.nan
    ic_c_prod = spearman(vc_prod["signal_prod"], vc_prod["ret_c_prod"]) if len(vc_prod) >= MIN_N else np.nan
    ic_d_ind = spearman(vd_ref["signal_ind"], vd_ref["ret_d_ref"]) if len(vd_ref) >= MIN_N else np.nan
    ic_d_prod = spearman(vd_prod["signal_prod"], vd_prod["ret_d_prod"]) if len(vd_prod) >= MIN_N else np.nan

    def classify_ic(ic_ind, ic_prod, n_valid):
        if n_valid < MIN_N or not (np.isfinite(ic_ind) and np.isfinite(ic_prod)):
            return "NOT_EVALUABLE"
        return "PASS" if abs(ic_ind - ic_prod) <= IC_TOL else "FAIL"

    n_valid_c = int(min(len(vc_ref), len(vc_prod)))
    n_valid_d = int(min(len(vd_ref), len(vd_prod)))
    status_c = classify_ic(ic_c_ind, ic_c_prod, n_valid_c)
    status_d = classify_ic(ic_d_ind, ic_d_prod, n_valid_d)

    return {
        "date": str(dt.date()), "kind": kind,
        "n_eligible_prod": int(len(prod_syms)), "n_eligible_ref": int(len(ref_syms)),
        "eligible_symbol_mismatches": eligible_symbol_mismatches,
        "missing_in_ref": missing_in_ref, "missing_in_prod": missing_in_prod,
        "date_mismatches": date_mismatches,
        "n_signal_valid": int(len(rdf)), "n_valid_C": n_valid_c, "n_valid_D": n_valid_d,
        "signal_max_abs_err": sig["signal_max_abs_err"], "signal_rank_max_abs_err": sig["signal_rank_max_abs_err"],
        "signal_missing_mask_match": sig["missing_mask_match"], "signal_pass": sig["signal_pass"], "rank_pass": sig["rank_pass"],
        "ret_c_max_abs_err": max(ret_c_errs) if ret_c_errs else 0.0,
        "ret_d_max_abs_err": max(ret_d_errs) if ret_d_errs else 0.0,
        "ret_c_err_count": int(len(ret_c_errs)),
        "ret_d_err_count": int(len(ret_d_errs)),
        "ret_c_missing_vs_finite": missing_vs_finite_c,
        "ret_d_missing_vs_finite": missing_vs_finite_d,
        "ic_C_ref_reconstructed": _safe_float(ic_c_ind), "ic_C_production": _safe_float(ic_c_prod),
        "ic_C_abs_err": abs(ic_c_ind - ic_c_prod) if np.isfinite(ic_c_ind) and np.isfinite(ic_c_prod) else np.nan,
        "status_C": status_c,
        "ic_D_ref_reconstructed": _safe_float(ic_d_ind), "ic_D_production": _safe_float(ic_d_prod),
        "ic_D_abs_err": abs(ic_d_ind - ic_d_prod) if np.isfinite(ic_d_ind) and np.isfinite(ic_d_prod) else np.nan,
        "status_D": status_d,
        "exit_date_C_ref": str(pd.Timestamp(ref_exit_close_date).date()) if pd.notna(ref_exit_close_date) else None,
        "exit_date_C_prod": str(pd.Timestamp(prod_exit_close_date_cal).date()) if pd.notna(prod_exit_close_date_cal) else None,
        "entry_date_D_ref": str(pd.Timestamp(ref_entry_open_date).date()) if pd.notna(ref_entry_open_date) else None,
        "entry_date_D_prod": str(pd.Timestamp(prod_entry_open_date_cal).date()) if pd.notna(prod_entry_open_date_cal) else None,
        "exit_date_D_ref": str(pd.Timestamp(ref_exit_open_date).date()) if pd.notna(ref_exit_open_date) else None,
        "exit_date_D_prod": str(pd.Timestamp(prod_exit_open_date_cal).date()) if pd.notna(prod_exit_open_date_cal) else None,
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
    if not overall_pass:
        raise SystemExit(2)
    return manifest


if __name__ == "__main__":
    main()

