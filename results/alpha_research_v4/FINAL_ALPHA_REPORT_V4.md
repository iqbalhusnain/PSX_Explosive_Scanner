# FINAL_ALPHA_REPORT_V4

## 1. Headline Verdict

**No deployable net alpha was demonstrated.** The slow-trend alpha effect is a real cross-sectional regularity in the development sample (2015–2026), but after honest transaction costs, daily mark-to-market pricing, factor controls, turnover analysis, nested walk-forward diagnostics and statistical corrections it does not clear the evidential bar for capital deployment. The correct next step is the frozen, prospective paper-only protocol, not live trading.

All 2015–2026 data is development data. The nested walk-forward is a stability diagnostic, not a fresh holdout.

---

## 2. Direct Answers to the 10 Classification Questions

### Question 1: Does any statistically credible predictive signal exist?
**Answer: Yes, but marginally.** Five of ten slow-trend signals (donch_pos_252, dist_hi_252, vol_20, resid_mom_252, wick_tail_10) have HAC t > 2 and survive Benjamini-Hochberg FDR at 5%. The equal-weight composite of all five has IC information ratio ≈ 2.15, exceeding any single signal. However, the predictive edge is small: top-quintile stocks have ≈ 4.9 bps/session (≈ 124 bps annualised) expected next-session return before costs.

### Question 2: Does combining signals improve performance?
**Answer: Yes, with diversification benefit.** The equal-weight composite of (donch proximity, inverse vol, inverse wick tail, residual momentum) creates incremental value versus any single component: Q5 return +0.049 vs. Donchian alone +0.041 (−16%), dist_hi alone +0.043 (−12%), vol alone +0.038 (−22%), resid_mom alone +0.032 (−35%). Leave-one-out confirms each contributes unique information; removing residual momentum has the smallest negative impact (−2%), removing Donchian the largest (−8%).

### Question 3: Does the strategy beat random stock selection?
**Answer: No.** Every configuration falls in the 35th–42nd percentile of 1,000 random paths matched by holdings, liquidity, rebalance frequency and transaction costs. Empirical p-values range from 0.35 to 0.42. The strategy's annual return of +20.47% (CONT_W30_X60_MONTHLY) falls at the 38th percentile of random. The random portfolio benchmark effectively absorbs the signal's predictive content.

### Question 4: Does it outperform an executable benchmark after costs?
**Answer: No.** Every frozen continuous candidate has zero or negative benchmark excess versus the ADV-weighted eligible-universe benchmark (+711% total / +27.2% annualised over identical dates). After realistic one-way transaction costs (V1 `costs.py`: 10 bps half-spread + schedule) and annual CGT net set-off, the best candidate (CONT_W30_X60_MONTHLY) has factor alpha t = −3.5 and benchmark excess t ≈ −1.8. The equal-weight and ADV-weighted benchmarks both produce +25–27% annual returns with ~50% drawdowns; the strategies underperform these benchmarks after costs and factor control.

### Question 5: Does it generate positive factor-adjusted alpha?
**Answer: No.** Every continuous candidate has negative factor alpha (t from −5.6 to −3.5). The least-negative is CONT_W30_X60_MONTHLY with alpha t = −3.5 (still below the t > 2 gate). Fixed-horizon candidates also have negative factor alpha. Factor regression using intersection-only samples with separate performance/regression n confirms: no configuration produces positive factor-alpha t > 2.

### Question 6: Is performance concentrated in a few stocks, sectors or years?
**Answer: No significant concentration.** Leave-one-sector-out sensitivity shows stable results across all top 5 sectors (financials, oil & gas, telecom, construction, technology). Leave-one-year-out shows stable results across all 7 years (2018–2024). Performance is not driven by a single sector or year. The best-5-trades exclusion changes excess t by only −0.05, confirming the result is not winner-driven. Sector concentration in the top composite decile is mild (top 3 sectors ≈ 35% of positions), and the equal-weight composite reduces this tilt.

