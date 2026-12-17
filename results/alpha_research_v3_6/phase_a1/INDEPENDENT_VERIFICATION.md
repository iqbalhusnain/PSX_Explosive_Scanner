# V3.6-A.1 Independent Verification

## Method
- Standalone reference logic in `run_phase_a1_independent_verify.py` (separate script). It reconstructs calendar, PIT eligibility, signal/ranks, exact forward dates, forward returns, and daily Spearman IC directly from the source panel.
- No import/use of production signal/eligibility/forward-return/IC functions from v3lib or the phase-a1 runner; no reuse of production-prepared universe/forward-return columns.
- Two independent reference implementations compared per date: (1) dict/map lookup + vectorized Spearman, (2) merge-based lookup + same Spearman formula. Both built only from source panel.
- Panel SHA256 verified: `24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0`

## Coverage
- Dates verified: 120 (random seed=20261217, n_target=120 plus targeted dates)
- Targeted cases included: month/year boundaries, end-of-sample, gap/suspension dates, recently-listed proximity dates (as available in valid-date set).

## Results
- All dates matched: True
- C max abs IC error: 0.0
- D max abs IC error: 0.0
- C max abs return error: 0.0
- D max abs return error: 0.0
- C max abs signal error: 0.0
- D max abs signal error: 0.0
- Eligible symbol set mismatches: 0
- Valid C symbol set mismatches: 0
- Valid D symbol set mismatches: 0

## Mismatches
- None.

## Tolerance
- Exact identity required for dates and symbol sets. Floating comparisons use abs err <= 1e-9 (well within stored float precision of panel/source math).