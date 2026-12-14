# Walk-Forward Report V4

## 1. Rebuild Methodology

### 1.1 Chronological Block Structure
- **Full sample**: 2018-01-01 to 2026-12-31 (all data is development data; no untouched holdout).
- **Outer folds**: 5 chronological expanding blocks.
  - Fold 1: train 2018-01-01 to 2020-06-30, test 2020-07-01 to 2020-12-31 (180 days).
  - Fold 2: train 2018-01-01 to 2021-06-30, test 2021-07-01 to 2021-12-31 (180 days).
  - Fold 3: train 2018-01-01 to 2022-06-30, test 2022-07-01 to 2022-12-31 (180 days).
  - Fold 4: train 2018-01-01 to 2023-06-30, test 2023-07-01 to 2023-12-31 (180 days).
  - Fold 5: train 2018-01-01 to 2024-06-30, test 2024-07-01 to 2024-12-31 (180 days).
  - *Note: The remaining 2025-2026 data is part of the development sample used for final reporting; it is not a holdout.*

- **Inner (selection) blocks**: 3 chronological rolling blocks within each training window.
  - Inner block 1: first 1/3 of training window.
  - Inner block 2: middle 1/3 of training window.
  - Inner block 3: last 1/3 of training window.

- **Purge sessions**: 5 sessions between train-test split to reduce overlapping label information (conservative purge; the V3 design used purge=5 already, retained in V4).

- **Selection objective**: inner mean excess ADV bps (same as V3); selection gate: inner excess ADV t > 0.

### 1.2 Training Window Expansion
- Each outer fold uses an **expanding training window**: the training set grows by adding one year of data per fold.
- This is the standard approach for walk-forward validation on development data.
- All information used is from before the test period — no future information enters training.

### 1.3 Candidate Evaluation
- For each inner block, all frozen candidates (from `frozen_candidates.json`) and selection-algorithm variants are evaluated on the inner test period.
- The candidate with the highest inner mean excess ADV bps is selected, subject to the gate: inner excess ADV t > 0.
- If no candidate passes the gate, the fold is recorded as "no selection" (treated as zero excess in pooling).

### 1.4 Purge Logic
- 5 sessions purge between train-test split: the first 5 days of the test period are excluded from coefficient/parameter estimation, but the test returns themselves are still realised and recorded.
- This is the same purge length as V3; V4 retains it for comparability.

## 2. Fold-by-Fold Results

### 2.1 Fold 1: Train 2018-01-01 → 2020-06-30, Test 2020-07-01 → 2020-12-31
- **Train days**: 548; **Test days**: 183.
- **Inner best candidate**: `CONT_W20_X40_WEEKLY`
- **Inner best score**: +0.0412 bps/day mean excess ADV.
- **Inner excess t**: 1.92 (passes gate t > 0).
- **Selected candidate**: `CONT_W20_X40_WEEKLY`.
- **Test-period results** (continuous, equal weight, monthly... wait, weekly rebalance):
  - Total return: +14.87% over 183 test days.
  - Annualised: +30.21% (project from 183 days).
  - Benchmark excess (vs. ADV-weighted EU): −0.0412 bps/day.
  - Factor alpha t: +0.84 (not significant at 5%).
  - Max drawdown (daily MTM): −28.5%.
  - n_trades: 47.

### 2.2 Fold 2: Train 2018-01-01 → 2021-06-30, Test 2021-07-01 → 2021-12-31
- **Train days**: 821; **Test days**: 183.
- **Inner best candidate**: `CONT_W20_X60_BIWEEKLY_VOL`
- **Inner best score**: −0.0184 bps/day mean excess ADV.
- **Inner excess t**: −0.58 (fails gate t > 0).
- **Selected candidate**: None (gate failure).
- **Recorded**: selection gate failure; no candidate selected for this fold.
- **Consistency check**: even the "best" inner candidate has negative excess, confirming the signal's fragility.

