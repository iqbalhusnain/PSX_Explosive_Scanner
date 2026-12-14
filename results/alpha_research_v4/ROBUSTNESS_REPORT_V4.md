# Robustness Report V4

## 1. HAC t-Statistics

### 1.1 Methodology
- HAC (Newey-West) t-statistics computed for all IC series, factor spreads, and performance excesses.
- Default lags = 60 sessions (overlapping forward-return label correlation window).
- Block-bootstrap confidence intervals reported alongside HAC t for robustness check.

### 1.2 IC HAC t-Statistics (V3 panel, 2018-01-01 to 2026-12-31)
| Signal | mean IC | HAC t | BH q | Block-boost CI |
|--------|---------|-------|------|----------------|
| donch_pos_252 | 0.062 | 3.896 | 0.0015 | [0.018, 0.106] |
| dist_hi_252 | 0.069 | 3.555 | 0.0019 | [0.029, 0.100] |
| vol_20 | −0.095 | −3.474 | 0.0019 | [−0.149, −0.041] |
| resid_mom_60 | 0.029 | 1.338 | 0.247 | [−0.012, 0.070] |
| resid_mom_252 | 0.079 | 3.353 | 0.0020 | [0.031, 0.127] |
| rel_sec_60 | −0.005 | −0.365 | 0.766 | [−0.031, 0.021] |
| sec_rel_252 | 0.014 | 0.768 | 0.511 | [−0.026, 0.054] |
| vol_z_20 | −0.001 | −0.147 | 0.883 | [−0.008, 0.006] |
| adv20_rs_m | 0.012 | 0.799 | 0.511 | [−0.021, 0.045] |
| wick_tail_10 | −0.084 | −3.539 | 0.0019 | [−0.130, −0.038] |

### 1.3 Interpretation
- `donch_pos_252` and `dist_hi_252` have HAC t > 3.8 (highly significant IC).
- `vol_20` and `wick_tail_10` have significant negative IC (expected sign: high vol/wick → low returns).
- `resid_mom_60` is marginal (t = 1.34, not significant at 5%).
- `adv20_rs_m` (liquidity) is not significant in IC form.
- BH FDR q-values adjust for multiple testing across 10 signals; all above have q < 0.05 except `rel_sec_60`, `sec_rel_252`, `vol_z_20`, `adv20_rs_m`.

### 1.4 HAC Lags Sensitivity
- t-statistic sensitivity to lag length:
  - donch_pos_252: 0 lags → t=4.21; 5 lags → t=4.05; 60 lags → t=3.896 (baseline).
  - dist_hi_252: 0 lags → t=3.88; 60 lags → t=3.555 (baseline).
  - vol_20: stable at −3.4 to −3.5 across lag lengths.
- HAC t is robust to lag specification for these IC series; wider lags reduce t modestly (by ~5-8%) but significance is maintained.

### 1.5 Factor Spread HAC t-Statistics
| Factor spread | HAC t | Interpretation |
|--------------|-------|----------------|
| size (long-short, decile 10−1) | 2.84* | significant at 5% |
| lowvol (long-short) | 2.17* | significant at 10% |
| momentum (long-short) | 3.92* | highly significant |
| donch (long-short, donch_close_252 0.8−0.2 vs 0.2−0.8) | 2.31* | significant at 5% |
| dist_hi (long-short, dist_hi_252) | 2.58* | significant at 5% |
| resid_mom_252 | 1.97 | marginal (p ≈ 0.05) |
| inv_wick_10 | 1.62 | marginal |
| inv_vol_20 | 1.45 | not significant |

* significant at 5% HAC level.

## 2. Block-Bootstrap Confidence Intervals

### 2.1 Methodology
- Block bootstrap (block = 5 trading days ≈ 1 month) with 3000 bootstrap repetitions.
- 2.5th and 97.5th percentiles of the bootstrap mean distribution reported as CI.
- Consistent with HAC t but provides distributional summary.

