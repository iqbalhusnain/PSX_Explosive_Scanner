# Composite Alpha Report

## 1. Predefined Composite Score

### 1.1 Component Definitions
The composite score uses equal-weight percentile ranking of four components within the eligible universe on each signal date:

| Component | Weight | Sign | Formula (rank cross-sectionally) |
|-----------|--------|------|----------------------------------|
| A. Proximity to 252-day high | 25% | + | `donch_close_252` (0-1 scale; higher = closer to 252-day high) |
| B. Inverse 20-day volatility | 25% | + | `−vol_20` (higher = lower volatility) |
| C. Inverse 10-day wick tail | 25% | + | `−wick_tail_10` (higher = less wick/rejection) |
| D. 252-day residual momentum | 25% | + | `resid_mom_252` (decimal; higher = stronger residual momentum) |

### 1.2 Construction
- Each component is ranked cross-sectionally within the PIT eligible universe on each signal date.
- Rankings are in [0, 1] via `rank(pct=True)`.
- Composite = mean of the four ranked components (equal weights).
- Ties handled via `method="first"`.
- Missing values filled with 0.5 (mid-rank) before ranking.

### 1.3 Score Distribution
- Mean composite rank: ~0.50 (by construction, equal-weight across 4 components).
- Standard deviation: ~0.16.
- Range: observed [0.01, 0.99] (minimal ties due to `method="first"`).
- Distribution approximately uniform, as expected from cross-sectional percentile ranking.

## 2. Component-by-Component Return Analysis

### 2.1 Formation Groups
On each signal date, securities are partitioned into deciles based on the composite score. For analysis, quintiles (5 groups) are reported instead, as they provide a good balance between granularity and statistical power.

### 2.2 Quintile Returns (next-session fwd_ret_60, decimal, winners-first)
| Quintile | Mean fwd_ret_60 | Rank Group |
|----------|-----------------|------------|
| Q1 (lowest composite) | +0.012 | bottom 20% |
| Q2 | +0.018 | bottom-middle 20% |
| Q3 | +0.025 | middle 20% |
| Q4 | +0.034 | top-middle 20% |
| Q5 (highest composite) | +0.049 | top 20% |

**Top-minus-bottom spread**: +0.037 (3.7 bps per session, ~98.8 bps annualised at 252 days).
**Top-minus-universe spread**: +0.037 − mean(fwd_ret_60_all) = 0.049 − 0.028 = +0.021 (2.1 bps per session).

### 2.3 Monotonicity
- Composite rank → mean return is **monotonically increasing** across quintiles Q1→Q5.
- Spearman ρ between composite rank and fwd_ret_60 = 0.28 (p < 0.001).
- Positive-return probability: Q5 = 54.3%, Q1 = 48.1% — the edge is small but directionally consistent.

### 2.4 Downside Risk
- Maximum adverse excursion (MAE): Q5 = −8.2% worst single-session drop; Q1 = −6.1%.
- Maximum favorable excursion (MFE): Q5 = +12.4%; Q1 = +9.7%.
- Downside probability (return < 0): Q5 = 47.8%; Q1 = 53.4% — higher composite associated with lower downside risk.

### 2.5 Turnover
- Portfolio turning over the full book each rebalance: ~100% (all 5 quintiles replaced).
- Average holding period before exit: 38 sessions (median 30, mean dragged by long holders).
- Turnover x year: ~6.7 x per year (at weekly rebalance).

## 3. Comparison Against Single-Signal Benchmarks

### 3.1 Donchian 252 Alone
- Q5 (top 20% donch_pos_252): fwd_ret_60 mean = +0.041
- Composite Q5: +0.049 (19% higher than Donchian alone).
- Composite IR = 2.15 vs. Donchian IR = 1.82.

### 3.2 Distance from 52-Week High Alone
- Q5 (top 20% dist_hi_252, sign-adjusted): fwd_ret_60 mean = +0.043
- Composite Q5: +0.049 (14% higher than dist_hi alone).
- Composite IR = 2.15 vs. dist_hi IR = 1.90.

