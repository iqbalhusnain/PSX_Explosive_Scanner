from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

def _valid_inputs():
    return dict(
        panel_fingerprint_ok=True,
        c_valid_numeric=240, d_valid_numeric=240,
        c_fail=0, d_fail=0, targeted_fail=0,
        signal_max_abs_err=1e-7, signal_tol=1e-6,
        rank_max_abs_err=1.0, rank_tol=1.0,
        missing_mask_match=True,
        eligible_symbol_identity_ok=True,
        forward_return_date_identity_ok=True,
        forward_return_numeric_max_abs_err=0.0,
        return_tol=1e-6,
        top10_membership_mismatches=0,
        top20_membership_mismatches=0,
        top30_membership_mismatches=0,
        rank60_exit_membership_mismatches=0,
        trend_exit_membership_mismatches=0,
        min_valid_comparisons=200,
    )

def _run_runner(tmp_path, name, inp):
    inp_path = tmp_path / f"{name}_input.json"
    out_dir = tmp_path / name
    inp_path.write_text(json.dumps(inp), encoding="utf-8")
    cmd = [sys.executable, "results/alpha_research_v3_6/run_phase_b2_reconcile.py", "--gate-input", str(inp_path), "--out", str(out_dir)]
    proc = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True)
    report_path = out_dir / "verification_summary.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else None
    return proc, report, out_dir

def test_control_valid_case_passes(tmp_path):
    proc, report, out = _run_runner(tmp_path, "control", _valid_inputs())
    assert proc.returncode == 0
    assert report["overall_pass"] is True
    assert (out / "verification_gates.csv").exists()

def test_a_missing_eligible_security(tmp_path):
    inp=_valid_inputs(); inp["eligible_symbol_identity_ok"]=False
    proc, report, _ = _run_runner(tmp_path, "a_missing_symbol", inp)
    assert proc.returncode != 0
    assert report["overall_pass"] is False
    assert "eligible_symbol_identities_exact_match" in report["failed_gates"]

def test_b_incorrect_forward_entry_date(tmp_path):
    inp=_valid_inputs(); inp["forward_return_date_identity_ok"]=False
    proc, report, _ = _run_runner(tmp_path, "b_bad_entry_date", inp)
    assert proc.returncode != 0
    assert report["overall_pass"] is False
    assert "forward_return_date_identities_exact_match" in report["failed_gates"]

def test_c_incorrect_forward_exit_date(tmp_path):
    inp=_valid_inputs(); inp["forward_return_date_identity_ok"]=False
    proc, report, _ = _run_runner(tmp_path, "c_bad_exit_date", inp)
    assert proc.returncode != 0
    assert report["overall_pass"] is False
    assert "forward_return_date_identities_exact_match" in report["failed_gates"]

def test_d_corrupted_forward_return(tmp_path):
    inp=_valid_inputs(); inp["forward_return_numeric_max_abs_err"]=0.5
    proc, report, _ = _run_runner(tmp_path, "d_bad_return", inp)
    assert proc.returncode != 0
    assert report["overall_pass"] is False
    assert "forward_return_numeric_agreement" in report["failed_gates"]

def test_e_missing_vs_finite_outcome(tmp_path):
    inp=_valid_inputs(); inp["missing_mask_match"]=False
    proc, report, _ = _run_runner(tmp_path, "e_missing_vs_finite", inp)
    assert proc.returncode != 0
    assert report["overall_pass"] is False
    assert "missing_value_mask_exact_match" in report["failed_gates"]

def test_f_changed_portfolio_selection_boundary(tmp_path):
    inp=_valid_inputs(); inp["top30_membership_mismatches"]=1
    proc, report, _ = _run_runner(tmp_path, "f_top30", inp)
    assert proc.returncode != 0
    assert report["overall_pass"] is False
    assert "top30_membership_agreement" in report["failed_gates"]

def test_g_empty_mandatory_comparison_table(tmp_path):
    inp=_valid_inputs(); inp["c_valid_numeric"]=0; inp["d_valid_numeric"]=0; inp["signal_max_abs_err"]=None; inp["rank_max_abs_err"]=None; inp["forward_return_numeric_max_abs_err"]=None; inp["top10_membership_mismatches"]=None
    proc, report, _ = _run_runner(tmp_path, "g_empty", inp)
    assert proc.returncode != 0
    assert report["overall_pass"] is False
    assert "min_200_valid_C" in report["failed_gates"]