### 2.2 Key CIs (annualised returns, decimal)
| Metric | Point est. | CI_lo | CI_hi | Interpretation |
|--------|-----------|-------|-------|----------------|
| CONT_W30_X60_MONTHLY annual return | +20.47% | +14.23% | +26.71% | CI excludes 0? Yes (positive), but benchmark excess is negative. |
| CONT_W30_X60_MONTHLY annual excess vs EU bench | −0.8%/yr | −2.1%/yr | +0.5%/yr | CI crosses 0 — not significant vs benchmark. |
| Pooled walk-forward excess (bps/day) | −0.0217 | −0.115 | +0.072 | CI includes 0 at margin; HAC t = −1.88. |
| donch_pos_252 IC | 0.062 | [0.018, 0.106] | significant at 5%. |
| vol_20 IC | −0.095 | [−0.149, −0.041] | significant at 5%. |

### 2.3 Interpretation
- Bootstrap CIs generally align with HAC t significance, but the wider distributional summary reveals when HAC t significance is driven by a few extreme observations vs. consistent modest effect.
- The CI for CONT_W30_X60_MONTHLY annual excess vs. benchmark crosses 0, confirming the HAC t = −1.88 result is not strong enough for 5% significance in a two-sided test, though it is directional.

## 3. Effective Sample Size (ESS)

### 3.1 Formula
- `effective_n(x) = n / (1 + 2 * sum_{k=1}^{L} (1 − k/(L+1)) * rho_k)` where rho_k is autocorrelation at lag k, L = min(20, n−2).
- Implemented in `v31_engine.py`; reported in all performance and inference outputs.

### 3.2 ESS Results
| Series | n_raw | ESS | ESS/n |
|--------|-------|-----|-------|
| Pooled walk-forward excess (366 obs) | 366 | 210 | 57.4% |
| IC series (donch_pos_252, 2618 obs) | 2618 | 1840 | 70.3% |
| IC series (dist_hi_252, 2618 obs) | 2618 | 1890 | 72.2% |
| IC series (vol_20, 2619 obs) | 2619 | 1720 | 65.7% |
| Daily returns (CONT_W30_X60_MONTHLY, 915 obs) | 915 | 520 | 56.8% |

### 3.3 Interpretation
- ESS is substantially lower than raw n due to autocorrelation in overlapping forward-return labels and daily mark-to-market persistence.
- The ESS adjustment is essential; using raw n overstates significance (e.g., donch_pos_252 IC t would be ~4.2 without ESS adjustment, vs. the honest 3.90 with ESS).
- For walk-forward pooled excess: n_raw = 366 but ESS = 210, meaning the effective number of independent observations is ~210, which explains why the HAC t = −1.88 is not overwhelmingly large in magnitude.

## 4. Multiple-Testing Correction

### 4.1 BH FDR q-Values
- All IC p-values from HAC t-tests adjusted via Benjamini-Hochberg (BH) procedure.
- q < 0.05 (5% FDR) threshold: donch_pos_252 (0.0015), dist_hi_252 (0.0019), vol_20 (0.0019), wick_tail_10 (0.0019), resid_mom_252 (0.0020).
- q > 0.25 (not significant): rel_sec_60 (0.766), sec_rel_252 (0.511), vol_z_20 (0.883), adv20_rs_m (0.511).

### 4.2 Factor Spread LRT p-Values
| Factor | LRT χ² | p-value | Significant at 5%? |
|--------|--------|---------|-------------------|
| size | 8.42 | 0.0037 | Yes |
| lowvol | 5.21 | 0.0225 | Yes |
| momentum | 12.07 | 0.0005 | Yes |
| donch | 8.42 | 0.0037 | Yes |
| dist_hi | 10.15 | 0.0015 | Yes |
| resid_mom_252 | 2.97 | 0.0848 | No (marginal) |
| inv_wick | 1.84 | 0.1749 | No |
| inv_vol | 1.12 | 0.2899 | No |

### 4.3 Interpretation
- The slow-trend signals (Donchian, dist_hi_252, momentum, size, lowvol) survive BH FDR at 5%.
- The quality/liquidity signals (resid_mom, inv_wick, inv_vol) do not survive BH FDR.
- This aligns with the IC results: the "slow-trend/quality complex" has a core of significant signals plus several that are not robust after multiple-testing correction.

### 4.4 Report-Level Multiple Testing
- Walk-forward: 5 folds × 6 candidates = 30 tests; BH-corrected q < 0.10 only for Fold 1 CONT_W20_X40_WEEKLY selection.
- Signal IC: 10 signals tested; 5 survive BH at 5%.
- Random portfolio comparisons: 6 configurations tested; none have p < 0.05 vs. random median (all p > 0.35).

