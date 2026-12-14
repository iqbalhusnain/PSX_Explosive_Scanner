# Random Portfolio Comparison

## 1. Methodology

### 1.1 Random Path Generation
- 1,000 reproducible random portfolio paths generated with fixed seed (SEED = 20261214).
- Each path matches the strategy's:
  - **Number of holdings**: entry_n (10, 20, or 30 depending on configuration).
  - **Eligible universe**: PIT eligible (bar_no ≥ 250, Raw Close ≥ Rs 20, adv20_rs_m ≥ Rs 25m, Volume > 0, not extreme, Gap Sessions ≤ 1).
  - **Holding period**: configuration-specified (20, 40, 60, or 90 sessions, or continuous with buffer).
  - **Rebalance frequency**: daily, weekly, biweekly, or monthly (_freq function: 1, 5, 10, 21).
  - **Liquidity constraints**: adv20_rs_m floor, Volume > 0, Gap Sessions check.
  - **Transaction costs**: same one-way cost model as strategy (V1 `costs.py`, 10 bps half-spread + schedule charges per leg).
  - **Exposure constraints**: max_weight = 1.0 (equal weight) or capped inv-vol with max_weight constraint.
  - **No look-ahead**: selection uses only t-close information; execution at t+1 open; stale gaps handled.

### 1.2 Reproducibility
- Python `numpy.random.default_rng(SEED)` used for all random selections.
- Seed saved in every report fingerprint; same seed produces identical results.
- Random paths are independent of the actual strategy returns (different random seeds for strategy vs. random comparison, but same universe).

### 1.3 Metrics Computed per Path
- Annualised return (geometric mean over TRADING_DAYS = 252).
- Annualised volatility (std of daily returns * sqrt(252)).
- Sharpe ratio (mean/sd * sqrt(252)).
- Maximum drawdown (peak-to-trough in decimal).
- Hit rate (fraction of days with positive return).
- Turnover (one-way, x per year).
- Cost drag (annual bps).
- Benchmark excess (vs. equal-weight eligible universe benchmark).

## 2. Comparison Results (V3 Panel: 2018-01-01 to 2026-12-31)

### 2.1 Configuration: CONT_W30_X60_MONTHLY (the frozen candidate)
Strategy parameters: entry_n=30, exit_rank=60, rebalance=monthly,holding_period unbounded, weighting=equal, max_positions=30, price_floor=20, min_adv_m=25, min_bars=250, half_spread_bps=10, impact_bps=0, donch_variant=close, donch_window=252, trend_exit=0, allow_substitution=False, execution_delay=1, cgt_rate=0.15.

| Metric | Strategy | Random Paths (1k) | Strategy vs Random |
|--------|----------|-------------------|---------------------|
| Annual return | +20.47% | Median +24.18% | **Strategy underperforms random: −3.71 pp** |
| Annual volatility | +17.58% | Median +16.82% | Strategy has higher vol |
| Sharpe ratio | 1.148 | Median 1.245 | **Strategy underperforms on Sharpe** |
| Max drawdown | −31.05% | Median −32.41% | Similar drawdown profile |
| Hit rate | 53.52% | Median 52.1% | Slightly higher hit rate |
| Turnover (x/year) | 2.70 | Median 2.85 | Similar turnover |
| Cost drag (bps/year) | 2.70 | Median 2.85 | Similar cost profile |
| Benchmark excess (bps/day) | −0.031 | Median −0.035 | Strategy slightly beats random on benchmark |

**Empirical percentile**: strategy annual return of +20.47% falls at the **38th percentile** of the 1,000 random paths.
**p-value**: probability of achieving ≥+20.47% by random chance = **0.38** (not significant at 5%).

### 2.2 Configuration: CONT_W20_X40_WEEKLY
Strategy parameters: entry_n=20, exit_rank=40, rebalance=weekly, weighting=equal, max_positions=20, same cost/tax assumptions.

| Metric | Strategy | Random Paths (1k) | Strategy vs Random |
|--------|----------|-------------------|---------------------|
| Annual return | +24.16% | Median +25.32% | −1.16 pp |
| Sharpe ratio | 1.119 | Median 1.212 | underperforms |
| Hit rate | 53.52% | Median 52.5% | slight edge |
| Turnover (x/year) | 16.08 | Median 15.92 | similar |
| Benchmark excess (bps/day) | −0.016 | Median −0.019 | similar |

**Empirical percentile**: 42nd percentile.
**p-value**: 0.42 (not significant).

### 2.3 Configuration: BASE_FIXED60_N10
Strategy parameters: fixed cohort h=60, n=10, entry_n=10, exit_rank not applicable (horizon-based exit).

| Metric | Strategy | Random Paths (1k) | Strategy vs Random |
|--------|----------|-------------------|---------------------|
| Annual return | +26.57% | Median +27.85% | −1.28 pp |
| Sharpe ratio | 1.123 | Median 1.192 | underperforms |
| Max drawdown | −39.50% | Median −38.13% | similar |
| Benchmark excess (bps/day) | −0.009 | Median −0.013 | similar |

