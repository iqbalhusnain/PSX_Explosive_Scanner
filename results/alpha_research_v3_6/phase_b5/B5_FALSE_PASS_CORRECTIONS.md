# V3.6-B.5 Four False-Pass Corrections

## Fixes
- Defect 1 (calendar): `evaluate_date` now uses separate production calendar/index (`prod_build_calendar` from `run_phase_a1_predictive.py`, actual production calculation) and independent reference calendar/index built from sorted unique raw panel dates (`_build_ref_calendar`). Forward return dates are computed from both calendars and compared; mismatch increments `date_mismatches`. Production forward returns are calendar-driven from production calendar/index; reference forward returns are independently computed from reference calendar/index. Shared only raw source panel.
- Defect 2 (empty boundary evidence): `_impact_max` returns None when impact empty/missing/required columns missing; gates fail closed (None -> FAIL). `impact_evidence_ok` requires nonempty impact and all mandatory boundary columns.
- Defect 3 (missing forward-return evidence): removed 0.0 fallback. Requires separately measured nonempty numeric evidence for C and D (`ret_c_max_abs_err`/`ret_d_max_abs_err` present, finite values, err_count>0). Missing/invalid/insufficient => None => FAIL.
- Defect 4 (targeted sample errors): signal/rank/mask/identity/return gates computed from combined ordinary+targeted (`all_res`); sample/targeted reported separately and combined.
- Defect 5 (trend thresholds): verifies both authorized frozen thresholds with strict `<`: Research `donch_pos_252 < 0.00` (== uncentered `< 0.50`) and Paper `donch_pos_252 < +0.25` (== uncentered `< 0.75`). Both must pass. Precision-diff columns recorded (`trend_exit_research_precision_diff`, `trend_exit_paper_precision_diff`).

## Historical verification (private panel SHA256 24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0)
- overall_pass=True (all 17 gates PASS)
- C: attempted 240, valid_numeric 238, pass 238, fail 0, not_evaluable 2, max_abs_err 2.6293129198579068e-05
- D: attempted 240, valid_numeric 238, pass 238, fail 0, not_evaluable 2, max_abs_err 2.6293129198579068e-05
- signal_max_abs_err (combined sample+targeted): 5.066394805908203e-07
- signal_rank_max_abs_err (combined): 1.0
- eligible_symbol_mismatches total: 0
- date_mismatches total: 0
- ret_c_max_abs_err: 0.0
- ret_d_max_abs_err: 0.0
- ret_c_missing_vs_finite total: 0
- ret_d_missing_vs_finite total: 0
- impact rows (boundary evidence): 200
- trend research (centered < 0.00 / uncentered < 0.50) membership mismatches max: 0
- trend paper (centered < +0.25 / uncentered < 0.75) membership mismatches max: 0
- trend research precision-diff count max: 0
- trend paper precision-diff count max: 0
- Both authorized trend thresholds tested: YES (strict <).
