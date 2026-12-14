# FINAL_ALPHA_REPORT_V3

## Headline verdict

**No deployable net alpha was demonstrated.** The slow-trend effect is a real cross-sectional regularity in the development sample, but after honest costs, daily marking, factor controls, turnover analysis and nested diagnostics it does not clear the evidential bar for capital deployment. The correct next step is the frozen, paper-only protocol, not live trading.

All 2015–2026 data is development data. The nested walk-forward is a stability diagnostic, not a fresh holdout.

---

## 1. What the V2 audit actually changed

| item | value |
|---|---|
| Published OOS t | 0.598 |
| Floor-corrected cohort excess | -67.8 bps |
| Floor-corrected t | -0.328 |
| Daily MTM maxDD, OOS book | -44.8% |
| Full-OOS-window CAGR | 27.5% |
| Reported cost drag | double-counted (one-way legs x round-trip cost) |

The point estimate is positive in the raw V2 table but fragile; none of the HAC variants reach conventional significance. See `V2_AUDIT.md`.

## 2. Is the signal Donchian-specific?

| feature | mean IC | HAC t | BH q |
|---|---|---|---|
| donch_pos_126 | 0.0713 | 3.23 | 0.0026 |
| donch_pos_189 | 0.0798 | 3.42 | 0.0019 |
| donch_pos_252 | 0.0920 | 3.90 | 0.0015 |
| dist_hi_252 | 0.1086 | 3.55 | 0.0019 |
| dist_lo_252 | 0.0246 | 1.37 | 0.2466 |
| trend_r2_252 | 0.0378 | 2.07 | 0.0642 |

The 252-day Donchian and distance-from-high are significant, but so are low volatility and residual momentum. They are correlated expressions of a slow trend/quality complex, not independent discoveries. Factor-adjusted intercept maximum is 2.28 t (`FACTOR_DECOMPOSITION.md`), so raw excess cannot be labelled alpha without the regression check.

## 3. Continuous portfolios and turnover

ADV-weighted eligible-universe benchmark over the identical dates: **710.9% total / 27.2% annualised**, with a **-49.4% daily drawdown**. A strategy that merely holds the universe should look like this; anything below it is negative alpha in the strict sense.

| strategy | ann % | Sharpe | maxDD % | excess bps | alpha t | turnover x/y | cost drag %/y |
|---|---|---|---|---|---|---|---|
| BASE_FIXED60_N10 | 26.6 | 1.12 | -39.5 | -0.0 | -1.41 | 0.00 | 0.00 |
| BASE_FIXED60_N20 | 24.6 | 1.09 | -48.4 | -0.0 | -2.32 | 0.00 | 0.00 |
| CONT_W20_X40_WEEKLY | 24.2 | 1.12 | -52.9 | -0.0 | -5.52 | 16.08 | 4.74 |
| CONT_W10_X40_MONTHLY | 16.9 | 1.15 | -24.6 | -0.0 | -5.62 | 9.15 | 2.70 |
| CONT_W20_X60_BIWEEKLY_VOL | 16.3 | 0.80 | -48.0 | -0.0 | -2.63 | 9.49 | 2.79 |
| CONT_W30_X60_MONTHLY | 20.5 | 1.15 | -31.0 | -0.0 | -3.53 | 9.16 | 2.70 |

**Every frozen candidate has zero or negative benchmark excess**, and every continuous candidate has a negative factor alpha (t between -5.62 and -2.63). The least-negative continuous factor alpha is **CONT_W20_X60_BIWEEKLY_VOL**, which is why it is the paper candidate. Turnover optimisation tests every cell in `results/turnover_optimization.csv`; lower turnover reduces cost drag but does not turn underperformance into outperformance. This is the central finding of the whole programme.

## 4. Robustness and survivorship

- Parameter surface: 27 cells, 0 with positive benchmark excess. Median excess -0.0 bps.
- Survivorship: 3 universe definitions tested; see `SURVIVORSHIP_ANALYSIS.md`. The store contains current symbols only, so absolute returns are upward biased and excess is only partially protected.

## 5. Walk-forward diagnostic

| fold | selected | excess bps | excess t | alpha t |
|---|---|---|---|---|
| 2 | CONT_W20_X40_WEEKLY | -0.2 | -3.45 | -0.96 |
| 3 | CONT_W20_X60_BIWEEKLY_VOL | 0.1 | 1.39 | -1.16 |
| 4 | CONT_W20_X60_BIWEEKLY_VOL | -0.1 | -1.31 | -1.26 |
| 5 | CONT_W20_X60_BIWEEKLY_VOL | -0.1 | -1.06 | -0.83 |

| metric | value |
|---|---|
| pooled days | 2684 |
| pooled excess bps/day | -0.06 |
| pooled excess t | -1.88 |
| pooled factor alpha t | -2.96 |
| pooled daily maxDD % | -41.79 |

## 6. Decision

**Freeze one candidate for prospective paper trading only:** `CONT_W30_X60_MONTHLY`, under `PAPER_TRADING_PROTOCOL.md`, for 126 sessions. No live orders are authorised. The go-live gate requires prospective net excess t > 2, prospective factor-alpha t > 2, daily maxDD < 20%, realised costs within 20% of the V1 model, and written approval. If the effect disappears, report that honestly and retire the strategy.

---

## Reproducibility

Run order: `audit_v2.py` → `build_v3_dataset.py` → `run_signal_research.py` → `run_portfolio_v3.py` → `run_walkforward_v3.py` → `write_final_report.py` → `python -X utf8 tests/test_v3_research.py`.
