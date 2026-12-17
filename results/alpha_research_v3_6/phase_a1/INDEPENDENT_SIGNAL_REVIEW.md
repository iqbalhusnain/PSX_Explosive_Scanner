# V3.6-B Independent Signal Review

## What was fixed
- Donchian signal is reconstructed independently from source OHLC prices (`adj_high/adj_low/adj_close`) using trailing 252-session window formula: `(adj_close - rolling_min_low_252)/(rolling_max_high_252 - rolling_min_low_252)`, zero range -> NaN. The precomputed `donch_pos_252` column is NOT used as input; it is only compared against.
- PIT eligibility, forward-return dates, forward returns, ranks, and daily Spearman IC are reconstructed independently from source panel.
- Verification compares reference-reconstructed signals/IC against production panel values and production IC calculations (both directions for signal; production IC vs reference IC).
- NaN/NaN IC pairs are classified as NOT_EVALUABLE, never PASS.

## Coverage
- Sample attempted: 200 (deterministic seed=20261217)
- Targeted attempted: 34 (month/year boundaries, end-of-sample, gap/suspension, recently-listed proximity)
- C valid numeric/pass/fail/not-evaluable: 198/198/0/2
- D valid numeric/pass/fail/not-evaluable: 198/198/0/2
- Max signal abs error (sample): 0.5000005066394806
- Max signal rank abs error (sample): 1.0
- Max C IC abs error (sample): 7.89646363424934e-06
- Max D IC abs error (sample): 6.451321959324852e-06

## Baseline reconfirmation
Exact-calendar close-close (C) and next-open-open (D) predictive baselines are recomputed by phase A1 runner (unchanged frozen settings) and must remain ~0.092382/3.91683 and ~0.089951/3.81928 respectively; see validation manifest / signal_comparison.csv.