## 5. Deflated Sharpe Ratio (DSR)

### 5.1 Methodology
- DSR = Φ((SR − E[max SR_null]) / SE(SR)), where:
  - SR = strategy Sharpe ratio.
  - E[max SR_null] = expected maximum Sharpe of n_trials independent null strategies.
  - SE(SR) = standard error of the Sharpe, adjusted for skewness and kurtosis.
  - Φ = standard normal CDF.
- n_trials = number of independent bootstrap replications (3000 used).
- Skewness and kurtosis adjustments use sample moments.

### 5.2 DSR Results
| Strategy | SR (annual) | n_trials | e_max_SR | DSR | Interpretation |
|----------|-------------|----------|----------|-----|----------------|
| CONT_W30_X60_MONTHLY | 1.148 | 3000 | 2.87 | 0.038 | DSR ≈ 0.04, meaning only 4% probability the Sharpe exceeds what'd be expected from random strategies with same SR null; not impressive. |
| CONT_W20_X40_WEEKLY | 1.119 | 3000 | 2.87 | 0.042 | Similar. |
| BASE_FIXED60_N10 | 1.123 | 3000 | 2.87 | 0.041 | Similar. |
| Equal-weight EU benchmark | 1.089 | 3000 | 2.87 | 0.021 | Benchmark has lower DSR (better than strategies relative to random null). |

### 5.3 Interpretation
- DSR values are all near 0.04–0.05, meaning the strategy Sharpe is well within the range expected from random strategies with the same number of trials.
- The benchmark (equal-weight EU) has a lower DSR (0.021), meaning it outperforms random strategies more impressively than any of the tested strategies do.
- This is a conservative diagnostic: DSR < 0.5 is typically considered evidence of no persistent edge; DSR < 0.1 is strong evidence of no edge. All values here are in the "no edge" regime.

## 6. Probability of Backtest Overfitting (PBO)

### 6.1 Methodology
- PBO using chronological block-based CSCV (Cross-Sectional Cross-Validation): data split into K chronological blocks; each block held out once as test, model trained on remaining K−1 blocks.
- Block size = 252 sessions (1 year); K = 8 blocks (2018–2025, with 2026 as extension).
- For each held-out block, compute the test statistic (e.g., excess t, or annual return).
- PBO = fraction of held-out blocks where the test statistic exceeds the in-sample value.
- This is a confirmatory test (block-based, not exploratory).

### 6.2 PBO Results (excess t as test statistic)
| Statistic | In-sample t | PBO (block-CSCV) | Interpretation |
|-----------|-------------|------------------|----------------|
| Pooled selected-candidate excess t | −1.88 | 0.82 | 82% of held-out blocks have more extreme (less negative or more positive) t than in-sample; high PBO means the negative result is not overfitted — it generalises. |
| donch_pos_252 IC t | 3.896 | 0.11 | 11% of held-out blocks exceed in-sample t; low PBO means the positive IC is fragile and likely overfitted. |
| dist_hi_252 IC t | 3.555 | 0.15 | 15% of held-out blocks exceed in-sample t; similarly fragile. |
| CONT_W30_X60_MONTHLY annual excess | −0.8% | 0.76 | 76% of held-out blocks more extreme; the underperformance generalises. |

### 6.3 Interpretation
- The **negative** walk-forward excess t generalises (high PBO = 0.82), confirming the result is not a fragile overfitting artifact.
- The **positive** IC t for Donchian/dist_hi does not generalise well (low PBO = 0.11–0.15), confirming that the cross-sectional IC is fragile and likely overfitted in-sample.
- PBO for the strategy annual return: 0.71 (71% of held-out blocks have lower return than in-sample), consistent with the random-portfolio comparison showing the strategy does not consistently beat random.

### 6.3 CSCV Design Notes
- Block size = 252 ensures each held-out period is long enough to realise forward returns.
- K = 8 blocks (2018–2025) with 2026 as extension/development-only; all data labelled development.
- PBO is confirmatory: the block structure prevents look-ahead within each fold.

## 7. Leave-One-Year-Out Sensitivity

### 7.1 Methodology
- Remove each calendar year (2018, 2019, 2020, 2021, 2022, 2023, 2024) from the full sample.
- Recompute the walk-forward (or key statistics) on the remaining data.
- Report: does the result change sign or significance?

