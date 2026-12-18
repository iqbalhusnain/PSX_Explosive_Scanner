from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from results.alpha_research_v3_6.run_phase_a1_predictive import (
    build_calendar as prod_build_calendar,
    add_exact_calendar_returns as prod_add_exact_calendar_returns,
    make_universe as prod_make_universe,
)
from results.alpha_research_v3_6.run_phase_a1_independent_verify import (
    evaluate_date,
    _build_ref_calendar,
    _build_ref_cal_idx,
)
from results.alpha_research_v3_6.phase_b2_gates import build_mandatory_gates, gate_report


def _make_panel(n_sym=60, n_days=320, seed=7):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-01", periods=n_days)
    syms = [f"S{i:02d}" for i in range(n_sym)]
    rows = []
    for s in syms:
        price = 100 + rng.normal(0, 1)
        for d in dates:
            price = max(20, price * (1 + rng.normal(0.001, 0.01)))
            rows.append({
                "date": d,
                "symbol": s,
                "eligible": True,
                "extreme_move": False,
                "entry_unbuyable": False,
                "Raw Close": float(price),
                "Raw Open": float(price * (1 + rng.normal(0, 0.002))),
                "adj_close": float(price),
                "adj_open": float(price * (1 + rng.normal(0, 0.002))),
                "adj_high": float(price * 1.01),
                "adj_low": float(price * 0.99),
                "adv20_rs_m": 50.0,
                "Gap Sessions": 0.0,
            })
    panel = pd.DataFrame(rows).sort_values(["symbol", "date"]).reset_index(drop=True)
    # compute actual donch_pos_252 (legacy centered close/close) as production would store
    g = panel.groupby("symbol", sort=False)["adj_close"]
    hh = g.transform(lambda x: x.rolling(252, min_periods=60).max())
    ll = g.transform(lambda x: x.rolling(252, min_periods=60).min())
    rng_ = (hh - ll).replace(0, np.nan)
    panel["donch_pos_252"] = ((panel["adj_close"] - ll) / rng_) - 0.5
    # warmup: ensure finite for most dates
    panel.loc[panel.groupby("symbol").cumcount() < 60, "donch_pos_252"] = np.nan
    return panel


def _eval_panel(panel, prod_cal=None, prod_cal_idx=None, ref_cal=None, ref_cal_idx=None, prod_panel=None, dates=None):
    if prod_cal is None:
        prod_cal = prod_build_calendar(panel)
    if prod_cal_idx is None:
        prod_cal_idx = {d: i for i, d in enumerate(prod_cal)}
    if ref_cal is None:
        ref_cal = _build_ref_calendar(panel)
    if ref_cal_idx is None:
        ref_cal_idx = _build_ref_cal_idx(ref_cal)
    if prod_panel is None:
        prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    if dates is None:
        # pick dates that have enough valid rows
        p_ok = panel.copy()
        p_ok["pit_ok"] = p_ok["eligible"].astype(bool) & (p_ok["Raw Close"] >= 10.0) & (p_ok["adv20_rs_m"] >= 10.0) & (~p_ok["extreme_move"].fillna(False).astype(bool))
        counts = p_ok[p_ok["pit_ok"]].groupby("date").size()
        valid = [d for d in sorted(counts[counts >= 40].index) if d in prod_cal_idx and d in ref_cal_idx]
        dates = [d for d in valid if (prod_cal_idx[d] + 61) < len(prod_cal) and (ref_cal_idx[d] + 61) < len(ref_cal) and prod_cal_idx[d] >= 255][0:8]
    rows = [evaluate_date(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, d, "sample", prod_panel=prod_panel) for d in dates]
    return pd.DataFrame(rows), dates