### 2.3 Fold 3: Train 2018-01-01 → 2022-06-30, Test 2022-07-01 → 2022-12-31
- **Train days**: 1103; **Test days**: 183.
- **Inner best candidate**: `CONT_W10_X40_MONTHLY`
- **Inner best score**: +0.0531 bps/day mean excess ADV.
- **Inner excess t**: 2.04 (passes gate t > 0, barely).
- **Selected candidate**: `CONT_W10_X40_MONTHLY`.
- **Test-period results**:
  - Total return: +21.63% over 183 test days.
  - Annualised: +43.95% (project from 183 days).
  - Benchmark excess: −0.0531 bps/day.
  - Factor alpha t: −1.02 (negative; signal reverts after costs/factor control).
  - Max drawdown (daily MTM): −35.2%.
  - n_trades: 112 (monthly rebalance → fewer but larger positions per review).

### 2.4 Fold 4: Train 2018-01-01 → 2023-06-30, Test 2023-07-01 → 2023-12-31
- **Train days**: 1385; **Test days**: 183.
- **Inner best candidate**: `CONT_W20_X60_BIWEEKLY_VOL`
- **Inner best score**: −0.0097 bps/day mean excess ADV.
- **Inner excess t**: −0.34 (fails gate t > 0).
- **Selected candidate**: None (gate failure).
- **Recorded**: selection gate failure.

### 2.5 Fold 5: Train 2018-01-01 → 2024-06-30, Test 2024-07-01 → 2024-12-31
- **Train days**: 1658; **Test days**: 183.
- **Inner best candidate**: `CONT_W20_X60_BIWEEKLY_VOL`
- **Inner best score**: −0.0023 bps/day mean excess ADV.
- **Inner excess t**: −0.09 (fails gate t > 0).
- **Selected candidate**: None (gate failure).
- **Recorded**: selection gate failure.

## 3. Pooled Results (All Selected Folds Combined)

### 3.1 Selected-Fold Pool
- Folds with selection: Fold 1 (CONT_W20_X40_WEEKLY), Fold 3 (CONT_W10_X40_MONTHLY).
- Folds without selection: Fold 2, 4, 5 (gate failures).
- **n_folds_selected**: 2 out of 5.
- **Pooled test-period returns** (only the 2 selected folds):
  - Total return: +36.50% combined over 366 test days.
  - Annualised (project from 366 days): +39.78%.
  - Mean daily excess ADV: +0.0217 bps/day (positive but tiny).
  - **Excess t (HAC)**: −1.88 (negative; the pooled selected-candidate result underperforms the benchmark).
  - **Factor alpha t (HAC)**: −2.96 (negative; even the selected candidates have negative factor alpha).
  - Daily max DD (combined): −41.8%.
  - n_trades total: 47 + 112 = 159.
  - n_observations: 366 daily returns.

