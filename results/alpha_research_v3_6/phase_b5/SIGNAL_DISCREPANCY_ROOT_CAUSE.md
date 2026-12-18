# Signal Discrepancy Root Cause (V3.6-B.2)















## Observed symptom (preserved failing-before evidence)







Phase A1 independent verification manifest (`results/alpha_research_v3_6/phase_a1/independent_signal_verification_manifest.json`) reported:







- `max_signal_abs_err_sample = 0.5000005066394806`







- `max_signal_rank_abs_err_sample = 1.0`







- C/D IC max abs err ~7.9e-06 / ~6.45e-06







- but `all_sample_C_pass=true`, `all_sample_D_pass=true` (gate defect: only IC was gated)















## Root cause (numerical)







The independent verifier reconstructed **close/close Donchian on [0,1] scale**:







`(adj_close - rolling_min_adj_close_252) / (rolling_max_adj_close_252 - rolling_min_adj_close_252)`















But the stored `donch_pos_252` column is the **legacy close/close Donchian on [-0.5,0.5] scale**:







`((adj_close - rolling_min_adj_close_252) / (rolling_max_adj_close_252 - rolling_min_adj_close_252)) - 0.5`















Therefore the difference is a constant +0.5 scale offset (plus tiny float noise), not a window/alignment/price-source bug.















## Evidence







- stored `donch_pos_252` range: [-0.5, 0.5]







- stored `donch_close_252` range: [0, 1]







- max |stored_pos - (stored_close - 0.5)| = 5.004133238895037e-07







- max |stored_pos - independent_close_0_1| (wrong-scale comparison) = 0.5000005004133239







- max |stored_pos - independent_legacy_pos| (correct formula) = 5.004133238895037e-07







- max |stored_close - independent_close_0_1| = 0.0







- max |stored_hl - independent_hl_0_1| = 0.0















## Discrepancy buckets (correct-formula comparison: stored donch_pos_252 vs independent legacy)







{
  "gt_0_le_1e-8": 585404,
  "gt_1e-8_le_1e-6": 197986,
  "exact_equality": 171176
}















- Total rows: 954566







- Finite mismatches (abs err > 0): 783390







- Material mismatches (> 1e-06 or missing-vs-finite): 0 (0.000000%)







- Max finite abs err: 5.004133238895037e-07







- Missing-vs-finite count: 0







- Both-NaN count: 119065















## Earliest mismatch (manual 252-window reconstruction)







```json







{
  "symbol": "ABL",
  "date": "2016-01-08",
  "window_first_date": "2015-01-01",
  "window_last_date": "2016-01-08",
  "window_rows": 252,
  "valid_close_obs": 252,
  "current_adj_close": 29.681095123291016,
  "rolling_max_adj_close_252": 35.391151428222656,
  "rolling_min_adj_close_252": 27.480363845825195,
  "rolling_max_adj_high_252": 35.68086242675781,
  "rolling_min_adj_low_252": 27.059513092041016,
  "denom_close_close": 7.910787582397461,
  "denom_high_low": 8.621349334716797,
  "manual_close_close_0_1": 0.2781937012646801,
  "manual_high_low_0_1": 0.3040802465448544,
  "manual_legacy_pos_centered": -0.22180629873531987,
  "stored_donch_pos_252": -0.22180630266666412,
  "stored_donch_close_252": 0.2781937012646801,
  "stored_donch_hl_252": 0.3040802465448544,
  "independent_legacy_pos": -0.22180629873531987,
  "independent_close_0_1": 0.2781937012646801,
  "independent_hl_0_1": 0.3040802465448544,
  "manual_matches_stored_legacy": true,
  "manual_matches_independent_legacy": true
}







```















## Largest mismatch (manual 252-window reconstruction)







```json







{
  "symbol": "NCPL",
  "date": "2016-06-06",
  "window_first_date": "2015-06-01",
  "window_last_date": "2016-06-06",
  "window_rows": 252,
  "valid_close_obs": 252,
  "current_adj_close": 10.962654113769531,
  "rolling_max_adj_close_252": 12.320510864257812,
  "rolling_min_adj_close_252": 10.754735946655273,
  "rolling_max_adj_high_252": 12.43006420135498,
  "rolling_min_adj_low_252": 10.702213287353516,
  "denom_close_close": 1.565774917602539,
  "denom_high_low": 1.7278509140014648,
  "manual_close_close_0_1": 0.13278930756702564,
  "manual_high_low_0_1": 0.15073107541024505,
  "manual_legacy_pos_centered": -0.36721069243297433,
  "stored_donch_pos_252": -0.3672111928462982,
  "stored_donch_close_252": 0.13278930756702564,
  "stored_donch_hl_252": 0.15073107541024505,
  "independent_legacy_pos": -0.36721069243297433,
  "independent_close_0_1": 0.13278930756702564,
  "independent_hl_0_1": 0.15073107541024505,
  "manual_matches_stored_legacy": true,
  "manual_matches_independent_legacy": true
}







```















## What the 0.50 was NOT







- Not a lookahead/window-boundary shift.







- Not a high/low vs close/close source-column mismatch.







- Not a float32 rounding issue (float noise is ~5e-7 max; the 0.5 was systematic scale offset).







- Not a missing-value substitution.















## Gate defect







The old verifier marked `all_sample_C_pass=true` because it gated only IC abs err (<=5e-5) and ignored the 0.50 signal error. This is corrected: overall_pass now requires signal, rank, missing-mask, IC, and selection-boundary/identity gates.







