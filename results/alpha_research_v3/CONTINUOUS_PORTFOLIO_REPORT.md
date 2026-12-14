# CONTINUOUS_PORTFOLIO_REPORT

**Question.** Can a capital-constrained, lower-turnover implementation of the slow-trend signal produce robust net alpha?
**Data.** Development panel 2018-2026 (252 rebalances/yr convention). **Scripts:** `portfolio_v3.py`, `run_portfolio_v3.py`.
**Artefacts:** `equity_curves/*.csv`, `trade_logs/*.csv`, `results/position_history_*.csv`, `results/continuous_portfolio_summary.csv`.

---

## Design

- Signal at completed candle t; all orders at t+1 open; next-open gaps > +7.5% or non-positive prices are not bought.
- Holdings persist across rebalances. Exits require the Donchian rank to fall below the exit rank for a buffer of sessions, subject to minimum hold.
- Costs are one-way on actual executed turnover using the V1 cost model; no hypothetical round trip is charged on untouched holdings.
- Daily mark-to-market, so drawdown is a daily figure, not a cohort-end figure.
- CGT uses annual realised-loss set-off, not a winner-only haircut.

## Frozen candidate comparison

| strategy | ann % | Sharpe | maxDD % | excess bps | excess t | alpha bps | alpha t | turnover x/y | cost drag %/y | after-tax total % |
|---|---|---|---|---|---|---|---|---|---|---|
| BASE_FIXED60_N10 | 26.57 | 1.12 | -39.50 | -0.01 | -0.34 | -0.04 | -1.41 | 0.00 | 0.00 | - |
| BASE_FIXED60_N20 | 24.58 | 1.09 | -48.39 | -0.02 | -0.76 | -0.06 | -2.32 | 0.00 | 0.00 | - |
| CONT_W20_X40_WEEKLY | 24.16 | 1.12 | -52.92 | -0.02 | -0.62 | -0.15 | -5.52 | 16.08 | 4.74 | 402.42 |
| CONT_W10_X40_MONTHLY | 16.85 | 1.15 | -24.58 | -0.05 | -1.39 | -0.13 | -5.62 | 9.15 | 2.70 | 222.63 |
| CONT_W20_X60_BIWEEKLY_VOL | 16.29 | 0.80 | -47.99 | -0.04 | -1.32 | -0.09 | -2.63 | 9.49 | 2.79 | 198.12 |
| CONT_W30_X60_MONTHLY | 20.47 | 1.15 | -31.05 | -0.03 | -1.07 | -0.09 | -3.53 | 9.16 | 2.70 | 308.73 |

Benchmark is the gross ADV-weighted eligible universe over the same dates; alpha is the intercept of daily net returns regressed on EW market, ADVW market, size, low-volatility, momentum, Donchian and liquidity factor spreads (HAC lag 5). Factor alpha and benchmark excess are different claims and both are reported.

## Capital and capacity

The backtester transitions to cash between rebalances, so average exposure and turnover explain most of the difference between gross and net performance. The after-tax column shows the effect of realistic annual loss set-off.

## Honest reading

A strategy with positive benchmark excess but negative factor alpha is repackaged factor exposure. A strategy with positive factor alpha and high turnover may still have negative break-even capacity. Both tests must pass before a candidate is frozen for paper trading.
