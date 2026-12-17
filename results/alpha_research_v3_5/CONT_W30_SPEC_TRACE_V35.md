# CONT_W30_X60_MONTHLY spec trace (V3.5)

## Frozen sources (cited)
- Research candidate (frozen): `results/alpha_research_v3/configs/frozen_candidates.json` -> `CONT_W30_X60_MONTHLY`
  - `entry_n=30, exit_rank=60, rebalance=monthly, min_hold=20, max_hold=999, buffer_days=3, partial_rebalance=1.0, vol_sizing=false, trend_exit_donch=0.0`
- Paper protocol config: `results/alpha_research_v3/configs/paper_trading.json`
  - candidate text names same frozen candidate; states `rebalance: "monthly on the first liquid session of each month; max half book replaced per review"` and `trend_exit: "donch_pos_252 < 0.25"`.
- Paper protocol narrative: `results/alpha_research_v3/PAPER_TRADING_PROTOCOL.md`
  - Entry top 30 at first liquid session of each month, filled at t+1 open.
  - Exit rank falls below 60 for 3 consecutive signal dates, or `donch_pos_252 < 0.25`, with no maximum hold; minimum hold 20 sessions before a rank exit. Fills at t+1 open.
  - Rebalance monthly; at most half the book may be replaced at any review; entries that fail the price lock are skipped, not replaced by the next-ranked name.
  - Sizing equal weight across target 30 names; no leverage; cash earns 0.

## Loader / engine mapping
- V3.1 reconciler mapping (`results/alpha_research_v3_5/run_historical_reconciliation.py:cfg_for_candidate`):
  - maps frozen `trend_exit_donch` -> `PortfolioConfig.trend_exit` (`float(c.get('trend_exit_donch', -1.0))`).
  - maps frozen `partial_rebalance` directly.
  - sets `score_col` default `donch_pos_252` (frozen candidate omits score_col).
- V3.1 engine (`results/alpha_research_v3_1/v31_engine.py`):
  - `trend_exit = np.isfinite(sc) and sc < cfg.trend_exit`; trend exit is evaluated every session (continuous mode) and is NOT gated by `min_hold` (`if held >= max_hold or trend or (buffered and held >= min_hold): exit`).
  - rank-buffer exit IS gated by `min_hold>=20` and requires `bad_rank>=buffer_days` (3).
  - monthly review is bar-count cadence (`_freq('monthly')==21`, `i % freq == 0`) on local calendar rows; this is not the same as "first liquid session of each calendar month".
  - on review, continuous entries: select eligible candidates with finite score, exclude held, sort by score desc, keep `rank <= entry_n`; `n_new = min(slots, cand.size)` then `if partial_rebalance < 1.0: cap = max(1, int(np.ceil(entry_n * partial_rebalance))); n_new = min(n_new, cap)`.
  - sizing is equal-weight by `1/entry_n` when `weighting=='equal'` (`w = full(len(intended_entry), 1.0/cfg.entry_n)`), budgeted by `min(w*nav_prev, cash)` and ADV cap; no substitution when buy blocked (`allow_substitution` default false).
  - exits execute before entries at t+1 open; locked/stale exits rejected and retried later.
- V3 original engine (`results/alpha_research_v3/portfolio_v3.py`) differences (material):
  - uses `trend_exit_donch` field name (same semantic).
  - defaults `max_positions=20` but frozen candidate gives `entry_n=30` and no `max_positions`; original `from_dict` keeps known keys so max_positions remained default 20. Position history confirms max 20 positions/day for CONT_W30_X60_MONTHLY. This means original V3 run was effectively capped at 20 positions while selecting from top-30 ranks and sizing by 1/max_positions.
  - partial rebalance cap used `ceil(max_positions * partial_rebalance)` (not entry_n).
  - review cadence also `i % freq == 0` with monthly=21 bars.

## Material ambiguity / decision
- Research-config replay (for V3.1 corrected engine) uses frozen JSON mapped by reconciler: `partial_rebalance=1.0`, `trend_exit=0.0` (disabled), `max_positions=entry_n=30`, score_col=`donch_pos_252`.
- Paper-protocol replay (same engine/cost/path) uses frozen fields except protocol overrides: `partial_rebalance=0.5` ("max half book replaced per review"), `trend_exit=0.25` (`donch_pos_252 < 0.25`). This is an explicit spec mapping, not a new strategy.
- Ambiguities left recorded (not silently resolved): "half book" denominator in text could mean half of target 30 / max positions / current holdings; V3.1 implementation cap is `ceil(entry_n*partial_rebalance)=15` names per review. Original V3 code would have meant `ceil(max_positions*partial_rebalance)=10` with its default max_positions=20. Also monthly review is bar-cadence, not calendar-month first-liquid-session. Both specs use next-open execution and no substitution on failed entry.

## Deterministic evidence
- `tests/test_v35_cont_w30_spec.py` proves on synthetic PIT-safe panel:
  - mapping difference (partial_rebalance/trend_exit) is explicit;
  - specs produce different trades/turnover and paper trend exit fires where research does not;
  - partial-rebalance cap reduces turnover vs full replacement under same review;
  - V3.1 reference shares+cash engine matches production for both specs.
