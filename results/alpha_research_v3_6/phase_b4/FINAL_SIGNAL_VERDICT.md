# Final Signal Verdict (V3.6-B.2)



## Overall pass

`True`



## Exact historical Donchian formula

`donch_pos_252 = ((adj_close - rolling_min_adj_close_252) / (rolling_max_adj_close_252 - rolling_min_adj_close_252)) - 0.5` (close/close, trailing 252 rows, min_periods=252, zero-range -> NaN)



## Exact intended frozen formula

Same close/close family. v3.1 engine exposes it as `donch_close_252` on [0,1] scale: `(adj_close - min_close_252)/(max_close_252-min_close_252)` clipped to [0,1], rank-equivalent to legacy `donch_pos_252`.



## Root cause of 0.50 discrepancy

Scale mismatch in the independent verifier (compared 0-1 close/close reconstruction to legacy -0.5..0.5 stored signal). Not a data/window/lookahead bug.



## Affected observations

- Wrong-scale artifact affected essentially all finite rows (systematic +0.5 offset).

- Correct-formula material mismatches (> 1e-06 or missing-vs-finite): 0 / 954566 (0.000000%).

- Missing-vs-finite: 0.



## Before/after max signal and rank errors

- Before (wrong-scale verifier): signal max abs err = 0.5000005066394806, rank max abs err = 1.0 (artifact).

- After (correct legacy formula): signal max abs err = 5.066394805908203e-07, rank max abs err = 1.0.



## Selection-boundary impact (correct formula)

- max Top-30 membership changes: 0

- max rank>60 exit membership changes: 0



## Independent verification counts

- C: attempted=240, valid=238, pass=238, fail=0, not_evaluable=2

- D: attempted=240, valid=238, pass=238, fail=0, not_evaluable=2



## Verdict

Mathematical validation is COMPLETE for the Donchian signal reconciliation. Ready for V3.6-B portfolio research sequencing (subject to normal phase gates).

