# Frozen Validation Protocol (V3.6)

**Status:** FROZEN before V3.6 performance calculations. This document defines the validation protocol for the final decision round on the frozen Donchian strategy.

## 0. Scope and freeze

- Repository: `D:\github\PSX_Explosive_Scanner` (only this repo). Remote `origin=https://github.com/iqbalhusnain/PSX_Explosive_Scanner.git`, branch `main`.
- Baseline verified commit: `511bf05122a9fff397995d44071e08167f1973b4` (`v3.5.3: add 2018 window reconciliation aggregates`).
- Existing uncommitted V3.5 work preserved/integrated: `results/alpha_research_v3_5/CONT_W30_SPEC_TRACE_V35.md`, `results/alpha_research_v3_5/run_cont_w30_spec_compare.py`, `tests/test_v35_cont_w30_spec.py` (plus this V3.6 protocol commit).
- No new signals, no parameter optimization, no ML, no additional strategy variants for performance selection, no retrospective promotion of best-performing candidate, no frozen economic-threshold changes after viewing results, no live orders/capital deployment.
- Private datasets/security-level ledgers/credentials remain local (`.private_v351_tmp/` ignored by convention; not committed).

## 1. Frozen inputs (verified)

Private panel (local only): `.private_v351_tmp/v31_research_rebuilt.parquet`
- SHA256: `24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0` (verified)
- Rows: 954,566; symbols: 538; calendar sessions: 2,935; range 2015-01-01..2026-12-14; duplicate (date,symbol): 0.

Frozen source artifacts (read/preserved):
- `results/alpha_research_v3/configs/frozen_candidates.json` (frozen before nested WF; all 2015-2026 development data)
- `results/alpha_research_v3/configs/walkforward_v3.json` (start 2018-01-01, 5 outer / 3 inner, purge 5, min_train 250, objective inner_mean_excess_advw_bps, gate inner_excess_advw_t > 0, half_spread_bps 10)
- `results/alpha_research_v3/configs/paper_trading.json` (PRE-REGISTERED, NOT APPROVED FOR LIVE CAPITAL)
- `results/alpha_research_v3/PAPER_TRADING_PROTOCOL.md`
- `results/alpha_research_v3_1/V3_1_BUG_AUDIT.md`
- `results/alpha_research_v3_4/ACCOUNTING_AUDIT_V34.md` / V3.4 accounting assumptions (reference reconciler, tolerances)
- `results/alpha_research_v3_5/FREEZE_MANIFEST.md`, `V35_HISTORICAL_RECONCILIATION_RECORD.md`, `FINDINGS.md`, `CONT_W30_SPEC_TRACE_V35.md`

## 2. Primary decision candidate (frozen)

`CONT_W30_X60_MONTHLY` from frozen candidates/configs only. No other candidate may be promoted by performance.

Frozen research config (as mapped by v31 reconciler): entry_n=30, exit_rank=60, rebalance=monthly, min_hold=20, max_hold=999, buffer_days=3, partial_rebalance=1.0, vol_sizing=false, trend_exit_donch=0.0 (mapped to trend_exit=0.0, disabled), score_col=donch_pos_252.
Frozen paper protocol (text/config): monthly review on first liquid session of each calendar month; max half book replaced per review; trend_exit donch_pos_252 < 0.25; min hold 20 sessions before rank exit; no max hold; top 30 entry/exit below 60 for 3 consecutive signal sessions; next-session open execution; no hindsight substitution of failed entries; no trades on halted/locked securities; equal weight target 30 names; cash earns 0.

## 3. Execution/causality semantics (frozen)

- Signal at completed candle t uses only information observable by close t. `entry_unbuyable`/next-open feasibility is execution-only and MUST NOT be used for signal-universe construction.
- Orders intended from signal t execute at t+1 open only (no same-bar execution). Next-open fills may change when next-open information changes; execution-day close mutations must not change opening orders/fills.
- Locked/halted/non-positive/stale/gap-locked entries are not bought; failed entries are skipped, not replaced by next-ranked names (no hindsight substitution).
- Ranking uses eligible names with finite score; continuous entry set excludes held names; equal-weight 1/entry_n budgeted by NAV/cash and ADV cap; exits before entries at t+1 open.
- Existing V1 cost model and documented tax rules; 10 bps base one-way half-spread; 20/40 bps stress. Benchmarks: EW eligible universe and ADVW eligible universe (PIT), same cost convention documented per comparison.

## 4. Required implementation comparisons (predefined)

A. Original frozen research configuration (v31 mapping; 21-bar monthly cadence preserved for reproducibility).
B. Previously tested 21-session paper approximation.
C. Exact calendar-month paper protocol (new explicit calendar-month scheduling mode; primary decision candidate). B retained only for reproducibility/comparison.
All at 10/20/40 bps one-way half-spread, identical inputs, fresh 2018 start.

## 5. Causality/leakage audit (must pass before trusting results)

