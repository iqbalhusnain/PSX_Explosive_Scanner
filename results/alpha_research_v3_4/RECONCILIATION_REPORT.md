# V3.4 Reconciliation Report

Independent reference: `tests/reference_shares_cash.py` (explicit share+cash
loops; no production accounting, benchmark, rebalance, return, tax, sizing or
execution-feasibility functions). Cost rates are recomputed from the documented
PSX schedule in `results/alpha_research_v3_1/costs.py`.

## Named scenarios

25 deterministic scenarios were compared in four cost/tax modes:
`nocost_notax`, `cost_notax`, `nocost_tax`, `cost_tax`.

| Mode | Comparisons | PASS | Max abs diff |
|---|---:|---:|---:|
| nocost_notax | 25 | 25 | 1.332e-15 |
| cost_notax | 25 | 25 | 8.882e-16 |
| nocost_tax | 25 | 25 | 1.332e-15 |
| cost_tax | 25 | 25 | 8.882e-16 |

Production and reference were compared on daily NAV, returns, cash, quantities,
weights, gross traded notional, costs, realized P&L, tax balances, turnover,
exposure, and exact trade/rejection dates, symbols, directions and decisions.
All comparisons used absolute tolerance `1e-10` and relative tolerance `1e-09`.

## Randomized validation

- Master seed `20261215`; `500` scenarios executed.
- PASS: `500`; FAIL: `0`.
- Failing seeds: `[]`.
- Maximum absolute reconciliation difference: `1.041e-17`.

## Properties

- Invariants A-F: zero-target, uniform price scaling, flat prices, cost master
  switch, suspended no-trade/full-reopen move, and rollover exposure.
- Suspension cases A-I and rollover cases A-I are explicit deterministic tests.

## Real-data reconciliation

**NOT RUN.** No private PSX Parquet was present in the workspace
(`results/alpha_research_v2/daily_research.parquet` missing; no `*.parquet`
files found). No private data or substituted dataset was used or committed.

## Commands

- `python -m pytest --collect-only -q` -> 192 tests collected in 5.74s
- `python -m pytest -v` -> ========== 188 passed, 4 skipped, 1272 warnings in 108.76s (0:01:48) ==========