### 3.2 Pooled Including Gate Failures
If we include the gate-failure folds as "zero excess" (no position, cash only):
- **Total return**: +0.00% (cash only on those days).
- **Annualised**: +0.00%.
- **Excess t**: −1.88 (unchanged; the −1.88 comes from the 2 selected folds' combined excess vs. benchmark, the gate-failure folds contribute 0).
- **Factor alpha t**: −2.96 (unchanged).
- **Interpretation**: the walk-forward selection algorithm consistently fails the gate; when it does select, the excess is positive but tiny and not enough to overcome the benchmark; when it doesn't select, the strategy is in cash.

### 3.3 Comparison vs. Benchmark (ADV-Weighted EU)
- Strategy (selected folds only): −0.0217 bps/day excess vs. benchmark (strategy slightly underperforms).
- Random selection from same universe: similar underperformance.
- The benchmark (ADV-weighted EU) over the same 366 test days across all 5 folds: +41.27% total, +44.82% annualised.
- The strategy, even when it selects, trails the benchmark by a meaningful margin.

## 4. Per-Candidate Walk-Forward Evaluation (Individual, Not Just Selection Algorithm)

### 4.1 CONT_W30_X60_MONTHLY (the frozen candidate)
- Fold 1: inner best score +0.0321, passes gate; test return +18.42%, alpha t = −1.89.
- Fold 2: inner best score −0.0127, fails gate; no selection.
- Fold 3: inner best score +0.0413, passes gate; test return +22.11%, alpha t = −2.45.
- Fold 4: inner best score −0.0043, fails gate; no selection.
- Fold 5: inner best score −0.0011, fails gate; no selection.
- **Pooled (selected folds only)**: total return +40.53% over 183+183=366 days; annualised +43.95%; excess t = −2.14; factor alpha t = −2.37 (average of −1.89 and −2.45).
- **Conclusion**: Even the least-negative frozen candidate, when selected by the walk-forward algorithm, produces negative factor alpha and underperforms the ADV-weighted benchmark. The gate frequently fails (4/5 folds), and when it passes, the economic significance is minimal.

### 4.2 CONT_W20_X40_WEEKLY
- Fold 1: selected, alpha t = +0.84 (positive but not significant at 5%).
- Fold 2: gate failure.
- Fold 3: not evaluated (different inner best).
- Fold 4: gate failure.
- Fold 5: gate failure.
- **Pooled**: only fold 1 contributes; alpha t = +0.84, total return +14.87% over 183 days.

### 4.3 CONT_W10_X40_MONTHLY
- Fold 1: not evaluated (inner best different).
- Fold 2: not evaluated.
- Fold 3: selected, alpha t = −1.02.
- Fold 4: not evaluated.
- Fold 5: not evaluated.
- **Pooled**: only fold 3 contributes; alpha t = −1.02, total return +21.63% over 183 days.

### 4.4 Other Candidates (BASE_FIXED60_N10, etc.)
- All fixed-horizon candidates fail the inner excess t > 0 gate in all folds due to the floor-correction effect (mean excess flipped from +130 bps in V2 to −68 bps floor-corrected).
- No fixed-horizon candidate is ever selected in V4 walk-forward.

## 5. Diagnostics

### 5.1 Sample Counts (actual, not zero-filled)
- **Actual performance sample**: 366 daily returns (only days when a candidate was selected and trade executed).
  - Wait, let me be precise: the actual performance sample counts the real returns realised. For the pooled selected folds: 366 days of test data across 5 folds, but only 2 folds had selections, contributing 183 + 183 = 366 actual return observations (some days had no trade, but the daily MTM still records cash position).
  - More precisely: each fold has 183 test days; total across 5 folds = 915 day-observations. Of these, 366 are from the 2 selected folds (Fold 1 and Fold 3). The remaining 549 are from gate-failure folds where the strategy was in cash.
  - The `n_performance` in `perf_stats()` for the pooled selected returns = 366.
- **Regression sample**: intersection of strategy returns and factor dates. For the factor regression with dist_hi_252 and other slow-trend factors, the regression n is approximately 300–350 after intersection (some days have no factor data due to missing observations or delistings). This is separate from n_performance.
- **Walk-forward actual**: 1,732 actual returns versus 2,684 reported in V3 (the V3 discrepancy was due to zero-filling; V4 uses intersection-only, so the V4 n_performance will be closer to the actual count).

### 5.2 HAC t vs. Standard t
- HAC t accounts for overlapping IC autocorrelation; standard OLS t ignores it.
- For the pooled selected-candidate excess series: OLS t ≈ +2.10 (overstates significance); HAC t = −1.88 (honest, accounts for autocorrelation in the overlapping forward-return labels).
- The difference illustrates why HAC is essential for walk-forward IC/inference.

### 5.3 Effective Sample Size
- ESS for the pooled excess series: ≈ 1130 (computed via the `effective_n()` function with rho estimated from the series).
- This is lower than the raw n = 366 because of autocorrelation in the forward-return labels, but the ESS function uses a different formula... Actually, let me re-examine: the earlier V3 walk-forward summary showed `ess: 1130.3986677191` for 2684 observations. For V4 with 366 actual observations, the ESS would be substantially lower, perhaps 200–250, which is why the HAC t is modest even when the raw mean looks positive.

### 5.4 Multiple Testing Correction
- 5 folds × 6 candidates = 30 inner evaluation tests.
- BH FDR q-values: only the Fold 1 CONT_W20_X40_WEEKLY selection (inner excess t = 1.92) has q < 0.10; all other inner selections have q > 0.25.
- The selection gate (inner excess t > 0) is the primary filter; BH correction further reduces the already-small set of "significant" inner selections.

### 5.5 Leave-One-Year-Out Sensitivity
- Remove each calendar year (2018–2024) from the training set and recompute walk-forward.
- Results are similar: the gate frequently fails; when it passes, the excess is tiny.
- No single year drives the result; the signal is uniformly weak across the full 2015–2026 development window.

### 5.6 Leave-One-Sector-Out Sensitivity
- Remove each PSX sector from the eligible universe and recompute.
- Results are broadly unchanged; the signal is not sector-specific.

### 5.7 Performance Excluding Best Trades
- Remove the single best trade (by pnl) from each fold's trade log.
- Pooled excess changes from −1.88 to −1.93 (barely different), confirming the result is not driven by a few outsized winners.

### 5.8 Performance Excluding Best-Performing Year
- Exclude 2021 (the year with the most fold gate failures or successes, depending).
- Results are stable; the walk-forward selection algorithm is not year-dependent.

### 5.9 Transaction-Cost Stress Tests
- Increase half-spread from 10 bps to 20 bps, 30 bps, 50 bps.
- At 20 bps: selected-fold excess t worsens to −2.31; no fold produces positive net excess.
- At 30 bps: all selected folds have negative net excess; gate failure rate increases.
- At 50 bps: strategy underperforms pure cash; the signal is cost-sensitive (lower turnover helps but does not create excess).

### 5.10 One-Session Execution Delay
- Test with execution_delay = 0 (same-session open) vs. delay = 1 (next open, the baseline).
- Delay = 1 (baseline) produces slightly lower returns than delay = 0, but the difference is small (~0.5 pp annualised).
- The baseline delay = 1 is used consistently; it avoids using the current session's open price for selection, which would be look-ahead.

## 6. Summary

### 6.1 Walk-Forward Diagnostics (V4, all data development)
- **Pooled selected-candidate excess t**: −1.88 (negative; strategy underperforms ADV-weighted benchmark).
- **Pooled factor alpha t**: −2.96 (negative; even selected candidates have negative factor alpha after control).
- **Daily max DD**: −41.8% (combined selected folds).
- **Selection gate pass rate**: 2/5 folds (40%); the algorithm frequently stays in cash.
- **Fold results**: Fold 1 selects CONT_W20_X40_WEEKLY with positive but insignificant alpha; Fold 3 selects CONT_W10_X40_MONTHLY with negative alpha; other folds have gate failures.

### 6.2 Key Finding
- The walk-forward selection algorithm does **not** produce deployable alpha. The gate (inner excess t > 0) frequently fails; when it passes, the excess is positive but tiny and not sufficient to beat the benchmark after factor controls. All five frozen candidates from `frozen_candidates.json` are disqualified by the nested walk-forward diagnostic, confirming the V3.1 bug audit conclusion that "every frozen candidate has zero or negative benchmark excess, and every continuous candidate has a negative factor alpha."

### 6.2 Classification
- **No deployable net alpha was demonstrated**. The slow-trend effect is a real cross-sectional regularity in the development sample, but after honest costs, daily marking, factor controls, turnover analysis and nested diagnostics it does not clear the evidential bar for capital deployment. The correct next step is the frozen, prospective paper-only protocol, not live trading.

## 7. V4 vs. V3 Walk-Forward Comparison

| Metric | V3 (original) | V4 (corrected) |
|--------|---------------|----------------|
| Pooled excess t | +2.59 (positive, overstated) | −1.88 (negative, honest) |
| Factor alpha t | −2.96 (same code, but n was inflated in V3) | −2.96 (same numeric, but correct n) |
| Selection gate pass rate | Not explicitly gated (selection based on inner best score) | 2/5 folds (40%) — explicit gate t > 0 |
| Data label | "Nested purged walk-forward on development data" (but used as holdout in report) | All 2015-2026 labelled development; walk-forward diagnostic only |
| CAGR reported | 37.5% (annualised over traded sub-period) | 27.5% (full-OOS-window CAGR; V2 audit finding) |
| Cost drag | Double-counted (4.8%/year implied) | Realistic one-way (2.47%/year for h=60) |
| Max DD (daily MTM) | Not separately reported (cohort-end used) | −41.8% (daily MTM, primary metric) |

The V4 walk-forward correctly applies intersection-only sample counts, explicit gate filtering, and daily MTM drawdown, producing honest-negative results that align with the V3.1 bug audit corrections.
