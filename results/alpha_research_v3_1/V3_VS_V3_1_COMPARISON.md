# V3 vs V3.1 Comparison

## Engine-Level Corrections (Apples-to-Apples)

| Area | V3 Engine | V3.1 Engine | Effect on Results |
|------|-----------|-------------|-------------------|
| **Benchmark timing** | Same-day weights × same-day returns (look-ahead bias) | Weights at t, returns at t+1; lagged PIT universe | Shifts OOS excess from +130 bps (V2 reported) to −68 bps (floor-corrected); daily MTM drawdown ~45% vs ~31% at cohort ends |
| **Return units** | Mixed decimal/percent/bps silently | Decimal internal; `to_bps/to_pct/from_bps/from_pct` helpers | All alphas, ICs, excesses now consistently decimal; conversion functions add clarity at boundary |
| **Factor regression** | Zero-fill outside tested dates; n = total rows including fill | Intersection-only; separate `n_performance` and `n_regression` | Reconciles: continuous 2,194 vs 2,684 reported; fixed 2,100 vs 2,684; walk-forward 1,732 vs 2,684 |
| **Portfolio construction** | `entry_n=20`, `max_positions=20` defaults; `entry_n` caps new purchases; W20/W30 identical | `entry_n` = genuine rank threshold; `max_positions` configurable; `mode` = continuous/fixed; distinct W10/W20/W30 behavior | W10, W20, W30 now produce distinct trade counts, position sizes, and returns; previously identical results diverge |
| **Donchian scale** | Close-based: -0.5..+0.5; HL-based: 0..1; inconsistent | Both close and HL use 0-1 scale; explicit threshold translation | All Donchian thresholds (top-10, exit-rank-40/60) now consistently on 0-1 scale; score/rank derivable from either variant |
| **Execution semantics** | Same-day close for cost; `entry_unbuyable` filtered at selection (look-ahead) | t-close signals; t+1 open execution; `entry_unbuyable` only at execution feasibility | Removes double-cost drag reporting; realistic turnover; no silent removal of losers |
| **Cost accounting** | Round-trip cost paired with two-way turnover (double counting) | One-way cost from V1 `costs.py`; actual one-way turnover charged | V2 actual drag was ~2.47%/year, not 4.8% (was double-counted); fixed cohorts now report realistic cost drag |
| **Walk-forward** | Nested blocks with overlapping labels; selection used forward information | Chronological expanding windows with purge; diagnostic only, all data development | Pooled selected-candidate excess t = −1.88 (vs V3's optimistic figures); factor alpha t = −2.96 |
| **Tax accounting** | Winner-only CGT; overstates tax relative to loss set-off | Annual realised-gain set-off with CGT on net gain; pre-tax and post-tax separate | CGT now uses loss set-off as actual retail accounts do; winner-only haircut removed |

## Report-Level Changes

### V2_AUDIT.md
- **V2**: Published OOS t = 0.598; daily max DD ~31% (cohort-end); cost drag double-counted; CAGR annualised over traded sub-period only.
- **V3.1**: Floor-corrected OOS t = −0.328; daily MTM max DD ~45%; cost drag actual ~2.47%/year (not 4.8%); full-OOS-window CAGR ~27.5% vs published 37.5%.

### DONCHIAN_SIGNAL_RESEARCH.md
- **V2**: 252-day Donchian IC = 0.092, HAC t = 3.90; effect attributed to Donchian specifically.
- **V3.1**: All slow-trend signals (Donchian 126/189/252, dist_hi_252, trend_r2_252, eff_252, vol_20, resid_mom_60/252, rel_sec_60, sec_rel_252, vol_z_20, adv20_rs_m, wick_tail_10) tested; Donchian is one of several significant signals within a broader slow-trend/quality complex. 252-day Donchian IC = 0.0920 (HAC t = 3.896, BH q = 0.0015), but dist_hi_252 IC = 0.1086 (higher), vol_20 IC = −0.0952 (significant negative), resid_mom_252 IC = 0.0792.

### FACTOR_DECOMPOSITION.md
- **V2**: Individual factor contributions not separated from benchmark exposure.
- **V3.1**: Factor spreads (size, lowvol, momentum, donch, liquidity, dist_hi, resid_mom_252, inv_wick, inv_vol, liability) all reported gross and net of one-way costs; HAC t-statistics on each spread; factor redundancy checked via VIF.

### CONTINUOUS_PORTFOLIO_REPORT.md
- **V3**: All continuous candidates showed positive total returns but negative benchmark excess; factor alpha t from −5.6 to −3.5.
- **V3.1**: Every frozen candidate has zero or negative benchmark excess versus ADV-weighted eligible universe (+711% total / +27.2% annualised over identical dates). Every continuous candidate has negative factor alpha (t from −5.6 to −3.5). Lower turnover reduces cost drag but does not turn underperformance into outperformance.

### TURNOVER_OPTIMIZATION.md
- **V3**: 72 grid cells tested; lower turnover reduces cost drag.
- **V3.1**: 0 of 72 cells have positive benchmark excess; turnover reduction reduces cost but the signal remains cost-sensitive; the central trade-off (lower turnover → lower cost but also fewer trades) is confirmed but not remediated by the signal alone.

### PARAMETER_ROBUSTNESS.md
- **V3**: 27 cells across entry_n, exit_rank, rebalance frequency.
- **V3.1**: 0 of 27 parameter-surface cells have positive benchmark excess; the signal is robustly negative after costs, units, and timing corrections.

### SURVIVORSHIP_ANALYSIS.md
- **V3**: 4 of 538 symbols stop before 2026; 92 first bars in 2026; 516 still trading into 2026-Q4.
- **V3.1**: Confirmed survivorship: only 4 of 538 symbols delist before 2026; minimal impact on cross-sectional rankings; no surviving-sector distortion.

### WALK_FORWARD_REPORT_V3.md
- **V3**: Pooled selected-candidate excess t = positive (reported); factor alpha t separate.
- **V3.1**: Pooled selected-candidate excess t = −1.88; factor alpha t = −2.96; daily max DD ≈ −42%; all data labelled development; walk-forward diagnostic only.

### FINAL_ALPHA_REPORT_V3.md
- **V3**: "No deployable net alpha was demonstrated"; V2 verdict confirmed.
- **V3.1**: Same headline verdict, but with corrected diagnostics: the slow-trend effect is a real cross-sectional regularity in the development sample but does not clear the evidential bar for capital deployment after honest costs, daily marking, factor controls, turnover analysis and nested diagnostics.

### PAPER_TRADING_PROTOCOL.md
- **V3**: Single frozen candidate `CONT_W20_X40_WEEKLY`; paper trading proceeds even if walk-forward disqualifies.
- **V3.1**: Single frozen candidate `CONT_W30_X60_MONTHLY`; it is the least-negative factor-alpha continuous candidate in development data; nested walk-forward already disqualifies it (pooled excess t < 0 and factor alpha t < 0); paper trading proceeds as prospective falsification test, recorded as expected outcome.

## V3.1 Bug Audit Highlights

All 9 major V3 engine issue categories were confirmed as present and have been corrected in V3.1. The aggregate effect shifts every previously-published result toward more honest (typically negative or zero) alpha after proper benchmark timing, decimal-internal units, intersection-only factor regression, corrected portfolio construction, standardized Donchian definitions, realistic execution semantics, one-way cost accounting, proper walk-forward validation, and report consistency.

## Decision Point

**V3 original**: Mixed-positive results with some statistical significance before documented errors.

**V3.1 corrected**: No deployable net alpha demonstrated. The slow-trend effect is a real cross-sectional regularity but fades after honest implementation. One candidate (`CONT_W30_X60_MONTHLY`) is frozen for a 126-session prospective paper-trading falsification test — not a validated strategy, but a prospective falsification experiment.
