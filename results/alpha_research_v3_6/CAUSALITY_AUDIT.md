# V3.6 Phase A — Causality Audit

## Scope
Audited the predictive research path for `donch_pos_252` (60-session forward return) against the frozen V3.6 protocol (`results/alpha_research_v3_6/FROZEN_VALIDATION_PROTOCOL.md`, frozen commit `ee4978b51fd2b63e84176e0c9f334a7f05b4b6a4`).  
This phase covers only Phases 1-2 (causality + predictive validation). No calendar-month implementation, no portfolio replays, no optimization, no final economic classification.

## 1) Confirmed leakage (legacy path)

- `results/alpha_research_v3/run_signal_research.py` builds the signal universe with `L.eligible(panel, drop_unbuyable=True)`.
- `results/alpha_research_v3/v3lib.py` `eligible()` removes `entry_unbuyable` rows when `drop_unbuyable=True`.
- `entry_unbuyable` is a next-session/open-feasibility field (next-open/gap/lock information not observable at signal close t). Including it in the signal universe leaks t+1 execution information into predictive sample construction/ranking.

## 2) Corrected signal-universe rule

Corrected predictive universe (PIT at signal close t only):
- `eligible == True`
- `Raw Close >= 10.0` (frozen v3lib default)
- `adv20_rs_m >= 10.0` (frozen v3lib default)
- `extreme_move == False`
- **`entry_unbuyable` NOT used** for signal/ranking universe construction.

Execution-only rule preserved: next-open feasibility (`entry_unbuyable` / buyability/gap/lock checks) is applied only when orders execute at t+1 open (engine/reference execution path), not when forming the signal universe.

## 3) Failing-before / passing-after causality evidence

Evidence artifact (synthetic, generated via actual `v3lib.eligible`): `results/alpha_research_v3_6/causality_evidence.json`.

| Mutation (future/next-open info only) | Legacy universe (`drop_unbuyable=True`) | Corrected universe (PIT, no `entry_unbuyable`) |
|---|---|---|
| Flip `entry_unbuyable` at signal date t for AAA (represents next-session open/gap feasibility known after close t) | **CHANGED** (`AAA` absent before, present after) | **UNCHANGED** (`AAA` present before and after) |

Automated deterministic regression tests (actual production code paths): `tests/test_v36_causality.py`
- `test_legacy_universe_fails_future_next_open_mutation_corrected_passes` — **PASS**. Demonstrates legacy fails the relevant mutation; corrected passes.
- `test_future_mutations_do_not_change_earlier_intended_orders_or_allocations` — **PASS**. Mutates future prices/volume/eligibility/scores after t; positions/target allocations and intended orders on/before t remain identical in `results.alpha_research_v3_1.v31_engine.Backtester`.
- `test_execution_day_close_mutation_does_not_change_opening_fills` — **PASS**. Mutates execution-day close/high/low but keeps opens fixed; opening filled shares/symbols at t+1 open remain identical.

## 4) Additional audit checks (this phase)

- **Cross-sectional ranking:** `v3lib.rank_ic_series` ranks within date only using the supplied signal/return columns; no future fields used.
- **Rolling Donchian/ADV/volatility:** used as stored frozen panel fields (`donch_pos_252`, `adv20_rs_m`, etc.); no recomputation from future rows in this phase.
- **Adjusted prices:** forward returns recomputed explicitly from `adj_close` / `adj_open` (no look-forward in formula). Upstream corporate-action adjustment quality remains a data limitation.
- **Future-dependent exclusions:** `entry_unbuyable` removed from signal universe. `extreme_move` is retained as a same-bar eligibility flag (frozen); it is not next-open feasibility.
- **Forward-return construction:** explicit formulas
  - close-close 60-session: `adj_close[t+60] / adj_close[t] - 1` (percent reported as ×100)
  - execution-aligned diagnostic: `adj_open[t+61] / adj_open[t+1] - 1` (enter next open after signal, exit 60 sessions later at open)
  Missing forward outcomes are left missing (no imputation) and counted.
- **Missing observations/suspended securities:** missing forward outcomes excluded from IC observations; rates reported in `signal_comparison.csv` (~3.29-3.37%). Suspended/no-open execution handled by engine at execution time; predictive sample does not condition on future execution feasibility.
- **Benchmark/factor construction:** `v3lib.factor_spreads` uses `eligible & ~extreme_move` (no `entry_unbuyable`) — no next-open leakage found there.
- **Engine execution path:** `v31_engine` checks buyability at execution (`buy_ok` includes next-open/gap/stale/price/ADV guards) — execution-time feasibility, not signal-time leakage.

## 5) Remaining limitations

- Survivorship/listing-history bias may remain in the local panel source; not fully eliminable from current panel.
- Corporate-action/adjustment correctness depends on upstream adjusted-price source.
- Corrected predictive sample is PIT at signal time but still excludes unobservable/missing forward outcomes (delist/suspension/missing bars); this is reported, not imputed.
- This audit does not validate portfolio economic performance or calendar-month execution semantics (out of scope for V3.6-A).