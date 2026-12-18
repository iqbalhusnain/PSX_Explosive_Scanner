# Donchian Feature Lineage (V3.6-B.2)















## Scope







This report resolves the historical Donchian formula discrepancy, the 0.50 signal error, and the incomplete independent verification gates.















## Feature lineage table















| Feature | Source file / function | Formula | Historical purpose | Source price columns | Lookback | Zero-range | Stored panel | Predictive research | Historical portfolio |







|---|---|---|---|---|---|---|---|---|---|







| `donch_pos_252` (legacy) | `.private_v351_tmp/build_features.py` (v2 feature builder) | `((adj_close - rolling_min_adj_close_252)/(rolling_max_adj_close_252 - rolling_min_adj_close_252)) - 0.5` | V2/V3 slow-trend position signal (centered) | `adj_close` (close used for current + extrema) | 252 rows, trailing, min_periods=252 | null/NaN when range==0 | YES (column `donch_pos_252`) | YES (phase_a1 uses `donch_pos_252`) | Indirectly equivalent (portfolio uses 0-1 close variant) |







| `donch_close_252` (0-1) | `results/alpha_research_v3_1/v31_engine.py::add_features()` | `((adj_close - rolling_min_adj_close_252)/(rolling_max_adj_close_252 - rolling_min_adj_close_252)).clip(0,1)` | V3.1 standardized close/close channel | `adj_close` | 252 rows, trailing, min_periods=252 | NaN when range==0 | YES (column `donch_close_252`) | No (not used by phase_a1 predictive) | YES (v31 engine default score_col=`donch_close_252`) |







| `donch_hl_252` (0-1) | `results/alpha_research_v3_1/v31_engine.py::add_features()` | `((adj_close - rolling_min_adj_low_252)/(rolling_max_adj_high_252 - rolling_min_adj_low_252)).clip(0,1)` | V3.1 high/low channel variant | `adj_close`, `adj_high`, `adj_low` | 252 rows, trailing, min_periods=252 | NaN when range==0 | YES (column `donch_hl_252`) | No | Available as variant (not default) |







| `donch_pos_126/189` (v3lib) | `results/alpha_research_v3/v3lib.py::add_v3_features()` | `(adj_close - rolling_min_adj_low_w)/(rolling_max_adj_high_w - rolling_min_adj_low_w)` (no clip, no -0.5) | V3 feature add (note: uses HL extrema, unlike 252 stored) | `adj_close`,`adj_high`,`adj_low` | 126/189 rows | NaN when range==0 | Not the 252 stored column | No (252 used) | No |







| Independent reference (this phase) | `results/alpha_research_v3_6/run_phase_a1_independent_verify.py` | same as legacy / close / HL as named | Verification only | source OHLC columns only | 252 rows trailing | NaN when range==0 | No (comparison only) | No | No |















## Answers (evidence-based)







- **A. Which formula generated the historical stored feature (`donch_pos_252`)?** Close/close centered: `(adj_close - min_close_252)/(max_close_252 - min_close_252) - 0.5`, computed from adjusted close rolling extrema (v2 `build_features.py`). Confirmed by scale identity: `stored_donch_pos_252 == stored_donch_close_252 - 0.5` within float noise (max abs err 5.004133238895037e-07).







- **B. Which formula was intended by the original research?** The v3.1 engine comment states: "The inherited 252-day Donchian used rolling closes on a -0.5..+0.5 scale." The v2 builder implements that exact formula. Intended original = close/close centered [-0.5,0.5].







- **C. Which formula generated the reported predictive results?** Phase A1 predictive used stored `donch_pos_252` (close/close centered). Ranks/IC are invariant to affine shift, so predictive IC is identical to close/close [0,1].







- **D. Which formula generated the historical portfolio results?** v3.1 portfolio engine default is `donch_close_252` (close/close [0,1], clipped). Same formula family and rank-equivalent to stored `donch_pos_252`.















## Naming inconsistency (preserved, documented)







`donch_pos_252` (stored, centered close/close) and v3lib's `donch_pos_126/189` (HL, 0-1) share a name pattern but differ in formula family. v3.1 engine separates them as `donch_close_*` and `donch_hl_*`. No formula was selected by IC/profitability; this report preserves identities.