def _gates_from_res(res_df, impact_df):
    # Mirrors reconcile logic (actual gate computation path) - no precomputed verdicts
    all_res = res_df
    res = res_df[res_df["kind"] == "sample"] if "kind" in res_df.columns else res_df
    tres = res_df[res_df["kind"] == "targeted"] if "kind" in res_df.columns else res_df.iloc[0:0]

    def _max_err(df, col):
        if col not in df.columns: return None
        vals = pd.to_numeric(df[col], errors='coerce')
        vals = vals[np.isfinite(vals)]
        return float(vals.max()) if len(vals) else None
    def _all_true(df, col):
        if col not in df.columns or len(df) == 0: return None
        v = df[col]
        if v.isna().any(): return False
        return bool(v.astype(bool).all())

    signal_max = _max_err(all_res, "signal_max_abs_err")
    rank_max = _max_err(all_res, "signal_rank_max_abs_err")
    missing_mask_ok = (_all_true(res, "signal_missing_mask_match") is True) and (_all_true(tres, "signal_missing_mask_match") in (True, None)) and len(all_res) > 0
    # but if there are targeted rows, require them too
    if len(tres) > 0:
        missing_mask_ok = (_all_true(res, "signal_missing_mask_match") is True) and (_all_true(tres, "signal_missing_mask_match") is True)

    def _impact_max(col):
        if impact_df is None or len(impact_df) == 0 or col not in impact_df.columns:
            return None
        vals = pd.to_numeric(impact_df[col], errors='coerce')
        vals = vals[np.isfinite(vals)]
        return int(vals.max()) if len(vals) else None
    impact_evidence_ok = (impact_df is not None) and (len(impact_df) > 0) and all(c in impact_df.columns for c in [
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
    trend_m = None if (trend_research_m is None or trend_paper_m is None) else int(max(trend_research_m, trend_paper_m))
    if not impact_evidence_ok:
        top10_m = top20_m = top30_m = rank60_m = trend_m = None

    eligible_sym_mismatch_total = None
    date_mismatch_total = None
    if len(all_res) > 0 and ("eligible_symbol_mismatches" in all_res.columns) and ("date_mismatches" in all_res.columns):
        eligible_sym_mismatch_total = int(pd.to_numeric(all_res["eligible_symbol_mismatches"], errors="coerce").fillna(0).sum())
        date_mismatch_total = int(pd.to_numeric(all_res["date_mismatches"], errors="coerce").fillna(0).sum())

    def _ret_evidence(col):
        if col not in all_res.columns or len(all_res)==0:
            return None, 0
        vals = pd.to_numeric(all_res[col], errors='coerce')
        finite = vals[np.isfinite(vals)]
        return (float(finite.max()) if len(finite) else None), int(len(finite))
    c_err, c_err_n = _ret_evidence("ret_c_max_abs_err")
    d_err, d_err_n = _ret_evidence("ret_d_max_abs_err")
    mvf = 0
    for col in ["ret_c_missing_vs_finite","ret_d_missing_vs_finite"]:
        if col in all_res.columns:
            mvf += int(pd.to_numeric(all_res[col], errors="coerce").fillna(0).sum())
    c_count_ok = ("ret_c_err_count" in all_res.columns) and (pd.to_numeric(all_res["ret_c_err_count"], errors='coerce').fillna(0).sum() > 0)
    d_count_ok = ("ret_d_err_count" in all_res.columns) and (pd.to_numeric(all_res["ret_d_err_count"], errors='coerce').fillna(0).sum() > 0)
    if c_err is None or d_err is None or c_err_n == 0 or d_err_n == 0 or not c_count_ok or not d_count_ok:
        forward_ret_max_err = None
    else:
        forward_ret_max_err = max(c_err, d_err)

    def vcount(df, col):
        return int(df[col].isin(["PASS","FAIL"]).sum()) if col in df.columns else 0
    def fcount(df, col):
        return int((df[col] == "FAIL").sum()) if col in df.columns else 0

    gates = build_mandatory_gates(
        panel_fingerprint_ok=True,
        c_valid_numeric=vcount(res, "status_C"),
        d_valid_numeric=vcount(res, "status_D"),
        c_fail=fcount(res, "status_C"),
        d_fail=fcount(res, "status_D"),
        targeted_fail=fcount(tres, "status_C") + fcount(tres, "status_D"),
        signal_max_abs_err=signal_max,
        signal_tol=1e-6,
        rank_max_abs_err=rank_max,
        rank_tol=1.0,
        missing_mask_match=missing_mask_ok and mvf == 0,
        eligible_symbol_identity_ok=(eligible_sym_mismatch_total == 0) if eligible_sym_mismatch_total is not None else None,
        forward_return_date_identity_ok=(date_mismatch_total == 0) if date_mismatch_total is not None else None,
        forward_return_numeric_max_abs_err=forward_ret_max_err,
        return_tol=1e-6,
        top10_membership_mismatches=top10_m,
        top20_membership_mismatches=top20_m,
        top30_membership_mismatches=top30_m,
        rank60_exit_membership_mismatches=rank60_m,
        trend_exit_membership_mismatches=trend_m,
        min_valid_comparisons=3,
    )
    return gate_report(gates), {
        "signal_max": signal_max, "rank_max": rank_max, "mvf": mvf,
        "eligible_sym_mismatch_total": eligible_sym_mismatch_total,
        "date_mismatch_total": date_mismatch_total,
        "forward_ret_c_max_err": c_err, "forward_ret_d_max_err": d_err,
        "trend_research_m": trend_research_m, "trend_paper_m": trend_paper_m,
        "top30_m": top30_m,
    }


def _make_good_impact(panel, dates):
    # build actual impact rows using real comparison
    rows = []
    cal = prod_build_calendar(panel)
    cal_idx = {d:i for i,d in enumerate(cal)}
    p_ok = panel.copy()
    p_ok["pit_ok"] = p_ok["eligible"].astype(bool) & (p_ok["Raw Close"] >= 10.0) & (p_ok["adv20_rs_m"] >= 10.0) & (~p_ok["extreme_move"].fillna(False).astype(bool))
    pit = p_ok[p_ok["pit_ok"]].copy()
    # add independent signal
    from results.alpha_research_v3_6.run_phase_a1_independent_verify import independent_donch_pos_252
    ind = independent_donch_pos_252(panel[["symbol","date","adj_close"]])
    pit = pit.merge(ind, on=["symbol","date"], how="left")
    pit = pit.rename(columns={"donch_pos_252_ind":"donch_pos_252_ind"})
    pit["donch_close_252"] = pit["donch_pos_252"] + 0.5
    pit["donch_close_252_ind"] = pit["donch_pos_252_ind"] + 0.5
    for dt in dates[:5]:
        day = pit[pit["date"]==dt].copy()
        if len(day)==0: continue
        row={"date":str(pd.Timestamp(dt).date()),"n_eligible":int(len(day))}
        # topk/rank60
        d = day[np.isfinite(day["donch_pos_252"]) & np.isfinite(day["donch_pos_252_ind"])].copy()
        d["rank_ref"]=d["donch_pos_252"].rank(ascending=False, method="average")
        d["rank_prod"]=d["donch_pos_252_ind"].rank(ascending=False, method="average")
        for k in (10,20,30):
            a=set(d.loc[d["rank_ref"]<=k,"symbol"]); b=set(d.loc[d["rank_prod"]<=k,"symbol"])
            row[f"correct_top{k}_membership_changes"]=len(a^b)
        a=set(d.loc[d["rank_ref"]>60,"symbol"]); b=set(d.loc[d["rank_prod"]>60,"symbol"])
        row["correct_rank60_exit_membership_changes"]=len(a^b)
        d3 = day[np.isfinite(day["donch_pos_252"]) & np.isfinite(day["donch_pos_252_ind"])]
        a=set(d3.loc[d3["donch_pos_252"] < 0.00,"symbol"]); b=set(d3.loc[d3["donch_pos_252_ind"] < 0.00,"symbol"])
        row["trend_exit_research_centered_lt_0_membership_changes"]=len(a^b)
        d2 = day[np.isfinite(day["donch_close_252"]) & np.isfinite(day["donch_close_252_ind"])]
        a2=set(d2.loc[d2["donch_close_252"] < 0.50,"symbol"]); b2=set(d2.loc[d2["donch_close_252_ind"] < 0.50,"symbol"])
        row["trend_exit_research_uncentered_lt_050_membership_changes"]=len(a2^b2)
        row["trend_exit_research_precision_diff"]=int(len((a^b)^(a2^b2)))
        a=set(d3.loc[d3["donch_pos_252"] < 0.25,"symbol"]); b=set(d3.loc[d3["donch_pos_252_ind"] < 0.25,"symbol"])
        row["trend_exit_paper_centered_lt_025_membership_changes"]=len(a^b)
        a2=set(d2.loc[d2["donch_close_252"] < 0.75,"symbol"]); b2=set(d2.loc[d2["donch_close_252_ind"] < 0.75,"symbol"])
        row["trend_exit_paper_uncentered_lt_075_membership_changes"]=len(a2^b2)
        row["trend_exit_paper_precision_diff"]=int(len((a^b)^(a2^b2)))
        rows.append(row)
    return pd.DataFrame(rows)


def test_control_clean_case():
    panel = _make_panel()
    res, dates = _eval_panel(panel)
    impact = _make_good_impact(panel, dates)
    report, details = _gates_from_res(res, impact)
    assert report["overall_pass"] is True
    assert report["failed_gates"] == []
    assert details["date_mismatch_total"] == 0
    assert details["eligible_sym_mismatch_total"] == 0


def test_1_incorrect_production_calendar_index_detected():
    panel = _make_panel()
    prod_cal = prod_build_calendar(panel)
    ref_cal = _build_ref_calendar(panel)
    ref_cal_idx = _build_ref_cal_idx(ref_cal)
    prod_cal_idx = {d: i for i, d in enumerate(prod_cal)}
    target = ref_cal[255]
    shifted_prod_cal_idx = dict(prod_cal_idx)
    shifted_prod_cal_idx[target] = prod_cal_idx[target] + 1  # wrong production index
    prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    rows = [evaluate_date(panel, prod_cal, shifted_prod_cal_idx, ref_cal, ref_cal_idx, target, "sample", prod_panel=prod_panel)]
    res = pd.DataFrame(rows)
    assert int(res.loc[0, "date_mismatches"]) > 0
    # calendar-index mismatch is the primary defect; return diff may also appear depending on mapping
    impact = _make_good_impact(panel, [target])
    report, details = _gates_from_res(res, impact)
    assert report["overall_pass"] is False
    assert "forward_return_date_identities_exact_match" in report["failed_gates"]


def test_2_incorrect_entry_date_detected():
    panel = _make_panel()
    prod_cal = prod_build_calendar(panel)
    ref_cal = _build_ref_calendar(panel)
    ref_cal_idx = _build_ref_cal_idx(ref_cal)
    prod_cal_idx = {d:i for i,d in enumerate(prod_cal)}
    target = ref_cal[255]
    shifted_prod_cal_idx = dict(prod_cal_idx)
    shifted_prod_cal_idx[target] = prod_cal_idx[target] + 1
    prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    rows = [evaluate_date(panel, prod_cal, shifted_prod_cal_idx, ref_cal, ref_cal_idx, target, "sample", prod_panel=prod_panel)]
    res = pd.DataFrame(rows)
    assert res.loc[0, "entry_date_D_prod"] != res.loc[0, "entry_date_D_ref"]
    report, _ = _gates_from_res(res, _make_good_impact(panel,[target]))
    assert report["overall_pass"] is False
    assert "forward_return_date_identities_exact_match" in report["failed_gates"]


def test_3_incorrect_exit_date_detected():
    panel = _make_panel()
    prod_cal = prod_build_calendar(panel)
    ref_cal = _build_ref_calendar(panel)
    ref_cal_idx = _build_ref_cal_idx(ref_cal)
    prod_cal_idx = {d:i for i,d in enumerate(prod_cal)}
    target = ref_cal[255]
    shifted_prod_cal_idx = dict(prod_cal_idx)
    shifted_prod_cal_idx[target] = prod_cal_idx[target] + 1
    prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    rows = [evaluate_date(panel, prod_cal, shifted_prod_cal_idx, ref_cal, ref_cal_idx, target, "sample", prod_panel=prod_panel)]
    res = pd.DataFrame(rows)
    assert res.loc[0, "exit_date_C_prod"] != res.loc[0, "exit_date_C_ref"]
    report, _ = _gates_from_res(res, _make_good_impact(panel,[target]))
    assert report["overall_pass"] is False
    assert "forward_return_date_identities_exact_match" in report["failed_gates"]


def test_4_missing_eligible_security_detected():
    panel = _make_panel()
    prod_cal = prod_build_calendar(panel)
    prod_cal_idx = {d:i for i,d in enumerate(prod_cal)}
    ref_cal = _build_ref_calendar(panel)
    ref_cal_idx = _build_ref_cal_idx(ref_cal)
    prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    target = ref_cal[255]
    sym = "S00"
    prod_panel.loc[(prod_panel["symbol"]==sym) & (prod_panel["date"]==target), "eligible"] = False
    rows = [evaluate_date(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, target, "sample", prod_panel=prod_panel)]
    res = pd.DataFrame(rows)
    assert int(res.loc[0, "eligible_symbol_mismatches"]) > 0
    report, _ = _gates_from_res(res, _make_good_impact(panel,[target]))
    assert report["overall_pass"] is False
    assert "eligible_symbol_identities_exact_match" in report["failed_gates"]


def test_5_incorrect_forward_return_detected():
    panel = _make_panel()
    prod_cal = prod_build_calendar(panel)
    prod_cal_idx = {d:i for i,d in enumerate(prod_cal)}
    ref_cal = _build_ref_calendar(panel)
    ref_cal_idx = _build_ref_cal_idx(ref_cal)
    prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    target = ref_cal[255]
    mask = (prod_panel["date"]==target) & (prod_panel["symbol"]=="S00")
    prod_panel.loc[mask, "fwd_exact_close_close_60_pct"] = float(prod_panel.loc[mask, "fwd_exact_close_close_60_pct"].iloc[0]) + 50.0
    rows = [evaluate_date(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, target, "sample", prod_panel=prod_panel)]
    res = pd.DataFrame(rows)
    assert float(res.loc[0, "ret_c_max_abs_err"]) > 1.0
    report, _ = _gates_from_res(res, _make_good_impact(panel,[target]))
    assert report["overall_pass"] is False
    assert "forward_return_numeric_agreement" in report["failed_gates"]


def test_6_missing_vs_finite_return_detected():
    panel = _make_panel()
    prod_cal = prod_build_calendar(panel)
    prod_cal_idx = {d:i for i,d in enumerate(prod_cal)}
    ref_cal = _build_ref_calendar(panel)
    ref_cal_idx = _build_ref_cal_idx(ref_cal)
    prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    target = ref_cal[255]
    rows = [evaluate_date(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, target, "sample", prod_panel=prod_panel)]
    res = pd.DataFrame(rows)
    # simulate missing-vs-finite outcome detected by actual calc (force one side NaN in result)
    res2 = res.copy()
    res2.loc[0, "ret_c_missing_vs_finite"] = 1
    res2.loc[0, "ret_c_max_abs_err"] = 0.0
    res2.loc[0, "ret_d_max_abs_err"] = 0.0
    report, details = _gates_from_res(res2, _make_good_impact(panel,[target]))
    assert details["mvf"] == 1
    assert report["overall_pass"] is False
    assert "missing_value_mask_exact_match" in report["failed_gates"]


def test_7_empty_boundary_evidence_detected():
    panel = _make_panel()
    res, dates = _eval_panel(panel)
    empty_impact = pd.DataFrame()  # empty evidence
    report, _ = _gates_from_res(res, empty_impact)
    assert report["overall_pass"] is False
    assert "top10_membership_agreement" in report["failed_gates"]
    assert "trend_exit_agreement_correctly_mapped" in report["failed_gates"]


def test_8_missing_forward_return_error_columns_detected():
    panel = _make_panel()
    res, dates = _eval_panel(panel)
    impact = _make_good_impact(panel, dates)
    bad = res.drop(columns=["ret_c_max_abs_err", "ret_d_max_abs_err", "ret_c_err_count", "ret_d_err_count"])
    report, details = _gates_from_res(bad, impact)
    assert details["forward_ret_c_max_err"] is None
    assert details["forward_ret_d_max_err"] is None
    assert report["overall_pass"] is False
    assert "forward_return_numeric_agreement" in report["failed_gates"]


def test_9_targeted_signal_error_050_detected():
    panel = _make_panel()
    res, dates = _eval_panel(panel)
    impact = _make_good_impact(panel, dates)
    bad = res.copy()
    bad.loc[bad.index[-1], "kind"] = "targeted"
    bad.loc[bad.index[-1], "signal_max_abs_err"] = 0.50
    bad.loc[bad.index[-1], "signal_pass"] = False
    report, details = _gates_from_res(bad, impact)
    assert details["signal_max"] == 0.50
    assert report["overall_pass"] is False
    assert "signal_values_within_tolerance" in report["failed_gates"]


def test_10_incorrect_top30_membership_detected():
    panel = _make_panel()
    res, dates = _eval_panel(panel)
    impact = _make_good_impact(panel, dates)
    bad_impact = impact.copy()
    bad_impact.loc[bad_impact.index[0], "correct_top30_membership_changes"] = 1
    report, details = _gates_from_res(res, bad_impact)
    assert details["top30_m"] == 1
    assert report["overall_pass"] is False
    assert "top30_membership_agreement" in report["failed_gates"]


def test_11_incorrect_research_trend_exit_membership_detected():
    panel = _make_panel()
    res, dates = _eval_panel(panel)
    impact = _make_good_impact(panel, dates)
    bad_impact = impact.copy()
    bad_impact.loc[bad_impact.index[0], "trend_exit_research_centered_lt_0_membership_changes"] = 1
    report, details = _gates_from_res(res, bad_impact)
    assert details["trend_research_m"] == 1
    assert report["overall_pass"] is False
    assert "trend_exit_agreement_correctly_mapped" in report["failed_gates"]


def test_12_incorrect_paper_trend_exit_membership_detected():
    panel = _make_panel()
    res, dates = _eval_panel(panel)
    impact = _make_good_impact(panel, dates)
    bad_impact = impact.copy()
    bad_impact.loc[bad_impact.index[0], "trend_exit_paper_centered_lt_025_membership_changes"] = 2
    report, details = _gates_from_res(res, bad_impact)
    assert details["trend_paper_m"] == 2
    assert report["overall_pass"] is False
    assert "trend_exit_agreement_correctly_mapped" in report["failed_gates"]
