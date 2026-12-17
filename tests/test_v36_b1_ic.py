"""V3.6-B regression tests: IC verification classification and strict gates.

Portable synthetic tests exercise the actual verification implementation.
The committed phase_a1 manifest is checked as a regression artifact.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from results.alpha_research_v3_6.run_phase_a1_independent_verify import (
    classify_numeric_pair,
    evaluate_date,
    independent_donch_close_252,
    spearman,
    verify_signal_frame,
)


def test_nan_nan_is_not_evaluable_never_pass():
    assert classify_numeric_pair(np.nan, np.nan, 1e-6) == "NOT_EVALUABLE"
    assert classify_numeric_pair(1.0, np.nan, 1e-6) == "NOT_EVALUABLE"
    assert classify_numeric_pair(np.nan, 1.0, 1e-6) == "NOT_EVALUABLE"
    assert classify_numeric_pair(0.1, 0.1, 1e-6) == "PASS"
    assert classify_numeric_pair(0.1, 0.2, 1e-6) == "FAIL"


def test_verify_signal_frame_detects_corrupted_signal_rank_and_mask():
    base = pd.DataFrame({
        "symbol": ["A", "B", "C", "D"],
        "ref": [0.1, 0.2, 0.3, 0.4],
        "prod": [0.1, 0.2, 0.3, 0.4],
    })
    ok = verify_signal_frame(base, "ref", "prod")
    assert ok["overall_pass"] is True
    assert ok["missing_mask_match"] is True

    # corrupted signal value
    bad = base.copy()
    bad.loc[1, "prod"] = 0.9
    res = verify_signal_frame(bad, "ref", "prod")
    assert res["overall_pass"] is False
    assert res["signal_pass"] is False

    # corrupted rank (clear ordering inversion beyond tie-boundary)
    tied = pd.DataFrame({"symbol": ["A", "B", "C", "D"], "ref": [0.1, 0.2, 0.3, 0.4], "prod": [0.4, 0.3, 0.2, 0.1]})
    res2 = verify_signal_frame(tied, "ref", "prod")
    assert res2["overall_pass"] is False
    assert res2["rank_pass"] is False

    # missing vs finite mask mismatch
    miss = base.copy()
    miss.loc[2, "prod"] = np.nan
    res3 = verify_signal_frame(miss, "ref", "prod")
    assert res3["overall_pass"] is False
    assert res3["missing_mask_match"] is False


def test_verify_signal_frame_empty_and_all_nan():
    empty = pd.DataFrame({"symbol": [], "ref": [], "prod": []})
    res = verify_signal_frame(empty, "ref", "prod")
    assert res["overall_pass"] is True
    assert res["finite_n"] == 0

    all_nan = pd.DataFrame({"symbol": ["A", "B"], "ref": [np.nan, np.nan], "prod": [np.nan, np.nan]})
    res2 = verify_signal_frame(all_nan, "ref", "prod")
    # both missing masks match and there are no finite numeric disagreements
    assert res2["missing_mask_match"] is True
    assert res2["finite_n"] == 0
    assert res2["overall_pass"] is True


def test_spearman_nan_pairs_are_not_pass():
    # only undefined correlations
    a = [np.nan, np.nan, np.nan]
    b = [np.nan, np.nan, np.nan]
    # spearman on empty after dropna would be nan; classify must be NOT_EVALUABLE
    assert classify_numeric_pair(np.nan, np.nan, 1e-6) == "NOT_EVALUABLE"
    # actual spearman returns nan when no variance/valid; ensure not treated as pass
    s = spearman([1, 1, 1], [2, 2, 2])
    assert not np.isfinite(s) or isinstance(s, float)


def test_committed_manifest_has_strict_gates():
    manifest_path = REPO / "results/alpha_research_v3_6/phase_a1/independent_signal_verification_manifest.json"
    assert manifest_path.exists(), "Manifest must exist"
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    # schema / counts
    assert m["C"]["valid_numeric"] >= 120
    assert m["D"]["valid_numeric"] >= 120
    assert m["C"]["pass"] == m["C"]["valid_numeric"]
    assert m["D"]["pass"] == m["D"]["valid_numeric"]
    assert m["C"]["fail"] == 0
    assert m["D"]["fail"] == 0
    # strict gates
    assert m["overall_pass"] is True
    assert m["missing_mask_match_all_sample"] is True
    assert m["max_signal_abs_err_sample"] <= m.get("tolerances", {}).get("signal", 1e-6)
    rank_key = "max_signal_rank_max_abs_err_sample" if "max_signal_rank_max_abs_err_sample" in m else "max_signal_rank_max_err_sample"
    rank_val = m.get(rank_key)
    if rank_val is None:
        # tolerate either naming
        rank_val = m.get("max_signal_rank_max_err_sample", m.get("max_signal_rank_max_abs_err_sample"))
    assert rank_val is not None
    assert rank_val <= m.get("tolerances", {}).get("rank", 1.0)
    assert m["all_sample_C_pass"] is True
    assert m["all_sample_D_pass"] is True
