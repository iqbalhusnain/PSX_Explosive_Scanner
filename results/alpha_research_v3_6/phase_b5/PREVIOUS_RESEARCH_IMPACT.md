# Previous Research Impact (V3.6-B.2)















## What was affected







- The **phase_a1 independent verifier** had a formula-scale bug (compared close/close [0,1] reconstruction to stored legacy [-0.5,0.5]), producing a spurious 0.5 signal error and weak gating.







- The stored panel signal `donch_pos_252` itself is **not** corrupted; it matches the legacy close/close centered formula.















## What was NOT affected







- Predictive Phase A1 C/D results: they used stored `donch_pos_252` ranks; IC is invariant to affine scaling. The corrected verifier confirms C/D IC match within tolerance.







- v3.1 portfolio engine default (`donch_close_252`, 0-1 close/close) is the same formula family / rank-equivalent to legacy `donch_pos_252`.







- No strategy logic, no thresholds, no execution semantics were changed.















## Corrected predictive statistics (frozen protocol, unchanged)







Source: `results/alpha_research_v3_6/phase_a1/signal_comparison.csv` / `validation_manifest.json` (preserved).







```json







[
  {
    "n_dates": 2619,
    "mean_ic": 0.0920533231044479,
    "median_ic": 0.0964394329571352,
    "conventional_se": 0.0040465867083812,
    "hac_se": 0.0236125450335535,
    "hac_t": 3.8984922198619327,
    "hac_p_value": 9.679351014467232e-05,
    "ci95_hac_lo": 0.045772734838683,
    "ci95_hac_hi": 0.1383339113702127,
    "ci95_boot_lo": 0.0496236103918271,
    "ci95_boot_hi": 0.138822239032923,
    "effective_n": 40.0882795247441,
    "pct_positive_dates": 0.7010309278350515,
    "config": "A_legacy_row_based",
    "description": "Legacy signal (drop_unbuyable=True) with original row-based close-to-close 60-observation return.",
    "universe_mode": "legacy",
    "forward_return": "fwd_row_close_close_60_pct",
    "n_stock_obs_total": 263868,
    "n_stock_obs_with_fwd": 255194,
    "missing_forward_outcomes": 8674,
    "missing_forward_pct": 0.0328724968544878,
    "gate_mean_ic_gt_0": true,
    "gate_hac_t_gt_2": true,
    "gate_boot95_lo_gt_0": true,
    "gate_pass": true
  },
  {
    "n_dates": 2621,
    "mean_ic": 0.09152794209448,
    "median_ic": 0.0980498038050645,
    "conventional_se": 0.0040422623686311,
    "hac_se": 0.0235922349131989,
    "hac_t": 3.87957912555685,
    "hac_p_value": 0.0001046373594972,
    "ci95_hac_lo": 0.0452871616646101,
    "ci95_hac_hi": 0.1377687225243499,
    "ci95_boot_lo": 0.0493573450398668,
    "ci95_boot_hi": 0.138088037551228,
    "effective_n": 39.40198955204184,
    "pct_positive_dates": 0.6978252575352919,
    "config": "B_corrected_pit_row_based",
    "description": "Corrected PIT signal (no entry_unbuyable) with original row-based close-to-close 60-observation return.",
    "universe_mode": "corrected",
    "forward_return": "fwd_row_close_close_60_pct",
    "n_stock_obs_total": 264988,
    "n_stock_obs_with_fwd": 256217,
    "missing_forward_outcomes": 8771,
    "missing_forward_pct": 0.0330996120579045,
    "gate_mean_ic_gt_0": true,
    "gate_hac_t_gt_2": true,
    "gate_boot95_lo_gt_0": true,
    "gate_pass": true
  },
  {
    "n_dates": 2617,
    "mean_ic": 0.0923815520147536,
    "median_ic": 0.0995314053837408,
    "conventional_se": 0.0040490394897911,
    "hac_se": 0.0235857982142532,
    "hac_t": 3.916829575813392,
    "hac_p_value": 8.972112851173159e-05,
    "ci95_hac_lo": 0.0461533875148173,
    "ci95_hac_hi": 0.1386097165146899,
    "ci95_boot_lo": 0.049616383303079,
    "ci95_boot_hi": 0.1392724532591475,
    "effective_n": 41.14462986466332,
    "pct_positive_dates": 0.7034772640427971,
    "config": "C_corrected_pit_exact_calendar_close_close",
    "description": "Corrected PIT signal with exact exchange-calendar close-to-close return: adj_close[t+60cal]/adj_close[t]-1.",
    "universe_mode": "corrected",
    "forward_return": "fwd_exact_close_close_60_pct",
    "n_stock_obs_total": 264988,
    "n_stock_obs_with_fwd": 254668,
    "missing_forward_outcomes": 10320,
    "missing_forward_pct": 0.0389451597808202,
    "gate_mean_ic_gt_0": true,
    "gate_hac_t_gt_2": true,
    "gate_boot95_lo_gt_0": true,
    "gate_pass": true
  },
  {
    "n_dates": 2612,
    "mean_ic": 0.0899506420874743,
    "median_ic": 0.0980224673894882,
    "conventional_se": 0.0040595344209667,
    "hac_se": 0.0235517460086993,
    "hac_t": 3.8192770104708655,
    "hac_p_value": 0.0001338433911244,
    "ci95_hac_lo": 0.0437892199104236,
    "ci95_hac_hi": 0.136112064264525,
    "ci95_boot_lo": 0.0469774083985132,
    "ci95_boot_hi": 0.1367381706200686,
    "effective_n": 46.35295480894462,
    "pct_positive_dates": 0.695635528330781,
    "config": "D_corrected_pit_exact_calendar_next_open_open",
    "description": "Corrected PIT signal with exact exchange-calendar execution-aligned return: adj_open[t+61cal]/adj_open[t+1cal]-1.",
    "universe_mode": "corrected",
    "forward_return": "fwd_exact_next_open_open_60_pct",
    "n_stock_obs_total": 264988,
    "n_stock_obs_with_fwd": 253457,
    "missing_forward_outcomes": 11531,
    "missing_forward_pct": 0.0435151780457983,
    "gate_mean_ic_gt_0": true,
    "gate_hac_t_gt_2": true,
    "gate_boot95_lo_gt_0": true,
    "gate_pass": true
  }
]







```















## Verdict impact







- Prior predictive evidence remains valid (same signal, correct scale understood).







- Prior "independent signal verification PASS" was **invalidly gated** and is superseded by this reconciliation.







- Portfolio research remains blocked only by normal V3.6-B sequencing; this mathematical reconciliation is complete.







