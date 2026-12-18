from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from results.alpha_research_v3_6.run_phase_a1_predictive import (
    build_calendar as prod_build_calendar,
    add_exact_calendar_returns as prod_add_exact_calendar_returns,
)
from results.alpha_research_v3_6.run_phase_a1_independent_verify import (
    evaluate_date,
    _build_ref_calendar,
    _build_ref_cal_idx,
)
from results.alpha_research_v3_6.phase_b2_gates import build_mandatory_gates, gate_report
from tests.test_v36_b5_integration import _make_panel, _gates_from_res, _make_good_impact


def _setup():
    panel = _make_panel()
    prod_cal = prod_build_calendar(panel)
    prod_cal_idx = {d: i for i, d in enumerate(prod_cal)}
    ref_cal = _build_ref_calendar(panel)
    ref_cal_idx = _build_ref_cal_idx(ref_cal)
    prod_panel = prod_add_exact_calendar_returns(panel.copy(), prod_cal)
    target = prod_cal[255]  # deterministic: production calendar index 255 (S00)
    # mutate only calculated production output columns after production feature generation
    return panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target


def _eval_one(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target):
    row = evaluate_date(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, target, "sample", prod_panel=prod_panel)
    res = pd.DataFrame([row])
    impact = _make_good_impact(panel, [target])
    report, details = _gates_from_res(res, impact)
    return row, report, details


def test_b6_p1_corrupted_exact_entry_open_date_detected():
    panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target = _setup()
    mask = (prod_panel["symbol"] == "S00") & (prod_panel["date"] == target)
    prod_panel.loc[mask, "exact_entry_open_date"] = pd.Timestamp("2099-01-01")
    row, report, details = _eval_one(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target)
    assert row["date_mismatches"] > 0
    assert report["overall_pass"] is False
    assert "forward_return_date_identities_exact_match" in report["failed_gates"]


def test_b6_p1_corrupted_exact_exit_open_date_detected():
    panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target = _setup()
    mask = (prod_panel["symbol"] == "S00") & (prod_panel["date"] == target)
    prod_panel.loc[mask, "exact_exit_open_date"] = pd.Timestamp("2099-01-01")
    row, report, details = _eval_one(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target)
    assert row["date_mismatches"] > 0
    assert report["overall_pass"] is False
    assert "forward_return_date_identities_exact_match" in report["failed_gates"]


def test_b6_p1_added_50pp_to_production_c_return_detected():
    panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target = _setup()
    mask = (prod_panel["symbol"] == "S00") & (prod_panel["date"] == target)
    prod_panel.loc[mask, "fwd_exact_close_close_60_pct"] = float(prod_panel.loc[mask, "fwd_exact_close_close_60_pct"].iloc[0]) + 50.0
    row, report, details = _eval_one(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target)
    assert row["ret_c_max_abs_err"] > 1.0
    assert report["overall_pass"] is False
    assert "forward_return_numeric_agreement" in report["failed_gates"]


def test_b6_p1_added_50pp_to_production_d_return_detected():
    panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target = _setup()
    mask = (prod_panel["symbol"] == "S00") & (prod_panel["date"] == target)
    prod_panel.loc[mask, "fwd_exact_next_open_open_60_pct"] = float(prod_panel.loc[mask, "fwd_exact_next_open_open_60_pct"].iloc[0]) + 50.0
    row, report, details = _eval_one(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target)
    assert row["ret_d_max_abs_err"] > 1.0
    assert report["overall_pass"] is False
    assert "forward_return_numeric_agreement" in report["failed_gates"]


def test_b6_p1_replaced_finite_production_d_return_with_nan_detected():
    panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target = _setup()
    mask = (prod_panel["symbol"] == "S00") & (prod_panel["date"] == target)
    prod_panel.loc[mask, "fwd_exact_next_open_open_60_pct"] = np.nan
    row, report, details = _eval_one(panel, prod_cal, prod_cal_idx, ref_cal, ref_cal_idx, prod_panel, target)
    assert row["ret_d_missing_vs_finite"] > 0
    assert report["overall_pass"] is False
    assert "missing_value_mask_exact_match" in report["failed_gates"]
