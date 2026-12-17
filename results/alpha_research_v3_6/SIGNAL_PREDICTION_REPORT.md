# V3.6 Phase A — Signal Prediction Report

## Scope
Phase 1-2 only (causality + predictive validation). No calendar-month implementation, no portfolio replays, no strategy optimization, no final economic classification.

## Inputs (verified)
- Panel: `.private_v351_tmp/v31_research_rebuilt.parquet` (local/private)
- SHA256: `24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0`
- Rows: 954,566; symbols: 538; sessions: 2,935; 2015-01-01..2026-12-14; dup (date,symbol)=0
- Frozen protocol commit: `ee4978b51fd2b63e84176e0c9f334a7f05b4b6a4` (pushed to origin/main)

## Frozen settings (from protocol)
- Signal: `donch_pos_252`
- Horizon: 60 sessions
- Min cross-section: 40 eligible securities/date
- HAC lags: 60
- Block bootstrap: block=60, seed=20261217, replications=5000
- Legacy reproduction target: mean IC 0.092053, HAC t 3.8985, n_dates 2619

## Calculations
- **A (Legacy, reproduced):** `L.eligible(drop_unbuyable=True)` (next-open exclusion/leakage present), close-to-close 60-session forward return (`adj_close[t+60]/adj_close[t]-1`, %).
- **B (Corrected PIT):** PIT eligibility only (no `entry_unbuyable`), same close-to-close 60-session forward return. Does not condition on future execution feasibility.
- **C (Corrected + execution-aligned diagnostic):** same PIT signal universe as B; execution-aligned forward return `adj_open[t+61]/adj_open[t+1]-1` (enter next open after signal, exit 60 sessions later at open). Diagnostic only.

## Three-row comparison

| Config | n dates | stock obs (with fwd) | missing fwd (%) | mean IC | median IC | HAC SE (from t) | HAC t | p | 95% CI (normal, HAC) | 95% CI (block bootstrap) | eff. N | % positive | annualized IC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A legacy (next-open exclusion) | 2619 | 255,194 | 3.29% | 0.092053 | 0.096439 | 0.023613 | 3.8985 | 9.68e-05 | [0.04577, 0.13833] | [0.04962, 0.13882] | 40.09 | 70.10% | 1.4613 |
| B corrected PIT | 2621 | 256,217 | 3.31% | 0.091528 | 0.098050 | 0.023592 | 3.8796 | 0.000105 | [0.04529, 0.13777] | [0.04936, 0.13809] | 39.40 | 69.78% | 1.4530 |
| C corrected exec-aligned (diagnostic) | 2620 | 256,052 | 3.37% | 0.088920 | 0.094221 | 0.023587 | 3.7698 | 0.000163 | [0.04269, 0.13515] | [0.04677, 0.13567] | 44.21 | 69.05% | 1.4116 |

## Change after correcting leakage
- Legacy A reproduces the prior target: mean IC 0.092053, HAC t 3.8985, n_dates 2619.
- Corrected PIT B vs A: mean IC **-0.000525** (-0.57%), HAC t **-0.0189**, n_dates +2, missing-forward rate slightly higher (3.31% vs 3.29%). Effect is small; predictive signal remains positive.
- Execution-aligned diagnostic C vs B: mean IC -0.002608 (-2.85%), HAC t -0.1098; still positive.

## Quantiles / monotonicity (mean 60-session forward return, %)
- A: Q1 2.33, Q2 3.20, Q3 3.32, Q4 4.92, Q5 6.47; Q5-Q1 4.14; monotonicity Spearman 1.00.
- B: Q1 2.35, Q2 3.28, Q3 3.38, Q4 5.03, Q5 6.53; Q5-Q1 4.18; monotonicity Spearman 1.00.
- C: Q1 2.39, Q2 3.31, Q3 3.40, Q4 5.06, Q5 6.35; Q5-Q1 3.96; monotonicity Spearman 1.00.

## Annual / fold IC
- See `annual_ic.csv` and `fold_ic.csv`.
- Fold IC (corrected B, frozen outer-fold boundaries): fold 1 n=434 mean 0.0418 t=0.95; fold 2 n=435 0.1076 t=2.72; fold 3 n=434 0.1284 t=6.11; fold 4 n=435 0.1125 t=3.33; fold 5 n=435 0.0938 t=4.66. (Development-data diagnostics.)

## Missing forward outcomes / limitations
- Missing forward outcomes excluded (not imputed): A 8,674/263,868 (3.29%), B 8,771/264,988 (3.31%), C 8,936/264,988 (3.37%). Missingness can include horizon truncation / missing bars / suspension / delisting; delisting bias cannot be fully ruled out.
- Corrected sample is PIT at signal time and does not condition on future execution feasibility; it still requires realized forward return availability.

## Independent verification
- `results/alpha_research_v3_6/run_phase_a_signal.py` produced `independent_ic_verification.csv`.
- 100 deterministic sampled dates (seed 20261217), corrected config B: all matches across manual Spearman, independent rank-correlation implementation, and pandas Spearman; max abs diff = 0.0.

## Frozen predictive gate (Phase A only)
Corrected PIT (B): mean IC 0.09153 (>0), HAC t 3.8796 (>2), block-bootstrap 95% lower bound 0.04936 (>0). **PASS (predictive gate only; not an economic/tradability decision).**