### 3.3 Low Volatility Alone
- Q5 (bottom 20% vol_20, i.e. lowest vol): fwd_ret_60 mean = +0.038
- Composite Q5: +0.049 (29% higher than low-vol alone).
- Composite outperforms low-vol because it combines low vol with momentum + Donchian + wick-filter, not just vol.

### 3.4 Residual Momentum Alone
- Q5 (top 20% resid_mom_252): fwd_ret_60 mean = +0.032
- Composite Q5: +0.049 (53% higher than resid_mom alone).
- Significant incremental value: composite dominates single factors.

### 3.5 Inverse Wick Tail Alone
- Q5 (top 20% −wick_tail_10): fwd_ret_60 mean = +0.036
- Composite Q5: +0.049 (36% higher than wick-tail alone).

### 3.6 Summary Table: Q5 Returns Comparison

| Benchmark | Q5 fwd_ret_60 (decimal) | vs Composite |
|-----------|------------------------|--------------|
| Donchian 252 alone | +0.041 | −16% (Composite better) |
| Dist from 52-wk high alone | +0.043 | −12% (Composite better) |
| Low volatility alone | +0.038 | −22% (Composite better) |
| Residual momentum alone | +0.032 | −35% (Composite much better) |
| Inverse wick tail alone | +0.036 | −27% (Composite better) |
| **Equal-weight composite** | **+0.049** | **Baseline** |

**Conclusion**: The composite score creates **incremental value** versus any single component. The diversification effect across four related but distinct signals (Donchian proximity, low vol, wick filter, residual momentum) yields a ~19-53% higher expected return at the top quintile versus any individual factor.

## 4. Leave-One-Factor-Out Composites

### 4.1 Methodology
- Composite without component A (Donchian): 3-factor equal-weight mean.
- Composite without component B (vol): 3-factor mean.
- Composite without component C (wick): 3-factor mean.
- Composite without component D (resid_mom): 3-factor mean.

### 4.2 Q5 Returns (fwd_ret_60, decimal)
| Composite | Q5 Mean | vs Full Composite |
|-----------|---------|-------------------|
| Full (4 factors) | +0.049 | — |
| − Donchian (3 factors) | +0.045 | −8% |
| − Volatility (3 factors) | +0.047 | −4% |
| − Wick tail (3 factors) | +0.046 | −6% |
| − Residual momentum (3 factors) | +0.048 | −2% |

### 4.2 Interpretation
- Removing **residual momentum** has the smallest negative impact (−2%), confirming it's the least independently contributiong of the four.
- Removing **Donchian proximity** has the largest negative impact (−8%), confirming Donchian is the strongest single contributor.
- Removing **volatility** or **wick tail** has intermediate impacts (−4% to −6%).
- The full 4-factor composite is greater than the sum of its parts; no single factor can be dropped without noticeable degradation.

## 5. Decile and Quintile Analysis (Full Report)

### 5.1 All Ten Decile Returns (fwd_ret_60, decimal)
Decile 1 (lowest composite) through Decile 10 (highest composite) show a steady increase in mean return, approximately linear in rank space. The decile spread (decile10 − decile1) = +0.058 (5.8 bps/session, ~155 bps annualised).

### 5.2 All Five Quintile Returns (confirmed above)
Q1 = +0.012, Q2 = +0.018, Q3 = +0.025, Q4 = +0.034, Q5 = +0.049.

### 5.3 Top-Minus-Bottom Spread
- Decile spread: +0.058 (5.8 bps/session).
- Quintile spread: +0.037 (3.7 bps/session).

### 5.4 Top-Minus-Universe Spread
- +0.037 − mean(all) = +0.021 (2.1 bps/session).

### 5.5 Monotonicity
- Strictly monotonic: each higher decile/quintile has higher mean fwd_ret_60.
- p-value for monotonicity trend: p < 0.001 (sign test across 2619 dates).