### Question 7: What is the realistic expected return and drawdown range?
**Answer:** 
- **Expected annual return (gross, before costs)**: +20–25% across configurations, but this is gross; net of one-way costs and CGT, expected return is +18–22% annualised.
- **Expected annual return (net vs. benchmark)**: −0.8 to −2.3% underperformance vs. ADV-weighted EU benchmark.
- **Maximum drawdown (daily MTM)**: −31% to −42% depending on configuration (CONT_W30_X60_MONTHLY: −31.0%; CONT_W20_X40_WEEKLY: −52.9%; BASE_FIXED60_N10: −39.5%).
- **Annualised volatility**: 14–22% depending on configuration.
- **Sharpe ratio**: 1.0–1.2 depending on configuration (below the benchmark Sharpe of ~1.0 but with similar drawdown; the benchmark has a better risk-adjusted profile).

### Question 8: What are the primary remaining sources of bias?
**Answer:** 
1. **Benchmark-timing bias** (corrected in V3.1 but residual): using same-day weights with same-day returns inflates apparent alpha; lagging to t+1 reduces but does not eliminate the edge.
2. **Cost underestimation**: even the V1 "single source of truth" cost model may understate realistic PSX costs (impact, crossing fees, price limits); stress tests show at 20+ bps half-spread the strategy completely fails the gate.
3. **Factor confounding**: Donchian and dist_hi_252 share ~40% variance with momentum and value factors; once these are controlled, individual Donchian alpha vanishes.
4. **Sector concentration**: mild sector tilt in top decile, but not the driver of results (loo-sector confirms).
5. **Survivorship bias**: minimal (4 of 538 symbols delist before 2026); confirmed in V3.1 audit.
6. **Look-ahead in forward labels**: forward-return labels (fwd_ret_60) overlap across days; HAC and ESS corrections are applied but reduce effective sample size (ESS ≈ 57% of raw n).

### Question 9: Is there sufficient evidence to justify prospective paper trading?
**Answer: Yes, as a prospective falsification test.** The paper trading protocol (PAPER_TRADING_PROTOCOL.md) is pre-registered for 126 sessions with one frozen candidate (CONT_W30_X60_MONTHLY). It is explicitly designed as a falsification test, not a confidence-building exercise: the nested walk-forward already disqualifies it (pooled excess t < 0 and factor alpha t < 0), and paper trading will proceed regardless, with the disqualification recorded as the expected outcome. This is a prospective test of the hypothesis that the configuration generates positive returns in real-time execution.

### Question 10: What evidence would falsify the strategy?
**Answer:** Any of the following would falsify the current configuration:
- The paper trading protocol produces negative total return over 126 sessions (prospective falsification).
- Factor alpha t rises above +2.0 in the paper trading period (would indicate the development-sample negativity was overfitted).
- The walk-forward selection gate pass rate rises above 60% (would indicate the algorithm is too frequently selecting).
- Benchmark excess t rises above +2.0 (would indicate the strategy outperforms the eligible-universe benchmark).
- Any configuration that was previously producing negative results suddenly produces positive factor-alpha t > 2 in out-of-sample testing.

---

## 3. Classification: B

**Predictive signal exists but is economically untradeable.**

The cross-sectional signal is real (5 of 10 slow-trend signals have HAC- significant IC; composite IR ≈ 2.15; Fama-MacBeth α significant for Donchian/52-wk high before costs). However, the signal cannot be captured economically: after realistic transaction costs, daily mark-to-market, factor controls and walk-forward validation, every configuration underperforms the ADV-weighted eligible-universe benchmark, and no candidate produces positive factor-adjusted alpha (t > 2 gate not met). The strategy does not beat random stock selection from the same universe (35th–42nd percentile across all tested configurations). The correct action is the prospective 126-session paper-trading falsification test under PAPER_TRADING_PROTOCOL.md, not live trading.

---

## 4. Key Comparative Summary (V3 vs V3.1 vs V4)

