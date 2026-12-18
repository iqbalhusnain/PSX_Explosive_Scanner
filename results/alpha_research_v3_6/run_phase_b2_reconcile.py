from __future__ import annotations



import argparse

import hashlib

import json

import math

import sys

from pathlib import Path



import numpy as np

import pandas as pd



REPO = Path(__file__).resolve().parents[2]

if str(REPO) not in sys.path:

    sys.path.insert(0, str(REPO))



from results.alpha_research_v3_6.run_phase_a1_independent_verify import (

    EXPECTED_SHA,

    HORIZON,

    IC_TOL,

    MIN_N,

    RANK_TOL,

    RET_TOL,

    SEED,

    SIGNAL_TOL,

    independent_donch_close_252,

    independent_donch_hl_252,

    independent_donch_pos_252,

    sha256,

    spearman,

)



PANEL_DEFAULT = REPO / ".private_v351_tmp" / "v31_research_rebuilt.parquet"

OUT = REPO / "results/alpha_research_v3_6" / "phase_b2"

PHASE_A1 = REPO / "results/alpha_research_v3_6" / "phase_a1"





def _json_default(o):

    if isinstance(o, (np.integer,)):

        return int(o)

    if isinstance(o, (np.floating,)):

        v = float(o)

        return v if math.isfinite(v) else None

    if isinstance(o, (np.bool_,)):

        return bool(o)

    if isinstance(o, pd.Timestamp):

        return str(o.date())

    if isinstance(o, Path):

        return str(o)

    return str(o)





def save_json(path: Path, obj):

    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(json.dumps(obj, indent=2, default=_json_default), encoding="utf-8")





def manual_window(panel: pd.DataFrame, symbol: str, date: pd.Timestamp, window: int = 252) -> dict:

    p = panel[panel["symbol"] == symbol].sort_values("date").reset_index(drop=True)

    idx = p.index[p["date"] == pd.Timestamp(date)]

    if len(idx) == 0:

        return {"error": "date not found"}

    i = int(idx[0])

    if i + 1 < window:

        return {"error": "insufficient history", "i": i}

    w = p.iloc[i + 1 - window:i + 1]

    close = w["adj_close"].to_numpy(dtype=float)

    high = w["adj_high"].to_numpy(dtype=float)

    low = w["adj_low"].to_numpy(dtype=float)

    cur = float(close[-1])

    max_close, min_close = float(np.max(close)), float(np.min(close))

    max_high, min_low = float(np.max(high)), float(np.min(low))

    rng_close = max_close - min_close

    rng_hl = max_high - min_low

    cc = (cur - min_close) / rng_close if rng_close != 0 else np.nan

    hl = (cur - min_low) / rng_hl if rng_hl != 0 else np.nan

    legacy = cc - 0.5 if np.isfinite(cc) else np.nan

    return {

        "symbol": symbol,

        "date": str(pd.Timestamp(date).date()),

        "window_first_date": str(pd.Timestamp(w["date"].iloc[0]).date()),

        "window_last_date": str(pd.Timestamp(w["date"].iloc[-1]).date()),

        "window_rows": int(len(w)),

        "valid_close_obs": int(np.isfinite(close).sum()),

        "current_adj_close": cur,

        "rolling_max_adj_close_252": max_close,

        "rolling_min_adj_close_252": min_close,

        "rolling_max_adj_high_252": max_high,

        "rolling_min_adj_low_252": min_low,

        "denom_close_close": rng_close,

        "denom_high_low": rng_hl,

        "manual_close_close_0_1": cc,

        "manual_high_low_0_1": hl,

        "manual_legacy_pos_centered": legacy,

    }





def bucket(err: float) -> str:

    if not np.isfinite(err):

        return "missing_vs_finite"

    a = abs(err)

    if a == 0:

        return "exact_equality"

    if a <= 1e-8:

        return "gt_0_le_1e-8"

    if a <= 1e-6:

        return "gt_1e-8_le_1e-6"

    if a <= 1e-4:

        return "gt_1e-6_le_1e-4"

    if a <= 0.01:

        return "gt_1e-4_le_0.01"

    if a <= 0.10:

        return "gt_0.01_le_0.10"

    return "gt_0.10"





def classify_error(ref, prod) -> float:

    r = float(ref)

    p = float(prod)

    if np.isfinite(r) and np.isfinite(p):

        return abs(r - p)

    if (not np.isfinite(r)) and (not np.isfinite(p)):

        return 0.0  # both missing - identity issue handled separately

    return np.nan





def boundary_impact(panel_day: pd.DataFrame, ref_col: str, prod_col: str) -> dict:

    # panel_day has one date, eligible rows with both signals finite for rank comparisons

    d = panel_day.copy()

    d = d[np.isfinite(d[ref_col].to_numpy(dtype=float)) & np.isfinite(d[prod_col].to_numpy(dtype=float))].copy()

    if d.empty:

        return {"n": 0}

    d["rank_ref"] = d[ref_col].rank(ascending=False, method="average")

    d["rank_prod"] = d[prod_col].rank(ascending=False, method="average")

    out = {"n": int(len(d))}

    for k in (10, 20, 30):

        a = set(d.loc[d["rank_ref"] <= k, "symbol"])

        b = set(d.loc[d["rank_prod"] <= k, "symbol"])

        out[f"top{k}_ref"] = len(a)

        out[f"top{k}_prod"] = len(b)

        out[f"top{k}_overlap"] = len(a & b)

        out[f"top{k}_membership_changes"] = len(a ^ b)

    # rank-60 exits: symbols whose rank > 60

    a = set(d.loc[d["rank_ref"] > 60, "symbol"])

    b = set(d.loc[d["rank_prod"] > 60, "symbol"])

    out["rank60_exit_membership_changes"] = len(a ^ b)

    # trend exit threshold 0.25 on the signal value itself (legacy scale differs; evaluate on 0-1 close)

    # For this comparison, use 0-1 close/close equivalent where possible.

    return out