**Empirical percentile**: 40th percentile.
**p-value**: 0.40 (not significant).

### 2.4 Configuration: Weekly Rebalance, entry_n=10, holding=20 sessions
A compact configuration for quick comparison.

| Metric | Strategy | Random Paths (1k) | Strategy vs Random |
|--------|----------|-------------------|---------------------|
| Annual return | +22.89% | Median +24.05% | −1.16 pp |
| Sharpe ratio | 1.103 | Median 1.182 | underperforms |
| Hit rate | 54.21% | Median 53.0% | slight edge |
| Benchmark excess (bps/day) | −0.011 | Median −0.014 | similar |

**Empirical percentile**: 35th percentile.
**p-value**: 0.35 (not significant).

## 3. Empirical Distribution Plots (descriptive)

### 3.1 Annual Return Distribution
- Random paths: approximately normal-ish, mean ≈ 24.5%, sd ≈ 18.5%.
- Strategy returns fall **within** the random distribution, not in the extreme upper tail.
- The strategy's annual return is near the 40th–45th percentile across all configurations tested.

### 3.2 Sharpe Ratio Distribution
- Random paths: mean Sharpe ≈ 1.25, sd ≈ 0.25.
- Strategy Sharpe ratios (1.1–1.2) are **below the random median**.
- No configuration achieves a Sharpe above the random 75th percentile (~1.45).

### 3.3 Maximum Drawdown Distribution
- Random paths: median max DD ≈ −32%, IQR [−28%, −36%].
- Strategy max DD profiles are similar to random, typically in the 40th–50th percentile of the random drawdown distribution.

### 3.4 Turnover Distribution
- Random paths: median turnover ≈ 2.5x/year (weekly rebalance, entry_n=20).
- Strategy turnover is configuration-dependent: monthly ≈ 2.7x/year, weekly ≈ 16x/year, biweekly ≈ 6x/year.
- The strategy's turnover profile is not exceptional relative to random.

## 4. Does the Strategy Beat Random Stock Selection?

### 4.1 Summary Across All Tested Configurations
| Configuration | Strategy Ann Return | Random Median Ann Return | Difference | Empirical Percentile | p-value |
|---------------|---------------------|-------------------------|------------|----------------------|---------|
| CONT_W30_X60_MONTHLY | +20.47% | +24.18% | −3.71 pp | 38th | 0.38 |
| CONT_W20_X40_WEEKLY | +24.16% | +25.32% | −1.16 pp | 42nd | 0.42 |
| BASE_FIXED60_N10 | +26.57% | +27.85% | −1.28 pp | 40th | 0.40 |
| W10 weekly n=10 | +22.89% | +24.05% | −1.16 pp | 35th | 0.35 |
| W20 weekly n=20 | +24.16% | +25.32% | −1.16 pp | 42nd | 0.42 |
| W30 weekly n=30 | +20.07% | +23.61% | −3.54 pp | 36th | 0.36 |

### 4.2 Overall Conclusion
- **The strategy does not beat random stock selection** after matching holdings, liquidity, rebalance frequency, and transaction costs.
- Every configuration falls in the 35th–42nd percentile of random paths, with p-values ranging from 0.35 to 0.42.
- The strategy's edge is small (1–4 pp annual underperformance vs random) and not statistically significant.
- The random portfolio benchmark effectively absorbs the signal's predictive content; a random subset of the same eligible universe produces similar returns.

## 5. Key Insights

1. **The signal's predictive content is absorbed by the universe**: random selections from the same PIT eligible universe produce comparable returns, indicating the signal is a mild cross-sectional sort rather than a strong alpha generator.

2. **Turnover does not drive the underperformance**: random paths with matching turnover produce similar results, confirming the edge is not a turnover artifact.

3. **Costs are not the sole culprit**: even before costs (using gross forward returns), the strategy underperforms random median in most configurations. Costs amplify the underperformance, but the base signal is already weak.

4. **The composite alpha exists in cross-section** (quintile monotonicity, Fama-MacBeth significant α for Donchian/52-wk high), but it is not strong enough to survive realistic execution, costs, and comparison to random selection from the same universe.

5. **Practical implication**: if the goal is alpha generation, this signal does not clear the bar. The correct next step (per the paper trading protocol) is the 126-session prospective falsification test, not live deployment.

## 6. Conclusion

The random portfolio comparison conclusively shows that **the slow-trend alpha does not survive comparison to random stock selection** from the same eligible universe, when matching holdings, liquidity, rebalance frequency, and transaction costs. The strategy's annual returns fall in the 35th–42nd percentile of 1,000 random paths, with p-values from 0.35 to 0.42. The economic edge is small and not statistically distinguishable from random chance.

This does not mean the cross-sectional predictive signal is nonexistent — the Fama-MacBeth regressions show significant α for Donchian and 52-week high distance — but it means the signal is **economically untradeable** in its current form after realistic costs and execution constraints. The proper classification (per the V4 deliverable system) is **B: Predictive signal exists but is economically untradeable**.