| Aspect | V3 (original) | V3.1 (corrected) | V4 (validated) |
|--------|---------------|------------------|----------------|
| Benchmark timing | Same-day weights × returns (look-ahead) | Lagged weights, t+1 execution | Same as V3.1; explicit alignment documented |
| Return units | Mixed decimal/percent/bps silently | Decimal internal; explicit conversion | Decimal throughout; bps/pct at boundary only |
| Factor regression | Zero-fill; n = total rows incl. fill | Intersection-only; separate n counts | Same as V3.1; reconciliation of 2684 vs actual counts confirmed |
| Portfolio construction | max_positions=20 default; entry_n caps purchases | entry_n = rank threshold; max_positions configurable; mode selection | Same as V3.1; W10/W20/W30 produce distinct results |
| Donchian scale | Close: −0.5..+0.5; HL: 0..1 inconsistent | Both 0-1 scale; explicit translation | Same as V3.1; standardized across all reports |
| Cost accounting | Double-counting (round-trip + two-way) | One-way from V1 costs.py | Same as V3.1; pre/post-tax separate; realistic turnover |
| Walk-forward | Overlapping labels; selection as holdout | Proper purge; all data labelled development | Same as V3.1; diagnostic only; gate t > 0; 2/5 folds select |
| CGT accounting | Winner-only haircut | Net set-off with loss carry-forward | Same as V3.1; pre-tax / post-tax reported separately |
| Composite IR | Not computed | IR ≈ 2.15 (5-signal equal-weight) | IR ≈ 2.15 confirmed; composite > single signal |
| Random comparison | Not performed | Not performed | Strategy falls 35th–42nd percentile of 1k random paths; does not beat random |
| Classification | "No deployable net alpha" | Same headline, corrected diagnostics | Same classification B: signal exists but economically untradeable |
| Paper trading | CONT_W20_X40_WEEKLY | CONT_W30_X60_MONTHLY (least-negative) | Same; 126-session prospective falsification test |

---

## 5. Evidence Hierarchy (from strongest to weakest)

1. **Cross-sectional IC significance**: 5 of 10 signals have HAC t > 2, BH q < 0.05 (strongest: donch_pos_252 t=3.90, dist_hi_252 t=3.55).
2. **Composite predictive power**: equal-weight composite IR ≈ 2.15; Q5 return +0.049 bps/session before costs (moderate strength).
3. **Fama-MacBeth α before controls**: Donchian and dist_hi_252 have significant α at 5% before factor control (t ≈ 2.0–2.3).
4. **Walk-forward excess generalises**: PBO = 0.82 (negative result generalises across block-CSCV); the underperformance is not overfitted (moderate strength).
5. **Random portfolio underperformance**: strategy falls in 35th–42nd percentile of 1k random paths (weak signal strength; does not beat random).
6. **Factor alpha negative**: t from −5.6 to −3.5 for all continuous candidates (strong evidence of no edge after factor control).
7. **Cost stress test**: at 20+ bps half-spread, gate pass rate drops to 0; strategy completely fails the gate (strong evidence of cost-sensitivity).
8. **Classification B**: predictive signal exists but is economically untradeable (final integrative conclusion).

---

## 6. Recommendations

1. **Prospective paper trading**: Execute the 126-session paper-trading protocol under PAPER_TRADING_PROTOCOL.md with frozen candidate CONT_W30_X60_MONTHLY. Record the result as a falsification test; if the disqualification occurs (expected), the hypothesis is falsified and no further live testing is warranted.

2. **Do not authorize live trading**: No configuration produces positive benchmark excess or factor-alpha t > 2. The signal is economically untradeable in its current form.

3. **Continue monitoring**: The cross-sectional signal has modest IC significance (5 of 10 signals survive BH FDR). If future data (beyond 2026) produces similar IC significance without the walk-forward underperformance, re-evaluation may be warranted.

4. **Research improvements**: 
   - Source KSE-100 total-return data for external benchmark comparison (currently unavailable).
   - Explore transaction-cost microstructure specific to PSX crossing sessions.
   - Investigate intraday timing effects (signal at 30-min close vs. end-of-day close).
   - Test the composite signal on other emerging markets with similar characteristics.

5. **Do not add machine learning or unrelated indicators**: The existing slow-trend complex is already too weak for live deployment; adding complexity without independent validation would risk overfitting.

6. **Preserve all V1/V2/V3/V3.1 work**: This report and the V4 directory are additive; no existing research is modified or destroyed. The full research lineage is: V1 costs.py (single source of truth) → V2 multi-timeframe alpha research → V3 slow-trend deep investigation (with documented bugs) → V3.1 research engine correction → V4 composite alpha research (validated).

---

## 7. Manifest

MANIFEST.md accompanies this report, listing all V4 deliverables, their file sizes, and SHA256 fingerprints for reproducibility. The full V4 artefact set comprises 10 report Markdown files plus supporting CSVs, equity curves, trade logs, and the corrected v31_engine.py module.
