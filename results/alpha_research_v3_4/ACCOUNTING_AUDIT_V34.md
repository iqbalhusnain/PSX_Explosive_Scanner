# V3.4 Accounting Audit

Generated from the executed V3.4 workspace on 2026-12-15.
Baseline: `6840f57ba39c306b7f54b62bd5633c839ff9eb2b`.

## Defects reproduced before correction

1. **Benchmark weight drift / turnover.** `simulate_weighted_book()` replaced
   drifted holdings with target weights each session. The deterministic
   synthetic reproduction expected session-3 overnight `~2.56097561%`,
   rebalance turnover `~4.87514863%` and ending NAV `1.05125` with zero costs.
2. **Suspensions / missing reopening returns.** A suspended name held through a
   `NaN/NaN` gap and reopening at `105` was recorded as `0.0` instead of `+5%`.
3. **Fixed-horizon rollover cash gaps.** One continuously eligible stock with
   `hold=2` produced `0,1,1,0,0,1,1,0` across eight sessions.

The pre-fix reproduction was run in a detached baseline worktree; the private
research Parquet was not used.

## Corrections retained

- Weighted-book accounting now carries executed **shares**, marks held shares at
  the last valid close during suspensions, and computes turnover from actual
  pre-trade drifted positions. Gross and net books are separate.
- Buy costs are funded from cash after net sale proceeds; `costs_enabled=False`
  removes all scheduled, spread and impact charges.
- Fixed-mode review adds `rollover_mode=legacy|replacement|netted`. `legacy`
  preserves original fixed-cohort semantics; the two new modes keep continuous
  exposure. Horizon exits are evaluated only on scheduled review boundaries.
- The same suspension/mark treatment is applied to benchmarks and the strategy
  book; factor spreads continue to use `simulate_weighted_book(normalise=False)`.

## Executed evidence

- 25 named scenarios x 4 cost/tax modes: **100/100 PASS**.
- Deterministic randomized scenarios: **500/500 PASS**,
  master seed `20261215`, failing seeds `[]`.
- Invariant/metamorphic checks A-F and suspension/rollover A-I matrices: PASS.
- Full suite: **188 passed, 0 failed, 4 skipped**.
- Real PSX data reconciliation: **NOT RUN** (no local private Parquet present).

See `RECONCILIATION_REPORT.md` and `regression_test_results.json` for machine-readable detail.
