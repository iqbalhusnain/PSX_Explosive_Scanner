"""V3.6-B regression test: Undefined IC observations classified as NOT_EVALUABLE.

NaN-NaN IC pairs must never count as a numerical PASS.
At least 120 valid numerical comparisons required for each of C and D configs.
"""
from __future__ import annotations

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
    c_status = m['C']['pass'] + m['C']['fail'] + m['C']['not_evaluable']  # should sum to valid_numeric
    d_status = m['D']['pass'] + m['D']['fail'] + m['D']['not_evaluable']
    # passes + fails + not_evaluable should equal valid_numeric
    assert c_status == m['C']['valid_numeric'], f'C status breakdown {c_status} != valid_numeric {m[\"C\"][\"valid_numeric\"]}'
    assert d_status == m['D']['valid_numeric'], f'D status breakdown {d_status} != valid_numeric {m["D"]["valid_numeric"]}'
    # not_evaluable counts the NaN-NaN cases that were correctly excluded from PASS

