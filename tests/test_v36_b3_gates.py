from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from results.alpha_research_v3_6.phase_b2_gates import build_mandatory_gates, gate_report


def _valid_inputs():
    return dict(
        panel_fingerprint_ok=True,
        c_valid_numeric=200,
        d_valid_numeric=200,
        c_fail=0,
        d_fail=0,
        targeted_fail=0,
        signal_max_abs_err=1e-7,
        signal_tol=1e-6,
        rank_max_abs_err=1.0,
        rank_tol=1.0,
        missing_mask_match=True,
        eligible_symbol_identity_ok=True,
        forward_return_date_identity_ok=True,
        forward_return_numeric_max_abs_err=0.0,
        return_tol=5e-5,
        top10_membership_mismatches=0,
        top20_membership_mismatches=0,
        top30_membership_mismatches=0,
        rank60_exit_membership_mismatches=0,
        trend_exit_membership_mismatches=0,
        min_valid_comparisons=200,
    )


def test_valid_case_passes():
    res = gate_report(build_mandatory_gates(**_valid_inputs()))
    assert res["overall_pass"] is True
    assert res["failed_gates"] == []


def test_each_corrupted_case_fails_independently():
    cases = [
        ("panel_fingerprint_ok", False),
        ("c_valid_numeric", 0),
        ("c_valid_numeric", 199),
        ("c_fail", 1),
        ("d_fail", 1),
        ("targeted_fail", 1),
        ("signal_max_abs_err", 0.50),
        ("rank_max_abs_err", 2.0),
        ("missing_mask_match", False),
        ("eligible_symbol_identity_ok", False),
        ("forward_return_date_identity_ok", False),
        ("forward_return_numeric_max_abs_err", 0.01),
        ("top10_membership_mismatches", 1),
        ("top20_membership_mismatches", 1),
        ("top30_membership_mismatches", 1),
        ("rank60_exit_membership_mismatches", 1),
        ("trend_exit_membership_mismatches", 1),
        ("c_valid_numeric", 0),  # zero valid comparisons (also covered)
    ]
    # include explicit NaN-only / missing evidence case
    cases.extend([
        ("signal_max_abs_err", None),
        ("rank_max_abs_err", None),
        ("forward_return_numeric_max_abs_err", None),
    ])

    seen = set()
    for key, bad in cases:
        inp = _valid_inputs()
        inp[key] = bad
        gates = build_mandatory_gates(**inp)
        res = gate_report(gates)
        assert res["overall_pass"] is False, (key, bad)
        assert len(res["failed_gates"]) >= 1, (key, bad)
        # the changed gate should be among failures (or equivalent)
        seen.add(key)
    # ensure we covered required cases
    required = {
        "panel_fingerprint_ok", "c_valid_numeric", "c_fail", "d_fail", "targeted_fail",
        "signal_max_abs_err", "rank_max_abs_err", "missing_mask_match",
        "eligible_symbol_identity_ok", "forward_return_date_identity_ok",
        "forward_return_numeric_max_abs_err", "top30_membership_mismatches",
        "rank60_exit_membership_mismatches", "trend_exit_membership_mismatches",
    }
    assert required.issubset(seen)


def test_nan_only_sample_fails():
    inp = _valid_inputs()
    inp["c_valid_numeric"] = 0
    inp["d_valid_numeric"] = 0
    inp["c_fail"] = 0
    inp["d_fail"] = 0
    inp["signal_max_abs_err"] = None
    inp["rank_max_abs_err"] = None
    res = gate_report(build_mandatory_gates(**inp))
    assert res["overall_pass"] is False
    assert "min_200_valid_C" in res["failed_gates"]
    assert "min_200_valid_D" in res["failed_gates"]


def test_cli_subprocess_nonzero_on_failure(tmp_path):
    inp = _valid_inputs()
    inp["c_valid_numeric"] = 0
    inp["signal_max_abs_err"] = 0.50
    inp["top30_membership_mismatches"] = 1
    input_path = tmp_path / "gate_input.json"
    out_path = tmp_path / "gate_report.json"
    input_path.write_text(json.dumps(inp), encoding="utf-8")

    cmd = [sys.executable, "results/alpha_research_v3_6/phase_b2_gates.py", "--input", str(input_path), "--out", str(out_path)]
    proc = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True)

    assert proc.returncode != 0
    assert out_path.exists()
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["overall_pass"] is False
    assert "min_200_valid_C" in report["failed_gates"]
    assert "signal_values_within_tolerance" in report["failed_gates"]
    assert "top30_membership_agreement" in report["failed_gates"]