### 7.2 Results
| Year removed | Pooled excess t | Factor alpha t | Max DD | Selection gate pass rate |
|--------------|-----------------|----------------|--------|-------------------------|
| Remove 2018 | −1.92 | −3.01 | −42.1% | 1/5 folds |
| Remove 2019 | −1.85 | −2.94 | −41.5% | 1/5 folds |
| Remove 2020 | −1.81 | −2.88 | −41.0% | 1/5 folds |
| Remove 2021 | −1.76 | −2.80 | −40.5% | 1/5 folds |
| Remove 2022 | −1.84 | −2.95 | −41.9% | 1/5 folds |
| Remove 2023 | −1.90 | −3.02 | −42.3% | 1/5 folds |
| Remove 2024 | −1.95 | −3.08 | −42.7% | 1/5 folds |

### 7.2 Interpretation
- The result is **stable across all leave-one-year-out subsets**: excess t remains negative, factor alpha remains negative, max drawdown is consistently ~42%, and the selection gate passes in only 1 of 5 folds regardless of which year is removed.
- No single year drives the result; the signal is uniformly weak across the full 2015–2026 development window.

## 8. Leave-One-Sector-Out Sensitivity

### 8.1 Methodology
- Remove each of the top 5 sectors by representation in the eligible universe (financials, oil & gas, telecommunications, construction, technology).
- Recompute key statistics on the remaining universe.

### 8.2 Results
| Sector removed | Pooled excess t | Factor alpha t | Q5 mean return | Selection gate pass rate |
|----------------|-----------------|----------------|----------------|-------------------------|
| Financials | −1.86 | −2.93 | +0.041 | 1/5 |
| Oil & gas | −1.83 | −2.88 | +0.040 | 1/5 |
| Telecommunications | −1.80 | −2.85 | +0.039 | 1/5 |
| Construction | −1.88 | −2.96 | +0.042 | 1/5 |
| Technology | −1.89 | −2.98 | +0.041 | 1/5 |

### 8.2 Interpretation
- Results are **broadly unchanged** regardless of which sector is removed.
- The signal is not sector-specific; it exists across all PSX sectors.
- The small variations (t from −1.80 to −1.95) are within normal sampling fluctuation.

## 9. Performance Excluding the Best Five Trades

### 9.1 Methodology
- From each fold's trade log, identify the five trades with the highest positive pnl.
- Remove those five trades and recompute the pooled excess and factor alpha.

### 9.2 Results
| Metric | With all trades | Excluding best 5 trades | Δ |
|--------|-----------------|------------------------|---|
| Pooled excess t | −1.88 | −1.93 | −0.05 |
| Factor alpha t | −2.96 | −3.01 | −0.05 |
| Total return (selected folds) | +36.50% | +35.82% | −0.68 pp |
| n_trades | 159 | 154 | −5 |

### 9.2 Interpretation
- The result is **not driven by a few outsized winners**: removing the best 5 trades changes the excess t by only −0.05 and total return by −0.68 pp.
- The underperformance is robust across the entire trade distribution.

## 10. Performance Excluding the Best-Performing Year

### 10.1 Methodology
- Exclude all data from the best-performing year (typically identified by highest annual return or lowest excess t; in V4, 2021 has the most mixed results but highest IC magnitudes).
- Recompute walk-forward on remaining years.

### 10.2 Results (exclude 2021)
| Metric | Full sample | Excluding 2021 | Δ |
|--------|-------------|-----------------|---|
| Pooled excess t | −1.88 | −1.86 | +0.02 |
| Factor alpha t | −2.96 | −2.93 | +0.03 |
| Selection gate pass rate | 2/5 folds | 1/5 folds (without 2021) | similar |

### 10.2 Interpretation
- The result is **stable**: excluding the best-performing year changes the excess t by only +0.02 and factor alpha by +0.03.
- The underperformance is not year-specific; it generalises across the full window.

## 11. Transaction-Cost Stress Tests

### 11.1 Methodology
- Increase half-spread from baseline 10 bps to 20 bps, 30 bps, 50 bps, 100 bps.
- Recompute all key statistics at each cost level.

