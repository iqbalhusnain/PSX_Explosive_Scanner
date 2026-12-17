# V3.6 Independent Signal Review

## Authoritative stored signal formula (legacy donch_pos_252)
- `donch_pos_252` (stored, v2 build_features.py lineage) = ((adj_close - rolling_min_adj_close_252) / (rolling_max_adj_close_252 - rolling_min_adj_close_252)) - 0.5
- Rolling window: trailing 252 rows per symbol (min_periods=252), close/close extrema, zero range -> null/NaN.
- This is rank-equivalent to 0-1 close/close Donchian (`donch_close_252`) by affine shift +0.5.
- v3.1 engine `donch_close_252` uses the same close/close formula on [0,1] scale (clipped).
- v3.1 engine `donch_hl_252` / v3lib 126/189 donch_pos use adj_high/adj_low extrema (different formula family).

## Coverage
- Sample attempted: 280 (deterministic seed=20261217)
- Targeted attempted: 34
- C valid numeric/pass/fail/not-evaluable: 278/278/0/2
- D valid numeric/pass/fail/not-evaluable: 278/278/0/2
- Max signal abs error (sample): 5.066394805908203e-07
- Max signal rank abs error (sample): 1.0
- Missing-mask match (all sample): True
- Overall pass: True

## Tolerances (documented)
- signal=1e-06, rank=1.0, return=1e-06, ic=5e-05; identities/dates/membership require exact match.
