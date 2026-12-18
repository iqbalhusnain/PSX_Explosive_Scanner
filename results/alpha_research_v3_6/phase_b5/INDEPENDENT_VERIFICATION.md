# Independent Verification / Selection Impact (V3.6-B.2)















## Correct-formula comparison (stored legacy vs independent legacy reconstruction)







Sample/targeted dates evaluated: 200







- max Top-10 membership changes: 0







- max Top-20 membership changes: 0







- max Top-30 membership changes: 0







- max rank>60 exit membership changes: 0







- sum Top-30 membership changes: 0







- trend-exit (< -0.25 legacy / <0.25 close) membership changes: 0 / 0















## Wrong-scale comparison (old verifier bug: stored legacy [-0.5,0.5] vs close [0,1])







This demonstrates the old 0.5 artifact; it is NOT a real signal discrepancy.







- max Top-30 membership changes: 0







- max rank abs err effect is captured by the 0.5 constant offset on values; ranks remain identical because affine shift preserves ordering.















## HL vs Close family (different formula, informational only)







- max Top-30 membership changes: 18















## Verification summary







```json







{
  "panel_sha256": "24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0",
  "tolerances": {
    "signal": 1e-06,
    "rank": 1.0,
    "return": 1e-06,
    "ic": 5e-05,
    "identity": "exact"
  },
  "sample_dates": 240,
  "targeted_dates": 34,
  "C": {
    "attempted": 240,
    "valid_numeric": 238,
    "pass": 238,
    "fail": 0,
    "not_evaluable": 2,
    "max_abs_err": 2.6293129198579068e-05
  },
  "D": {
    "attempted": 240,
    "valid_numeric": 238,
    "pass": 238,
    "fail": 0,
    "not_evaluable": 2,
    "max_abs_err": 2.6293129198579068e-05
  },
  "C_targeted": {
    "attempted": 34,
    "valid_numeric": 31,
    "pass": 31,
    "fail": 0,
    "not_evaluable": 3,
    "max_abs_err": 1.4929665458129904e-05
  },
  "D_targeted": {
    "attempted": 34,
    "valid_numeric": 31,
    "pass": 31,
    "fail": 0,
    "not_evaluable": 3,
    "max_abs_err": 1.541948879763e-05
  },
  "signal_max_abs_err_sample": 5.066394805908203e-07,
  "signal_rank_max_abs_err_sample": 1.0,
  "missing_mask_match_all_sample": true,
  "missing_vs_finite_total_panel": 0,
  "gates": {
    "panel_fingerprint_ok": true,
    "min_200_valid_C": true,
    "min_200_valid_D": true,
    "zero_fail_C": true,
    "zero_fail_D": true,
    "zero_fail_targeted": true,
    "signal_values_within_tolerance": true,
    "signal_ranks_reconciled": true,
    "missing_value_mask_exact_match": true,
    "eligible_symbol_identities_exact_match": true,
    "forward_return_date_identities_exact_match": true,
    "forward_return_numeric_agreement": true,
    "top10_membership_agreement": true,
    "top20_membership_agreement": true,
    "top30_membership_agreement": true,
    "rank60_exit_membership_agreement": true,
    "trend_exit_agreement_correctly_mapped": true
  },
  "failed_gates": [],
  "overall_pass": true
}







```