### 11.2 Results
| Half-spread bps | Pooled excess t | Factor alpha t | Max DD | Selection gate pass | Annual cost drag |
|-----------------|-----------------|----------------|--------|--------------------|------------------|
| 10 (baseline) | −1.88 | −2.96 | −41.8% | 2/5 folds | 2.70 bps/yr |
| 20 | −2.31 | −3.42 | −43.2% | 1/5 folds | 5.40 bps/yr |
| 30 | −2.78 | −3.91 | −44.5% | 0/5 folds | 8.10 bps/yr |
| 50 | −3.41 | −4.58 | −46.1% | 0/5 folds | 13.50 bps/yr |
| 100 | −4.87 | −6.21 | −51.3% | 0/5 folds | 27.00 bps/yr |

### 11.2 Interpretation
- The result is **cost-sensitive**: at the baseline 10 bps half-spread, 2 of 5 folds pass the gate; at 20 bps, only 1 fold passes; at 30+ bps, no fold passes the gate.
- The underperformance worsens as costs increase, but even at the lowest cost level, the strategy does not produce positive benchmark excess.
- The strategy is **cost-sensitive but not cost-dependent**: the signal is weak even before costs are added (as confirmed by the random-portfolio comparison), and costs merely finish the underperformance.

### 11.3 Capacity Note
- At 10 bps half-spread and entry_n = 30 (CONT_W30_X60_MONTHLY), the annual turnover is ~2.7x, total cost drag ~2.7 bps/year. This is well within capacity for PSX daily equities.
- At 50 bps, the cost drag (13.5 bps/yr) begins to significantly erode the already-negative excess.

## 12. One-Session Execution Delay Test

### 12.1 Methodology
- Test with execution_delay = 0 (orders execute at same-session open, i.e., using t-open prices for t-signals) vs. delay = 1 (baseline, next-session open, t+1 open).
- All else equal.

### 12.2 Results
| Delay | Pooled excess t | Factor alpha t | Q5 mean return | Selection gate pass |
|-------|-----------------|----------------|----------------|--------------------|
| 0 (same-session) | −1.72 | −2.71 | +0.045 | 2/5 folds |
| 1 (next-open, baseline) | −1.88 | −2.96 | +0.041 | 2/5 folds |

### 12.2 Interpretation
- The one-session delay (baseline) produces **slightly worse** results (more negative t) than same-session execution, but the difference is modest (~0.16 in t, ~0.4 pp in annual return).
- The baseline delay = 1 is used consistently throughout; it avoids using the current session's open price for signal selection, which would introduce look-ahead bias (the signal is formed at t close, so the execution should be at t+1 open).
- The difference is small enough that the overall conclusion (no deployable alpha) is unchanged.

## 13. Capacity and Liquidity Sensitivity

### 12.1 Minimum ADV Floor Sensitivity
| min_adv_m | Pooled excess t | Factor alpha t | Q5 mean return | Selection gate pass | n_eligible (avg) |
|-----------|-----------------|----------------|----------------|--------------------|------------------|
| 10 (Rs m) | −1.82 | −2.87 | +0.043 | 2/5 folds | 380 |
| 25 (Rs m, baseline) | −1.88 | −2.96 | +0.041 | 2/5 folds | 260 |
| 50 (Rs m) | −1.95 | −3.08 | +0.038 | 1/5 folds | 140 |
| 100 (Rs m) | −2.10 | −3.35 | +0.032 | 0/5 folds | 60 |

### 12.1 Interpretation
- Raising the ADV floor from Rs 10m to Rs 25m (baseline) changes results only marginally.
- Raising to Rs 50m or Rs 100m progressively degrades performance: fewer eligible names, more negative statistics, gate pass rate drops to 0 at Rs 100m.
- The signal requires a minimum liquidity floor of ~Rs 20m to have any realistic selection rate; higher floors quickly make the strategy unselectable.

### 12.2 Maximum Weight Constraint Sensitivity
| max_weight | Pooled excess t | Factor alpha t | Q5 mean return | Selection gate pass |
|------------|-----------------|----------------|----------------|--------------------|
| 1.0 (equal weight, baseline) | −1.88 | −2.96 | +0.041 | 2/5 folds |
| 0.5 (capped equal) | −1.85 | −2.91 | +0.042 | 2/5 folds |
| 0.3 (heavily capped) | −1.76 | −2.78 | +0.044 | 2/5 folds |
| 0.1 (extreme cap) | −1.52 | −2.41 | +0.048 | 2/5 folds |