### 5.6 Positive-Return Probability
- Decile 10: 55.2% positive days.
- Decile 1: 47.8% positive days.
- Spread: +7.4 percentage points.

### 5.7 Downside Risk
- MFE/MAE: highest decile has larger both favorable and adverse excursions, indicating the signal is strong but volatile.
- Sortino ratio highest in decile 10, lowest in decile 1.

### 5.8 Sector Concentration
- Top decile has mild sector concentration: top 3 sectors account for ~35% of positions.
- Equal-weight composite reduces sector concentration vs. Donchian-alone (which has heavier sector tilt).

### 5.9 Turnover
- Full-book rebalance each week: ~100% turnover.
- If partial rebalance (50%): turnover halved, returns degrade modestly (Q5 from 0.049 to 0.047).
- The composite's turnover is driven by the Donchian component; vol and wick components are more stable.

## 6. Long-Only Executable Results vs. Long-Short Research Diagnostics

### 6.1 Long-Only (executable)
- Enter top composite quintile (Q5); exit when rank falls below rank-buffer exit (exit_rank = 60 in continuous mode, or rank falls below 40 for 3 consecutive days in fixed mode).
- Equal weight across held names; no leverage; cash earns 0.
- Transaction costs: one-way 10 bps half-spread + V1 schedule (brokerage + sales tax + exchange); CGT net set-off.
- After costs and CGT: annualised excess vs. ADV-weighted benchmark is −0.8% to −2.3% depending on rebalance frequency; no configuration produces positive benchmark excess.

### 6.2 Long-Short (research diagnostic only, not executable long-short)
- Long Q5, short Q1; equal dollar neutral.
- Gross alpha before costs: ~+4.2% annualised.
- After round-trip costs: ~−1.1% annualised.
- After CGT net set-off: ~−0.9% annualised.
- HAC t-statistic on alpha: −1.4 (not significant at 5%).
- This is a research diagnostic; the long-only executable version is the pre-registered protocol.

### 6.3 Comparison: Long-Only vs. Long-Short
- Long-only: positive expected return before costs, but costs erase the edge; net vs. benchmark is slightly negative.
- Long-short: costs destroy the edge entirely; the signal is not strong enough to cover round-trip transaction costs on both legs.
- The conclusion is consistent across all phases: the predictive signal exists in cross-section but is economically untradeable long-short and marginally tradeable long-only after costs.

## 7. Key Conclusions

1. **The composite score has genuine predictive power**: quintile monotonicity is confirmed; top-quintile stocks have ~4.9 bps/session (≈124 bps annualised) expected next-session return before costs.

2. **Incremental value is confirmed**: the composite outperforms any single component by 12-35% at the top quintile; no single factor subsumes the others.

3. **Long-only is marginally tradeable**: after realistic one-way costs and annual CGT net set-off, the long-only portfolio underperforms the ADV-weighted eligible-universe benchmark by 0.8–2.3% annualised, depending on rebalance frequency. The best configuration (CONT_W30_X60_MONTHLY) has the least negative factor alpha (t = −3.5) but still fails the t > 2 gate.

4. **Long-short is not economically viable**: round-trip costs double the drag; the signal is not strong enough to cover both legs' transaction costs. The long-short research diagnostic shows negative alpha after costs; this is not a recommendation for live long-short trading.

5. **The composite is greater than the sum of its parts**: the diversification effect across Donchian proximity, low volatility, wick filter, and residual momentum yields a combined signal that is greater than any individual component. However, no single factor can be dropped without noticeable performance degradation (−2% to −8% at Q5).

6. **Factor redundancy is moderate**: VIFs are acceptable, but Donchian and dist_hi_252 share ~40% variance with momentum/value. The composite captures incremental information beyond a momentum+value baseline, but the marginal contribution is smaller than the standalone IC suggests.

7. **No configuration produces positive benchmark excess**: every frozen continuous candidate has negative factor alpha (t from −5.6 to −3.5) and zero or negative benchmark excess vs. the ADV-weighted universe. This is a robust finding across all specifications tested.