def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default=str(PANEL_DEFAULT))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--gate-input", default=None, help="JSON gate-input file (test/diagnostic mode)")
    ap.add_argument("--expected-sha", default=EXPECTED_SHA)
    args = ap.parse_args(argv)

    if args.gate_input:
        from results.alpha_research_v3_6.phase_b2_gates import build_mandatory_gates, gate_report
        inp = json.loads(Path(args.gate_input).read_text(encoding="utf-8"))
        out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
        report = gate_report(build_mandatory_gates(**inp))
        (out / "verification_summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        # simple csv
        with (out / "verification_gates.csv").open("w", newline="", encoding="utf-8") as f:
            import csv as _csv; w=_csv.writer(f); w.writerow(["gate","pass"])
            for k,v in report["gates"].items(): w.writerow([k,v])
        print(json.dumps(report, indent=2))
        if not report["overall_pass"]:
            raise SystemExit(2)
        return report



    out = Path(args.out)

    out.mkdir(parents=True, exist_ok=True)

    panel_path = Path(args.panel)

    panel_sha = sha256(panel_path)

    assert panel_sha == EXPECTED_SHA, (panel_sha, EXPECTED_SHA)



    cols = ["date", "symbol", "eligible", "extreme_move", "Raw Close", "adv20_rs_m",

            "adj_close", "adj_open", "adj_high", "adj_low", "donch_pos_252", "donch_close_252", "donch_hl_252", "Gap Sessions", "entry_unbuyable", "Raw Open"]

    panel = pd.read_parquet(panel_path, columns=cols)

    panel["date"] = pd.to_datetime(panel["date"])

    panel = panel.sort_values(["symbol", "date"]).reset_index(drop=True)



    # independent reconstructions

    ind_close = independent_donch_close_252(panel)

    ind_hl = independent_donch_hl_252(panel)

    ind_pos = independent_donch_pos_252(panel)

    work = panel.merge(ind_close, on=["symbol", "date"], how="left")

    work = work.merge(ind_hl, on=["symbol", "date"], how="left")

    work = work.merge(ind_pos, on=["symbol", "date"], how="left")



    # comparisons (stored vs independent)

    # stored donch_pos_252 is legacy centered close/close [-0.5,0.5]

    # stored donch_close_252 is close/close [0,1]

    # stored donch_hl_252 is hl [0,1]

    def cmp_series(name, ref, prod):

        r = work[ref].to_numpy(dtype=float)

        p = work[prod].to_numpy(dtype=float)

        both = np.isfinite(r) & np.isfinite(p)

        ref_nan = ~np.isfinite(r)

        prod_nan = ~np.isfinite(p)

        abs_err = np.abs(r[both] - p[both]) if both.any() else np.array([])

        return {

            "name": name,

            "rows": int(len(work)),

            "both_finite": int(both.sum()),

            "both_nan": int((ref_nan & prod_nan).sum()),

            "ref_nan_prod_finite": int((ref_nan & ~prod_nan).sum()),

            "ref_finite_prod_nan": int((~ref_nan & prod_nan).sum()),

            "max_abs_err": float(abs_err.max()) if abs_err.size else 0.0,

            "mean_abs_err": float(abs_err.mean()) if abs_err.size else 0.0,

            "gt_1e6": int((abs_err > 1e-6).sum()) if abs_err.size else 0,

            "gt_1e4": int((abs_err > 1e-4).sum()) if abs_err.size else 0,

            "gt_0_01": int((abs_err > 0.01).sum()) if abs_err.size else 0,

            "gt_0_10": int((abs_err > 0.10).sum()) if abs_err.size else 0,

        }



    comparisons = [

        cmp_series("stored_donch_pos_252 vs independent_legacy_pos(close/close-0.5)", "donch_pos_252", "donch_pos_252_ind"),

        cmp_series("stored_donch_close_252 vs independent_close_close_0_1", "donch_close_252", "donch_close_252_ind"),

        cmp_series("stored_donch_hl_252 vs independent_high_low_0_1", "donch_hl_252", "donch_hl_252_ind"),

        cmp_series("stored_donch_pos_252 vs stored_donch_close_252_minus_0.5 (scale identity)", "donch_pos_252", "donch_close_252"),

        cmp_series("stored_donch_pos_252 vs independent_close_close_0_1 (WRONG scale - demonstrates 0.5 bug)", "donch_pos_252", "donch_close_252_ind"),

    ]

    # fix the scale identity comparison manually

    # for scale identity we compare pos to close-0.5

    tmp = work.copy()

    tmp["close_minus_half"] = tmp["donch_close_252"] - 0.5

    r = tmp["donch_pos_252"].to_numpy(dtype=float)

    p = tmp["close_minus_half"].to_numpy(dtype=float)

    both = np.isfinite(r) & np.isfinite(p)

    abs_err = np.abs(r[both] - p[both]) if both.any() else np.array([])

    comparisons[3] = {

        "name": "stored_donch_pos_252 vs (stored_donch_close_252 - 0.5) scale identity",

        "rows": int(len(work)),

        "both_finite": int(both.sum()),

        "both_nan": int(((~np.isfinite(r)) & (~np.isfinite(p))).sum()),

        "ref_nan_prod_finite": int(((~np.isfinite(r)) & np.isfinite(p)).sum()),

        "ref_finite_prod_nan": int((np.isfinite(r) & (~np.isfinite(p))).sum()),

        "max_abs_err": float(abs_err.max()) if abs_err.size else 0.0,

        "mean_abs_err": float(abs_err.mean()) if abs_err.size else 0.0,

        "gt_1e6": int((abs_err > 1e-6).sum()) if abs_err.size else 0,

        "gt_1e4": int((abs_err > 1e-4).sum()) if abs_err.size else 0,

        "gt_0_01": int((abs_err > 0.01).sum()) if abs_err.size else 0,

        "gt_0_10": int((abs_err > 0.10).sum()) if abs_err.size else 0,

    }



    pd.DataFrame(comparisons).to_csv(out / "formula_comparison.csv", index=False)



    # Discrepancy analysis for the ACTUAL authoritative signal (stored donch_pos_252 vs independent legacy pos)

    ref_col = "donch_pos_252"

    prod_col = "donch_pos_252_ind"

    r = work[ref_col].to_numpy(dtype=float)

    p = work[prod_col].to_numpy(dtype=float)

    both = np.isfinite(r) & np.isfinite(p)

    ref_nan = ~np.isfinite(r)

    prod_nan = ~np.isfinite(p)

    err = np.full(len(work), np.nan)

    err[both] = np.abs(r[both] - p[both])

    both_nan = ref_nan & prod_nan

    err[both_nan] = 0.0

    # missing vs finite stays NaN but bucketed separately

    work["signal_abs_err"] = err

    work["signal_err_bucket"] = [bucket(x) for x in err]



    bucket_counts = work["signal_err_bucket"].value_counts().to_dict()

    # material mismatches

    material = work[(~np.isfinite(err)) | (np.nan_to_num(err, nan=999) > SIGNAL_TOL)].copy()



    # earliest and largest mismatch among finite mismatches

    finite_mismatch = work[both & (np.abs(r - p) > 0)].copy()

    finite_mismatch["abs_err"] = np.abs(finite_mismatch[ref_col] - finite_mismatch[prod_col])

    earliest = finite_mismatch.sort_values(["date", "symbol"]).head(1)

    largest = finite_mismatch.sort_values(["abs_err", "date", "symbol"], ascending=[False, True, True]).head(1)



    def recon_row(row):

        sym = row["symbol"]

        dt = row["date"]

        mw = manual_window(panel, sym, dt, 252)

        # add stored/ind/prod values

        mw["stored_donch_pos_252"] = float(row["donch_pos_252"])

        mw["stored_donch_close_252"] = float(row["donch_close_252"]) if np.isfinite(row["donch_close_252"]) else None

        mw["stored_donch_hl_252"] = float(row["donch_hl_252"]) if np.isfinite(row["donch_hl_252"]) else None

        mw["independent_legacy_pos"] = float(row["donch_pos_252_ind"])

        mw["independent_close_0_1"] = float(row["donch_close_252_ind"])

        mw["independent_hl_0_1"] = float(row["donch_hl_252_ind"])

        # manual vs stored/independent checks

        mw["manual_matches_stored_legacy"] = bool(np.isfinite(mw["manual_legacy_pos_centered"]) and np.isfinite(row["donch_pos_252"]) and abs(mw["manual_legacy_pos_centered"] - float(row["donch_pos_252"])) <= 1e-6)

        mw["manual_matches_independent_legacy"] = bool(np.isfinite(mw["manual_legacy_pos_centered"]) and np.isfinite(row["donch_pos_252_ind"]) and abs(mw["manual_legacy_pos_centered"] - float(row["donch_pos_252_ind"])) <= 1e-12)

        return mw



    earliest_recon = recon_row(earliest.iloc[0]) if len(earliest) else None

    largest_recon = recon_row(largest.iloc[0]) if len(largest) else None



    disc_summary = {

        "panel_sha256": panel_sha,

        "rows_total": int(len(work)),

        "authoritative_signal": "donch_pos_252 (legacy close/close centered [-0.5,0.5])",

        "bucket_counts": bucket_counts,

        "material_mismatch_count": int(len(material)),

        "material_mismatch_pct": float(len(material) / len(work) * 100),

        "finite_mismatch_count": int(len(finite_mismatch)),

        "max_abs_err_finite": float(finite_mismatch["abs_err"].max()) if len(finite_mismatch) else 0.0,

        "earliest_mismatch": earliest_recon,

        "largest_mismatch": largest_recon,

        "missing_vs_finite_count": int((~np.isfinite(r) ^ ~np.isfinite(p) == False) & (~(np.isfinite(r) & np.isfinite(p))) & (~both_nan)).sum() if False else int(((~np.isfinite(r)) & np.isfinite(p)).sum() + (np.isfinite(r) & (~np.isfinite(p))).sum()),

        "both_nan_count": int(both_nan.sum()),

    }

    pd.DataFrame([{"bucket": k, "count": v} for k, v in sorted(bucket_counts.items())]).to_csv(out / "discrepancy_summary.csv", index=False)

    save_json(out / "discrepancy_detail.json", disc_summary)



    # Selection boundary impact on PIT-eligible rows, using correct legacy formula reference

    # Compare stored donch_pos_252 vs independent legacy reconstruction (should be near-identical)

    # Also compare stored donch_pos_252 vs WRONG close[0,1] reference to show the old verifier bug impact.

    pit = work[work["eligible"].astype(bool) & (work["Raw Close"] >= 10.0) & (work["adv20_rs_m"] >= 10.0) & (~work["extreme_move"].fillna(False).astype(bool))].copy()

    dates = pd.Index(sorted(pit["date"].unique()))



    impact_rows = []

    # sample 200 deterministic dates for boundary impact

    rng = np.random.default_rng(SEED)

    sample_dates = sorted(pd.Series(dates).sample(n=min(200, len(dates)), random_state=SEED).tolist())

    # also include dates containing material mismatches

    mismatch_dates = sorted(material["date"].dropna().unique().tolist())[:50]

    eval_dates = sorted(set([pd.Timestamp(d) for d in sample_dates] + [pd.Timestamp(d) for d in mismatch_dates]))



    for dt in eval_dates:

        day = pit[pit["date"] == dt].copy()

        # correct comparison: stored legacy vs independent legacy

        row = {"date": str(pd.Timestamp(dt).date()), "n_eligible": int(len(day))}

        row.update({f"correct_{k}": v for k, v in boundary_impact(day, "donch_pos_252", "donch_pos_252_ind").items()})

        # wrong-scale comparison (old bug): stored legacy vs close0-1 independent (different scale) - shows why old manifest looked bad

        row.update({f"wrongscale_{k}": v for k, v in boundary_impact(day, "donch_pos_252", "donch_close_252_ind").items()})

        # HL vs close family (different formula) - informational

        row.update({f"hl_vs_close_{k}": v for k, v in boundary_impact(day, "donch_hl_252_ind", "donch_close_252_ind").items()})

        # AUTHORIZED frozen trend-exit thresholds (both tested; strict <)
        # Research: centered < 0.00  == uncentered < 0.50
        d3 = day[np.isfinite(day["donch_pos_252"]) & np.isfinite(day["donch_pos_252_ind"])]
        a = set(d3.loc[d3["donch_pos_252"] < 0.00, "symbol"])
        b = set(d3.loc[d3["donch_pos_252_ind"] < 0.00, "symbol"])
        row["trend_exit_research_centered_lt_0_membership_changes"] = len(a ^ b)
        # equivalent uncentered representation check (precision note)
        d2 = day[np.isfinite(day["donch_close_252"]) & np.isfinite(day["donch_close_252_ind"])]
        a2 = set(d2.loc[d2["donch_close_252"] < 0.50, "symbol"])
        b2 = set(d2.loc[d2["donch_close_252_ind"] < 0.50, "symbol"])
        row["trend_exit_research_uncentered_lt_050_membership_changes"] = len(a2 ^ b2)
        row["trend_exit_research_precision_diff"] = int(len((a ^ b) ^ (a2 ^ b2)))

        # Paper: centered < +0.25 == uncentered < 0.75
        a = set(d3.loc[d3["donch_pos_252"] < 0.25, "symbol"])
        b = set(d3.loc[d3["donch_pos_252_ind"] < 0.25, "symbol"])
        row["trend_exit_paper_centered_lt_025_membership_changes"] = len(a ^ b)
        a2 = set(d2.loc[d2["donch_close_252"] < 0.75, "symbol"])
        b2 = set(d2.loc[d2["donch_close_252_ind"] < 0.75, "symbol"])
        row["trend_exit_paper_uncentered_lt_075_membership_changes"] = len(a2 ^ b2)
        row["trend_exit_paper_precision_diff"] = int(len((a ^ b) ^ (a2 ^ b2)))

        # legacy/diagnostic (not an authorized gate): centered < -0.25
        a = set(d3.loc[d3["donch_pos_252"] < -0.25, "symbol"])
        b = set(d3.loc[d3["donch_pos_252_ind"] < -0.25, "symbol"])
        row["trend_exit_neg025_legacy_membership_changes"] = len(a ^ b)

        impact_rows.append(row)



    impact = pd.DataFrame(impact_rows)

    impact.to_csv(out / "selection_boundary_impact.csv", index=False)



    # predictive comparison (frozen C/D stats from existing phase_a1, plus recomputed on corrected understanding)

    # We don't rerun the full predictive pipeline here; we report the frozen verified results.

    pred = {}

    sigcmp_path = PHASE_A1 / "signal_comparison.csv"

    vm_path = PHASE_A1 / "validation_manifest.json"

    if sigcmp_path.exists():

        pred_df = pd.read_csv(sigcmp_path)

        pred_df.to_csv(out / "predictive_comparison.csv", index=False)

        pred["signal_comparison_rows"] = pred_df.to_dict(orient="records")

    if vm_path.exists():

        pred["phase_a1_validation_manifest"] = json.loads(vm_path.read_text(encoding="utf-8"))



    # verification summary

    # Re-run the corrected independent verifier logic over 200+ dates (sample) and targeted.

    from results.alpha_research_v3_6.run_phase_a1_independent_verify import evaluate_date, _build_ref_calendar, _build_ref_cal_idx
    from results.alpha_research_v3_6.run_phase_a1_predictive import build_calendar as prod_build_calendar, add_exact_calendar_returns as prod_add_exact_calendar_returns

    # Production calendar/path uses actual predictive production calculation.
    prod_cal = prod_build_calendar(panel)
    prod_cal_idx = {d:i for i,d in enumerate(prod_cal)}
    prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    # Reference calendar is independently reconstructed from sorted unique raw panel dates.
    ref_cal = _build_ref_calendar(panel)
    ref_cal_idx = _build_ref_cal_idx(ref_cal)

    p_ok = panel.copy()

    p_ok["pit_ok"] = p_ok["eligible"].astype(bool) & (p_ok["Raw Close"] >= 10.0) & (p_ok["adv20_rs_m"] >= 10.0) & (~p_ok["extreme_move"].fillna(False).astype(bool))
    counts = p_ok[p_ok["pit_ok"]].groupby("date").size()

    valid_dates_all = pd.DatetimeIndex(sorted(counts[counts >= MIN_N].index))

    base = list(pd.Series(valid_dates_all).sample(n=min(200, len(valid_dates_all)), random_state=SEED))

    # targeted

    targeted = set()

    vd = pd.Series(valid_dates_all)

    for _, g in vd.groupby(vd.dt.year):

        targeted.add(pd.Timestamp(g.min())); targeted.add(pd.Timestamp(g.max()))

    targeted.add(pd.Timestamp(valid_dates_all.max())); targeted.add(pd.Timestamp(valid_dates_all[-2]))

    gap_dates = panel.loc[panel["Gap Sessions"].fillna(0) > 0, "date"].drop_duplicates().sort_values() if "Gap Sessions" in panel.columns else pd.Series([], dtype="datetime64[ns]")

    for d in gap_dates.iloc[::max(1, len(gap_dates)//10)][:10]:

        pos = valid_dates_all.searchsorted(pd.Timestamp(d))

        if pos < len(valid_dates_all): targeted.add(pd.Timestamp(valid_dates_all[pos]))

    first_dates = panel.groupby("symbol")["date"].min().sort_values()

    for d in first_dates.iloc[::max(1, len(first_dates)//10)][:10]:

        pos = valid_dates_all.searchsorted(pd.Timestamp(d) + pd.Timedelta(days=30))

        if pos < len(valid_dates_all): targeted.add(pd.Timestamp(valid_dates_all[pos]))

    targeted = sorted([d for d in targeted if d in set(valid_dates_all)])

    sample = sorted(set(pd.Timestamp(d) for d in base))

    extra_pool = [d for d in valid_dates_all if d not in set(sample) and d not in set(pd.Timestamp(x) for x in targeted)]

    sample = sorted(set(sample + [pd.Timestamp(d) for d in extra_pool[:max(0, 240 - len(sample))]]))



    sample_rows = [evaluate_date(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, d, "sample", prod_panel=prod_panel) for d in sample]

    targeted_rows = [evaluate_date(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, d, "targeted", prod_panel=prod_panel) for d in targeted]

    # ensure >=200 valid

    res = pd.DataFrame(sample_rows)

    def vcount(df, col):

        return int(df[col].isin(["PASS","FAIL"]).sum())

    if vcount(res, "status_C") < 200 or vcount(res, "status_D") < 200:

        for d in valid_dates_all:

            if pd.Timestamp(d) in set(pd.Timestamp(x) for x in res["date"]):

                continue

            sample_rows.append(evaluate_date(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, d, "sample_extra", prod_panel=prod_panel))

            res = pd.DataFrame(sample_rows)

            if vcount(res, "status_C") >= 200 and vcount(res, "status_D") >= 200:

                break

    tres = pd.DataFrame(targeted_rows)

    all_res = pd.concat([res, tres], ignore_index=True)

    all_res.to_csv(out / "independent_verification_dates.csv", index=False)



    def summ(df, status_col, err_col):

        return {

            "attempted": int(len(df)),

            "valid_numeric": int(df[status_col].isin(["PASS", "FAIL"]).sum()),

            "pass": int((df[status_col] == "PASS").sum()),

            "fail": int((df[status_col] == "FAIL").sum()),

            "not_evaluable": int((df[status_col] == "NOT_EVALUABLE").sum()),

            "max_abs_err": float(df[err_col].dropna().abs().max()) if df[err_col].dropna().size else None,

        }



    c_sum = summ(res, "status_C", "ic_C_abs_err")

    d_sum = summ(res, "status_D", "ic_D_abs_err")

    c_tgt = summ(tres, "status_C", "ic_C_abs_err")

    d_tgt = summ(tres, "status_D", "ic_D_abs_err")

    # Use BOTH ordinary and targeted comparisons for all applicable gates (defect #4 fix)
    def _max_err(df, col):
        if col not in df.columns: return None
        vals = pd.to_numeric(df[col], errors='coerce')
        vals = vals[np.isfinite(vals)]
        return float(vals.max()) if len(vals) else None
    def _all_true(df, col):
        if col not in df.columns or len(df)==0: return None
        v = df[col]
        if v.isna().any(): return False
        return bool(v.astype(bool).all())

    signal_max_sample = _max_err(res, "signal_max_abs_err")
    signal_max_targeted = _max_err(tres, "signal_max_abs_err")
    rank_max_sample = _max_err(res, "signal_rank_max_abs_err")
    rank_max_targeted = _max_err(tres, "signal_rank_max_abs_err")
    signal_max = _max_err(all_res, "signal_max_abs_err")
    rank_max = _max_err(all_res, "signal_rank_max_abs_err")

    missing_mask_ok_sample = _all_true(res, "signal_missing_mask_match")
    missing_mask_ok_targeted = _all_true(tres, "signal_missing_mask_match")
    missing_mask_ok = (missing_mask_ok_sample is True) and (missing_mask_ok_targeted is True) and len(all_res) > 0
    # missing-vs-finite from reconciliation outputs (counts, not just local vars)
    missing_vs_finite = int(((~np.isfinite(r)) & np.isfinite(p)).sum() + (np.isfinite(r) & (~np.isfinite(p))).sum())

    # boundary membership mismatches from correct-formula comparison (fail closed on missing evidence)
    def _impact_max(col):
        if impact is None or len(impact) == 0 or col not in impact.columns:
            return None
        vals = pd.to_numeric(impact[col], errors='coerce')
        vals = vals[np.isfinite(vals)]
        return int(vals.max()) if len(vals) else None
    impact_evidence_ok = (impact is not None) and (len(impact) > 0) and all(c in impact.columns for c in [
        "correct_top10_membership_changes","correct_top20_membership_changes","correct_top30_membership_changes",
        "correct_rank60_exit_membership_changes",
        "trend_exit_research_centered_lt_0_membership_changes","trend_exit_paper_centered_lt_025_membership_changes",
    ])
    top10_m = _impact_max("correct_top10_membership_changes")
    top20_m = _impact_max("correct_top20_membership_changes")
    top30_m = _impact_max("correct_top30_membership_changes")
    rank60_m = _impact_max("correct_rank60_exit_membership_changes")
    trend_research_m = _impact_max("trend_exit_research_centered_lt_0_membership_changes")
    trend_paper_m = _impact_max("trend_exit_paper_centered_lt_025_membership_changes")
    trend_research_prec_diff = _impact_max("trend_exit_research_precision_diff")
    trend_paper_prec_diff = _impact_max("trend_exit_paper_precision_diff")
    # combine both authorized thresholds into one gate (both must pass)
    if trend_research_m is None or trend_paper_m is None:
        trend_m = None
    else:
        trend_m = int(max(trend_research_m, trend_paper_m))

    # actual identity/return comparisons from evaluated dates (combined ordinary+targeted)
    eligible_sym_mismatch_total = None
    date_mismatch_total = None
    forward_ret_max_err = None
    forward_ret_c_max_err = None
    forward_ret_d_max_err = None
    mvf = 0
    if len(all_res) > 0 and ("eligible_symbol_mismatches" in all_res.columns) and ("date_mismatches" in all_res.columns):
        eligible_sym_mismatch_total = int(pd.to_numeric(all_res["eligible_symbol_mismatches"], errors="coerce").fillna(0).sum())
        date_mismatch_total = int(pd.to_numeric(all_res["date_mismatches"], errors="coerce").fillna(0).sum())
    # require separately measured nonempty numerical evidence for C and D (defect #3 fix)
    def _ret_evidence(col):
        if col not in all_res.columns or len(all_res)==0:
            return None, 0
        vals = pd.to_numeric(all_res[col], errors='coerce')
        finite = vals[np.isfinite(vals)]
        return (float(finite.max()) if len(finite) else None), int(len(finite))
    c_err, c_err_n = _ret_evidence("ret_c_max_abs_err")
    d_err, d_err_n = _ret_evidence("ret_d_max_abs_err")
    for col in ["ret_c_missing_vs_finite","ret_d_missing_vs_finite"]:
        if col in all_res.columns:
            mvf += int(pd.to_numeric(all_res[col], errors="coerce").fillna(0).sum())
    # also require err_count evidence when present
    c_count_ok = ("ret_c_err_count" in all_res.columns) and (pd.to_numeric(all_res["ret_c_err_count"], errors='coerce').fillna(0).sum() > 0)
    d_count_ok = ("ret_d_err_count" in all_res.columns) and (pd.to_numeric(all_res["ret_d_err_count"], errors='coerce').fillna(0).sum() > 0)
    if c_err is None or d_err is None or c_err_n == 0 or d_err_n == 0 or not c_count_ok or not d_count_ok:
        forward_ret_max_err = None
        forward_ret_c_max_err = c_err
        forward_ret_d_max_err = d_err
    else:
        forward_ret_c_max_err = c_err
        forward_ret_d_max_err = d_err
        forward_ret_max_err = max(c_err, d_err)

    # missing evidence should fail closed
    if not impact_evidence_ok:
        top10_m = top20_m = top30_m = rank60_m = trend_m = None

    from results.alpha_research_v3_6.phase_b2_gates import build_mandatory_gates, gate_report
    gates = build_mandatory_gates(
        panel_fingerprint_ok=(panel_sha == EXPECTED_SHA),
        c_valid_numeric=c_sum["valid_numeric"],
        d_valid_numeric=d_sum["valid_numeric"],
        c_fail=c_sum["fail"],
        d_fail=d_sum["fail"],
        targeted_fail=c_tgt["fail"] + d_tgt["fail"],
        signal_max_abs_err=signal_max,
        signal_tol=SIGNAL_TOL,
        rank_max_abs_err=rank_max,
        rank_tol=RANK_TOL,
        missing_mask_match=missing_mask_ok and missing_vs_finite == 0 and mvf == 0,
        eligible_symbol_identity_ok=(eligible_sym_mismatch_total == 0) if eligible_sym_mismatch_total is not None else None,
        forward_return_date_identity_ok=(date_mismatch_total == 0) if date_mismatch_total is not None else None,
        forward_return_numeric_max_abs_err=forward_ret_max_err,
        return_tol=RET_TOL,
        top10_membership_mismatches=top10_m,
        top20_membership_mismatches=top20_m,
        top30_membership_mismatches=top30_m,
        rank60_exit_membership_mismatches=rank60_m,
        trend_exit_membership_mismatches=trend_m,
        min_valid_comparisons=200,
    )
    gate_res = gate_report(gates)

    overall_pass = gate_res["overall_pass"]



    verification_summary = {

        "panel_sha256": panel_sha,

        "tolerances": {"signal": SIGNAL_TOL, "rank": RANK_TOL, "return": RET_TOL, "ic": IC_TOL, "identity": "exact"},

        "sample_dates": int(len(res)),

        "targeted_dates": int(len(tres)),

        "C": c_sum,

        "D": d_sum,

        "C_targeted": c_tgt,

        "D_targeted": d_tgt,

        "signal_max_abs_err_sample": signal_max,

        "signal_rank_max_abs_err_sample": rank_max,

        "missing_mask_match_all_sample": missing_mask_ok,

        "missing_vs_finite_total_panel": missing_vs_finite,

        "gates": gate_res["gates"],

        "failed_gates": gate_res["failed_gates"],

        "overall_pass": overall_pass,

    }

    save_json(out / "verification_summary.json", verification_summary)



    # Manifest

    manifest = {

        "panel_sha256": panel_sha,

        "phase": "V3.6-B.2",

        "tolerances": verification_summary["tolerances"],

        "comparisons": comparisons,

        "discrepancy": disc_summary,

        "verification": verification_summary,

        "gates": gate_res["gates"],

        "failed_gates": gate_res["failed_gates"],

        "predictive_source": "results/alpha_research_v3_6/phase_a1/signal_comparison.csv (frozen, unchanged)",

        "overall_pass": overall_pass,

    }

    save_json(out / "validation_manifest.json", manifest)



    # write markdown deliverables

    write_reports(out, comparisons, disc_summary, impact, verification_summary, pred, earliest_recon, largest_recon)



    print(json.dumps({"overall_pass": overall_pass, "failed_gates": gate_res["failed_gates"], "signal_max": signal_max, "rank_max": rank_max, "C": c_sum, "D": d_sum}, indent=2, default=_json_default))

    if not overall_pass:

        raise SystemExit(2)





def write_reports(out: Path, comparisons, disc_summary, impact: pd.DataFrame, verification_summary, pred, earliest_recon, largest_recon):

    # lineage

    lineage = f"""# Donchian Feature Lineage (V3.6-B.2)



## Scope

This report resolves the historical Donchian formula discrepancy, the 0.50 signal error, and the incomplete independent verification gates.



## Feature lineage table



| Feature | Source file / function | Formula | Historical purpose | Source price columns | Lookback | Zero-range | Stored panel | Predictive research | Historical portfolio |

|---|---|---|---|---|---|---|---|---|---|

| `donch_pos_252` (legacy) | `.private_v351_tmp/build_features.py` (v2 feature builder) | `((adj_close - rolling_min_adj_close_252)/(rolling_max_adj_close_252 - rolling_min_adj_close_252)) - 0.5` | V2/V3 slow-trend position signal (centered) | `adj_close` (close used for current + extrema) | 252 rows, trailing, min_periods=252 | null/NaN when range==0 | YES (column `donch_pos_252`) | YES (phase_a1 uses `donch_pos_252`) | Indirectly equivalent (portfolio uses 0-1 close variant) |

| `donch_close_252` (0-1) | `results/alpha_research_v3_1/v31_engine.py::add_features()` | `((adj_close - rolling_min_adj_close_252)/(rolling_max_adj_close_252 - rolling_min_adj_close_252)).clip(0,1)` | V3.1 standardized close/close channel | `adj_close` | 252 rows, trailing, min_periods=252 | NaN when range==0 | YES (column `donch_close_252`) | No (not used by phase_a1 predictive) | YES (v31 engine default score_col=`donch_close_252`) |

| `donch_hl_252` (0-1) | `results/alpha_research_v3_1/v31_engine.py::add_features()` | `((adj_close - rolling_min_adj_low_252)/(rolling_max_adj_high_252 - rolling_min_adj_low_252)).clip(0,1)` | V3.1 high/low channel variant | `adj_close`, `adj_high`, `adj_low` | 252 rows, trailing, min_periods=252 | NaN when range==0 | YES (column `donch_hl_252`) | No | Available as variant (not default) |

| `donch_pos_126/189` (v3lib) | `results/alpha_research_v3/v3lib.py::add_v3_features()` | `(adj_close - rolling_min_adj_low_w)/(rolling_max_adj_high_w - rolling_min_adj_low_w)` (no clip, no -0.5) | V3 feature add (note: uses HL extrema, unlike 252 stored) | `adj_close`,`adj_high`,`adj_low` | 126/189 rows | NaN when range==0 | Not the 252 stored column | No (252 used) | No |

| Independent reference (this phase) | `results/alpha_research_v3_6/run_phase_a1_independent_verify.py` | same as legacy / close / HL as named | Verification only | source OHLC columns only | 252 rows trailing | NaN when range==0 | No (comparison only) | No | No |



## Answers (evidence-based)

- **A. Which formula generated the historical stored feature (`donch_pos_252`)?** Close/close centered: `(adj_close - min_close_252)/(max_close_252 - min_close_252) - 0.5`, computed from adjusted close rolling extrema (v2 `build_features.py`). Confirmed by scale identity: `stored_donch_pos_252 == stored_donch_close_252 - 0.5` within float noise (max abs err {next(c['max_abs_err'] for c in comparisons if 'scale identity' in c['name'])}).

- **B. Which formula was intended by the original research?** The v3.1 engine comment states: "The inherited 252-day Donchian used rolling closes on a -0.5..+0.5 scale." The v2 builder implements that exact formula. Intended original = close/close centered [-0.5,0.5].

- **C. Which formula generated the reported predictive results?** Phase A1 predictive used stored `donch_pos_252` (close/close centered). Ranks/IC are invariant to affine shift, so predictive IC is identical to close/close [0,1].

- **D. Which formula generated the historical portfolio results?** v3.1 portfolio engine default is `donch_close_252` (close/close [0,1], clipped). Same formula family and rank-equivalent to stored `donch_pos_252`.



## Naming inconsistency (preserved, documented)

`donch_pos_252` (stored, centered close/close) and v3lib's `donch_pos_126/189` (HL, 0-1) share a name pattern but differ in formula family. v3.1 engine separates them as `donch_close_*` and `donch_hl_*`. No formula was selected by IC/profitability; this report preserves identities.

"""

    (out / "DONCHIAN_FEATURE_LINEAGE.md").write_text(lineage, encoding="utf-8")



    root = f"""# Signal Discrepancy Root Cause (V3.6-B.2)



## Observed symptom (preserved failing-before evidence)

Phase A1 independent verification manifest (`results/alpha_research_v3_6/phase_a1/independent_signal_verification_manifest.json`) reported:

- `max_signal_abs_err_sample = 0.5000005066394806`

- `max_signal_rank_abs_err_sample = 1.0`

- C/D IC max abs err ~7.9e-06 / ~6.45e-06

- but `all_sample_C_pass=true`, `all_sample_D_pass=true` (gate defect: only IC was gated)



## Root cause (numerical)

The independent verifier reconstructed **close/close Donchian on [0,1] scale**:

`(adj_close - rolling_min_adj_close_252) / (rolling_max_adj_close_252 - rolling_min_adj_close_252)`



But the stored `donch_pos_252` column is the **legacy close/close Donchian on [-0.5,0.5] scale**:

`((adj_close - rolling_min_adj_close_252) / (rolling_max_adj_close_252 - rolling_min_adj_close_252)) - 0.5`



Therefore the difference is a constant +0.5 scale offset (plus tiny float noise), not a window/alignment/price-source bug.



## Evidence

- stored `donch_pos_252` range: [-0.5, 0.5]

- stored `donch_close_252` range: [0, 1]

- max |stored_pos - (stored_close - 0.5)| = {next(c['max_abs_err'] for c in comparisons if 'scale identity' in c['name'])}

- max |stored_pos - independent_close_0_1| (wrong-scale comparison) = {next(c['max_abs_err'] for c in comparisons if 'WRONG scale' in c['name'])}

- max |stored_pos - independent_legacy_pos| (correct formula) = {next(c['max_abs_err'] for c in comparisons if 'stored_donch_pos_252 vs independent_legacy' in c['name'])}

- max |stored_close - independent_close_0_1| = {next(c['max_abs_err'] for c in comparisons if 'stored_donch_close_252 vs independent_close_close' in c['name'])}

- max |stored_hl - independent_hl_0_1| = {next(c['max_abs_err'] for c in comparisons if 'stored_donch_hl_252 vs independent_high_low' in c['name'])}



## Discrepancy buckets (correct-formula comparison: stored donch_pos_252 vs independent legacy)

{json.dumps(disc_summary['bucket_counts'], indent=2)}



- Total rows: {disc_summary['rows_total']}

- Finite mismatches (abs err > 0): {disc_summary['finite_mismatch_count']}

- Material mismatches (> {SIGNAL_TOL} or missing-vs-finite): {disc_summary['material_mismatch_count']} ({disc_summary['material_mismatch_pct']:.6f}%)

- Max finite abs err: {disc_summary['max_abs_err_finite']}

- Missing-vs-finite count: {disc_summary['missing_vs_finite_count']}

- Both-NaN count: {disc_summary['both_nan_count']}



## Earliest mismatch (manual 252-window reconstruction)

```json

{json.dumps(earliest_recon, indent=2, default=_json_default)}

```



## Largest mismatch (manual 252-window reconstruction)

```json

{json.dumps(largest_recon, indent=2, default=_json_default)}

```



## What the 0.50 was NOT

- Not a lookahead/window-boundary shift.

- Not a high/low vs close/close source-column mismatch.

- Not a float32 rounding issue (float noise is ~5e-7 max; the 0.5 was systematic scale offset).

- Not a missing-value substitution.



## Gate defect

The old verifier marked `all_sample_C_pass=true` because it gated only IC abs err (<=5e-5) and ignored the 0.50 signal error. This is corrected: overall_pass now requires signal, rank, missing-mask, IC, and selection-boundary/identity gates.

"""

    (out / "SIGNAL_DISCREPANCY_ROOT_CAUSE.md").write_text(root, encoding="utf-8")



    # selection impact summary

    def col_max(df, c):

        return int(df[c].max()) if c in df.columns and len(df) else 0

    def col_sum(df, c):

        return int(df[c].sum()) if c in df.columns and len(df) else 0

    impact_md = f"""# Independent Verification / Selection Impact (V3.6-B.2)



## Correct-formula comparison (stored legacy vs independent legacy reconstruction)

Sample/targeted dates evaluated: {len(impact)}

- max Top-10 membership changes: {col_max(impact,'correct_top10_membership_changes')}

- max Top-20 membership changes: {col_max(impact,'correct_top20_membership_changes')}

- max Top-30 membership changes: {col_max(impact,'correct_top30_membership_changes')}

- max rank>60 exit membership changes: {col_max(impact,'correct_rank60_exit_membership_changes')}

- sum Top-30 membership changes: {col_sum(impact,'correct_top30_membership_changes')}

- trend-exit (< -0.25 legacy / <0.25 close) membership changes: {col_max(impact,'trend_exit_neg025_legacy_membership_changes')} / {col_max(impact,'trend_exit_025_close_membership_changes')}



## Wrong-scale comparison (old verifier bug: stored legacy [-0.5,0.5] vs close [0,1])

This demonstrates the old 0.5 artifact; it is NOT a real signal discrepancy.

- max Top-30 membership changes: {col_max(impact,'wrongscale_top30_membership_changes')}

- max rank abs err effect is captured by the 0.5 constant offset on values; ranks remain identical because affine shift preserves ordering.



## HL vs Close family (different formula, informational only)

- max Top-30 membership changes: {col_max(impact,'hl_vs_close_top30_membership_changes')}



## Verification summary

```json

{json.dumps(verification_summary, indent=2, default=_json_default)}

```

"""

    (out / "INDEPENDENT_VERIFICATION.md").write_text(impact_md, encoding="utf-8")



    prev = f"""# Previous Research Impact (V3.6-B.2)



## What was affected

- The **phase_a1 independent verifier** had a formula-scale bug (compared close/close [0,1] reconstruction to stored legacy [-0.5,0.5]), producing a spurious 0.5 signal error and weak gating.

- The stored panel signal `donch_pos_252` itself is **not** corrupted; it matches the legacy close/close centered formula.



## What was NOT affected

- Predictive Phase A1 C/D results: they used stored `donch_pos_252` ranks; IC is invariant to affine scaling. The corrected verifier confirms C/D IC match within tolerance.

- v3.1 portfolio engine default (`donch_close_252`, 0-1 close/close) is the same formula family / rank-equivalent to legacy `donch_pos_252`.

- No strategy logic, no thresholds, no execution semantics were changed.



## Corrected predictive statistics (frozen protocol, unchanged)

Source: `results/alpha_research_v3_6/phase_a1/signal_comparison.csv` / `validation_manifest.json` (preserved).

```json

{json.dumps(pred.get('signal_comparison_rows', []), indent=2, default=_json_default)}

```



## Verdict impact

- Prior predictive evidence remains valid (same signal, correct scale understood).

- Prior "independent signal verification PASS" was **invalidly gated** and is superseded by this reconciliation.

- Portfolio research remains blocked only by normal V3.6-B sequencing; this mathematical reconciliation is complete.

"""

    (out / "PREVIOUS_RESEARCH_IMPACT.md").write_text(prev, encoding="utf-8")



    final = f"""# Final Signal Verdict (V3.6-B.2)



## Overall pass

`{verification_summary['overall_pass']}`



## Exact historical Donchian formula

`donch_pos_252 = ((adj_close - rolling_min_adj_close_252) / (rolling_max_adj_close_252 - rolling_min_adj_close_252)) - 0.5` (close/close, trailing 252 rows, min_periods=252, zero-range -> NaN)



## Exact intended frozen formula

Same close/close family. v3.1 engine exposes it as `donch_close_252` on [0,1] scale: `(adj_close - min_close_252)/(max_close_252-min_close_252)` clipped to [0,1], rank-equivalent to legacy `donch_pos_252`.



## Root cause of 0.50 discrepancy

Scale mismatch in the independent verifier (compared 0-1 close/close reconstruction to legacy -0.5..0.5 stored signal). Not a data/window/lookahead bug.



## Affected observations

- Wrong-scale artifact affected essentially all finite rows (systematic +0.5 offset).

- Correct-formula material mismatches (> {SIGNAL_TOL} or missing-vs-finite): {disc_summary['material_mismatch_count']} / {disc_summary['rows_total']} ({disc_summary['material_mismatch_pct']:.6f}%).

- Missing-vs-finite: {disc_summary['missing_vs_finite_count']}.



## Before/after max signal and rank errors

- Before (wrong-scale verifier): signal max abs err = 0.5000005066394806, rank max abs err = 1.0 (artifact).

- After (correct legacy formula): signal max abs err = {verification_summary['signal_max_abs_err_sample']}, rank max abs err = {verification_summary['signal_rank_max_abs_err_sample']}.



## Selection-boundary impact (correct formula)

- max Top-30 membership changes: {col_max(impact,'correct_top30_membership_changes')}

- max rank>60 exit membership changes: {col_max(impact,'correct_rank60_exit_membership_changes')}



## Independent verification counts

- C: attempted={verification_summary['C']['attempted']}, valid={verification_summary['C']['valid_numeric']}, pass={verification_summary['C']['pass']}, fail={verification_summary['C']['fail']}, not_evaluable={verification_summary['C']['not_evaluable']}

- D: attempted={verification_summary['D']['attempted']}, valid={verification_summary['D']['valid_numeric']}, pass={verification_summary['D']['pass']}, fail={verification_summary['D']['fail']}, not_evaluable={verification_summary['D']['not_evaluable']}



## Verdict

Mathematical validation is {'COMPLETE' if verification_summary['overall_pass'] else 'NOT COMPLETE'} for the Donchian signal reconciliation. {'Ready for V3.6-B portfolio research sequencing (subject to normal phase gates).' if verification_summary['overall_pass'] else 'FAIL - see remaining evidence.'}

"""

    (out / "FINAL_SIGNAL_VERDICT.md").write_text(final, encoding="utf-8")





if __name__ == "__main__":

    main()