- Remove `entry_unbuyable` from predictive/signal universe construction; apply next-open feasibility only during execution.
- Verify rolling indicators/ranks/eligibility/ADV/volatility/sector/benchmark weights are causal (no future rows). Audit adjusted prices/corporate-action handling for historical leakage. Audit forward-return construction including missing/suspended/delisted outcomes.
- Deterministic future-mutation tests: mutate future opens/closes/volume/locks/missing bars/eligibility fields after t and assert signal values/ranks/candidate universe/intended orders/target allocations at <=t unchanged; opening orders/quantities/fills unchanged when only execution-day close changes.
- Document remaining survivorship/data limitations.

## 6. Predictive evaluation (frozen)

- Original signal: `donch_pos_252`. Original target: 60-session forward return. Min 40 eligible securities per cross-section. HAC inference with 60 lags.
- Reproduce legacy calculation for comparison and independently calculate corrected point-in-time version. Also report clearly labelled execution-aligned diagnostic (next-open entry, documented 60-session holding convention) — diagnostic only.
- Report both: n eligible securities/dates, mean/median rank IC, HAC SE, HAC t, p, 95% CI, % positive IC dates, effective sample size, annual IC, IC by outer WF fold, top-minus-bottom quantile spread, quantile monotonicity.
- Time-series block bootstrap accounting for overlapping forward returns; block length/seed/replications frozen before examining results: `block=60` sessions, `seed=20261217`, `replications=5000`.
- Do not condition corrected predictive sample on future execution feasibility. Identify unobservable forward outcomes and assess impact.

## 7. Statistical / accounting validation

- Independent shares-and-cash reference reconciliation for all 9 runs (A/B/C x 10/20/40 bps). Tolerances: `atol=1e-10`, `rtol=1e-9`. Identical dates/trade identities/rejection identities/quantities/holdings/accounting records required; mismatch invalidates affected economic result.
- Reproduce earlier research baseline first: 2,195 observations, EW excess ~ -0.13853 bps/day, ADVW excess ~ +0.17542 bps/day. Reproduce paper approximation: EW ~ -0.78763 bps/day, ADVW ~ -0.47369 bps/day. Explain material differences.
- Benchmarks/costs: report gross and net benchmark performance separately; comparable-cost framework (same spread to strategy and benchmark) is primary; fixed-10bps-benchmark diagnostic is secondary.

## 8. Nested walk-forward (frozen primary reproduction)

- Original config: start 2018-01-01, 5 outer / 3 inner chronological blocks, min train 250 sessions, purge 5 sessions, original frozen candidate set, objective inner_mean_excess_advw_bps, selection gate inner_excess_advw_t > 0, base half-spread 10 bps.
- Original protocol is primary reproduction. Separately audit purge adequacy (5 sessions vs 60-session label / portfolio horizon) and provide separately labelled leakage-controlled diagnostic where needed.
- Fold 1 (insufficient training) must be recorded; no forced winner where gate fails.
- Additionally evaluate exact fixed paper candidate C on every available outer test interval independently of model selection at 10/20/40 bps (diagnostic; not selected by performance). Historical folds labelled development-data diagnostics.

## 9. Final research decision policy (frozen before running; additional to original protocol)

These are conservative research-screening requirements for this assignment and are **separate** from previously registered prospective go-live requirements.

RECOMMEND PROCEEDING TO PAPER TRADING only if exact calendar-month candidate C satisfies ALL:
1. Corrected predictive IC > 0 with HAC t > 2 and positive lower 95% confidence bound.
2. Base-cost (10 bps) mean daily net excess > 0 against both EW and ADVW benchmarks.
3. Base-cost ADVW excess has HAC t > 2 and positive lower 95% block-bootstrap confidence bound.
4. Factor-adjusted alpha > 0 with t > 2.
5. ADVW net excess remains positive at 20 bps.
6. Positive ADVW excess occurs in a majority of evaluable outer test folds.
7. Base-cost maximum drawdown < 20% in magnitude.
8. All accounting and causality validation checks pass.

Decision mapping:
- Any economic/statistical requirement fails with valid evidence => `FINAL DECISION = ARCHIVE STRATEGY`.
- Material validation/data failure prevents evaluation => `FINAL DECISION = INDETERMINATE — BLOCKED`.
- Every requirement passes => `FINAL DECISION = PROCEED TO PAPER TRADING`, subject to explicit owner sign-off and verified prospective data feed. Recommendation does not authorize starting trial or placing live orders.

Classification (A-D): A predictive+credible economic edge; B predictive but frozen implementation lacks economically usable edge; C predictive unsupported after leakage correction; D material data/implementation/statistical limitations prevent reliable conclusion.

## 10. Deliverables / reproducibility

Required V3.6 outputs under `results/alpha_research_v3_6/`: protocol, causality audit, signal prediction report, calendar execution spec, accounting reconciliation, cost sensitivity report, nested walk-forward report, final research decision, CSV/manifest files listed by assignment, reproducible scripts and deterministic regression tests. Full repo pytest must pass; CI verified for exact final SHA.
