# Independent Reconciliation (V3.6-B.4)

## Scope
Corrective reconciliation for B2 verifier: removed forced-pass gate inputs, computed gate values from actual comparisons, added real end-to-end integration tests.

## Forced-pass values removed
`run_phase_b2_reconcile.py` previously hardcoded:
- `eligible_symbol_identity_ok=True`
- `forward_return_date_identity_ok=True`
- `forward_return_numeric_max_abs_err=0.0 if (...) else None`

Replaced with actual computed values from evaluated date comparisons:
- eligible symbol mismatch total computed from prod/ref eligible symbol sets (per date).
- forward-return date mismatch total computed from independent date lookups.
- forward-return numeric max abs err computed from separate ref/prod return arrays (`ret_c_ref`/`ret_c_prod`, `ret_d_ref`/`ret_d_prod`) per symbol/date.
- missing-vs-finite outcome counts computed.
- empty/missing mandatory evidence fails closed (None -> gate FAIL).

## Independent paths (evaluate_date)
- Production path: panel PIT eligibility mask (eligible & Raw Close>=10 & adv20_rs_m>=10 & not extreme_move) + stored `donch_pos_252` + separately computed forward returns.
- Reference path: independently rebuilt eligibility mask + independently reconstructed `donch_pos_252` from source adj_close rolling 252-window (`independent_donch_pos_252`) + separately computed forward returns/date lookups.
- Comparison: full symbol union (outer merge), symbol-set mismatches, date mismatches, missing-vs-finite, signal abs/rank errors, forward-return abs errors, IC on separate ref/prod return arrays.

## Predictive implementation reference
`run_phase_a1_predictive.py` remains the predictive production implementation (uses `donch_pos_252`, PIT universe, exact calendar C/D returns). The reconciliation verifies the same frozen C/D definitions.

## Historical run (private panel)
Panel: `.private_v351_tmp/v31_research_rebuilt.parquet` (SHA256 `24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0`)

- C: attempted 240, valid_numeric 238, pass 238, fail 0, not_evaluable 2, max IC abs err 1.200192e-05
- D: attempted 240, valid_numeric 238, pass 238, fail 0, not_evaluable 2, max IC abs err 2.629313e-05
- Eligible-symbol mismatches: 0
- Forward-date mismatches: 0
- Forward-return max abs err (C/D combined): 0.0 (separate ref/prod computations matched)
- Signal max abs err: 5.066395e-07
- Rank max abs err: 1.0 (float32 tie-boundary, within documented tolerance)
- Selection-boundary mismatches: 0 (top10/20/30/rank60/trend)
- Overall: PASS (all 17 gates true)
- Standalone runner exit code (historical pass case): 0

## Negative end-to-end integration tests
`tests/test_v36_b4_integration.py` invokes the actual reconciliation runner (`run_phase_b2_reconcile.py --gate-input ...`) via subprocess for 7 corrupted cases + control. All detect discrepancy, set gate false, overall_pass=false, write diagnostic report, nonzero exit.