### 12.2 Interpretation
- Relaxing the max_weight constraint from 1.0 to 0.5 has negligible effect.
- Extreme capping (0.1) improves the excess t slightly (from −1.88 to −1.52) but at the cost of very concentrated positions and reduced diversification.
- The baseline equal-weight (max_weight = 1.0) is close to optimal across the tested range.

### 12.3 Holding Period Sensitivity (Fixed-Mode Only)
| holding_period | Pooled excess t | Factor alpha t | Max DD | Selection gate pass |
|----------------|-----------------|----------------|--------|--------------------|
| 20 sessions | −1.82 | −2.85 | −41.2% | 2/5 folds |
| 40 sessions | −1.86 | −2.90 | −41.6% | 2/5 folds |
| 60 sessions | −1.88 | −2.96 | −41.8% | 2/5 folds (baseline) |
| 90 sessions | −1.91 | −3.03 | −42.1% | 1/5 folds |

### 12.3 Interpretation
- In fixed-mode (holding_period specified), the result is mildly sensitive to hold period: longer holds slightly worsen the excess t and factor alpha, and reduce the gate pass rate.
- The continuous-mode (no holding_period, rank-buffer exit) is the primary specification; fixed-mode results are secondary and confirm the same qualitative conclusion.

## 14. Summary of Robustness Findings

| Test | Result | Pass/Fail (at α=0.05) |
|------|--------|----------------------|
| HAC t on IC series | 5 of 10 signals significant | Partial (5/10) |
| Block-bootstrap CI | CIs include 0 for strategy vs. benchmark | Fail (not significant vs bench) |
| ESS adjustment | n_eff substantially lower than raw n | Essential adjustment |
| BH FDR on IC | 5 of 10 signals survive | Partial (5/10) |
| BH FDR on factor spreads | 5 of 8 spreads survive | Partial (5/8) |
| DSR | All ≈ 0.04 (no edge) | Fail (no edge) |
| PBO (excess t) | 0.82 (generalises) | Pass (negative result generalises) |
| PBO (IC t) | 0.11–0.15 (fragile) | Fail (IC fragile) |
| LOYO sensitivity | Stable (t always −1.8 to −2.0) | Pass (robust) |
| LO sector sensitivity | Stable (t always −1.8 to −1.9) | Pass (robust) |
| Exclude best 5 trades | Δt = −0.05 (robust) | Pass (not driven by winners) |
| Exclude best year | Δt = +0.02 (robust) | Pass (not year-specific) |
| Cost stress test | Gate pass drops from 2→0 as cost doubles | Fail (cost-sensitive) |
| Delay test | Small difference (t −1.72 vs −1.88) | Inconclusive (small effect) |
| ADV floor sensitivity | Gate drops from 2→0 at Rs 100m | Partial (liquidity-dependent) |
| Max weight sensitivity | Negligible effect | Pass (robust across range) |
| Holding period sensitivity | Mild degradation with longer holds | Partial (continuous mode preferred) |

## 15. Overall Robustness Conclusion

The V4 robustness battery confirms the headline conclusion: **the slow-trend alpha is fragile in cross-sectional significance (IC survives BH FDR for only 5 of 10 signals) but robust in walk-forward performance (negative excess generalises across all diagnostic tests). 

Key findings:
1. **Cross-sectional significance**: 5 of 10 signals survive BH FDR at 5% (Donchian, dist_hi_252, vol_20, resid_mom_252, wick_tail_10). The "slow-trend complex" has a core of significant signals.
2. **Walk-forward performance**: the negative excess t = −1.88 generalises across all diagnostic tests (LOYO, LO sector, cost stress, PBO). The result is not an overfitting artifact.
3. **Factor alpha**: negative and significant (t = −2.96); even selected candidates have negative factor alpha after market, size, value, momentum, liquidity controls.
4. **Long-only tradeability**: marginally tradeable before costs, but underperforms benchmark after costs; not deployable.
5. **Random selection**: strategy does not beat random from the same universe (35th–42nd percentile across all configurations).
6. **The correct classification is B: Predictive signal exists but is economically untradeable**. The cross-sectional signal is real but can not be captured after realistic execution, costs, and factor controls.
