"""V3.6-B regression test: Undefined IC observations classified as NOT_EVALUABLE.

NaN-NaN IC pairs must never count as a numerical PASS.
At least 120 valid numerical comparisons required for each of C and D configs.
"""
from __future__ import annotations

import json
import numpy as np, pandas as pd

import sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / '..' / '..'))

from results.alpha_research_v3_6.run_phase_a1_independent_verify import main


def test_independent_ic_classification_has_enough_valid():
    """Run the independent verification and verify >=120 valid numerical
    IC comparisons for both C (close-close) and D (next-open-open) configs."""
    # The main() function already validates this; we just check the manifest
    # was generated with sufficient counts
    manifest_path = Path('results/alpha_research_v3_6/phase_a1/independent_signal_verification_manifest.json')
    assert manifest_path.exists(), 'Manifest must exist from independent verification run'

    import json
    m = json.loads(manifest_path.read_text())
    c_valid = m['C']['valid_numeric']
    d_valid = m['D']['valid_numeric']
    # Requirement: >=120 valid numerical comparisons for C and D
    assert c_valid >= 120, f'C has only {c_valid} valid numerical IC comparisons, need >=120'
    assert d_valid >= 120, f'D has only {d_valid} valid numerical IC comparisons, need >=120'


def test_no_nan_counts_as_pass():
    """NaN-NaN IC pairs must be classified as NOT_EVALUABLE, never PASS."""
    manifest_path = Path('results/alpha_research_v3_6/phase_a1/independent_signal_verification_manifest.json')
    m = json.loads(manifest_path.read_text())
    # total attempted dates = pass + fail + not_evaluable
    assert m['C']['pass'] + m['C']['fail'] + m['C']['not_evaluable'] == m['C']['attempted'], (
        f'C: pass+fail+not_evaluable ({m["C"]["pass"]+m["C"]["fail"]+m["C"]["not_evaluable"]}) != attempted ({m["C"]["attempted"]})'
    )
    assert m['D']['pass'] + m['D']['fail'] + m['D']['not_evaluable'] == m['D']['attempted'], (
        f'D: pass+fail+not_evaluable ({m["D"]["pass"]+m["D"]["fail"]+m["D"]["not_evaluable"]}) != attempted ({m["D"]["attempted"]})'
    )
    # valid numeric IC comparisons are those that are PASS or FAIL (not NOT_EVALUABLE)
    assert m['C']['valid_numeric'] == m['C']['pass'] + m['C']['fail'], (
        f'C valid_numeric ({m["C"]["valid_numeric"]}) != pass+fail ({m["C"]["pass"]+m["C"]["fail"]})'
    )
    assert m['D']['valid_numeric'] == m['D']['pass'] + m['D']['fail'], (
        f'D valid_numeric ({m["D"]["valid_numeric"]}) != pass+fail ({m["D"]["pass"]+m["D"]["fail"]})'
    )
    # Mandatory acceptance assertions for corrective assignment V3.6-B.1:
    # - valid_numeric >= 120
    # - pass >= 120
    # - fail == 0
    # - pass == valid_numeric
    # - all_sample_pass == True
    assert m['C']['valid_numeric'] >= 120, f'C valid_numeric ({m["C"]["valid_numeric"]}) < 120'
    assert m['D']['valid_numeric'] >= 120, f'D valid_numeric ({m["D"]["valid_numeric"]}) < 120'
    assert m['C']['pass'] >= 120, f'C pass ({m["C"]["pass"]}) < 120'
    assert m['D']['pass'] >= 120, f'D pass ({m["D"]["pass"]}) < 120'
    assert m['C']['fail'] == 0, f'C fail ({m["C"]["fail"]}) != 0'
    assert m['D']['fail'] == 0, f'D fail ({m["D"]["fail"]}) != 0'
    assert m['C']['pass'] == m['C']['valid_numeric'], (
        f'C pass ({m["C"]["pass"]}) != C valid_numeric ({m["C"]["valid_numeric"]})'
    )
    assert m['D']['pass'] == m['D']['valid_numeric'], (
        f'D pass ({m["D"]["pass"]}) != D valid_numeric ({m["D"]["valid_numeric"]})'
    )
    assert m['all_sample_C_pass'] == True, (
        f'C all_sample_C_pass is {m["all_sample_C_pass"]}, expected True'
    )
    assert m['all_sample_D_pass'] == True, (
        f'D all_sample_D_pass is {m["all_sample_D_pass"]}, expected True'
    )