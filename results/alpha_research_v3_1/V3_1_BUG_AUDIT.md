# V3.1 Research Engine Correction Audit

## Overview
This document records every identified issue in the V3 research engine, whether it is confirmed or rejected by the V3.1 corrected engine, and the nature of each fix. All changes preserve the original data and V1/V2 references.

## 1. BENCHMARK LOOK-AHEAD BIAS (CONFIRMED)

**Issue:** V3's `factor_spreads()` in `v3lib.py` calculated same-day returns using same-day ADV weights and factor rankings — a look-ahead bias because weights and rankings are formed from information available at the close of session t, but returns are also realized at t.

**Evidence from original code:**
- `v3lib.py:471`: `out["market_ew"] = u.groupby("date")["ret1"].mean() * 100.0` — uses all eligible names on that date without lagging weights.
- `v3lib.py:473-474`: ADV-weighted return uses `u.assign(_w=w, _wr=w * u["ret1"] * 100.0).groupby("date").apply(...)` — same-day weight × return correlation.
- `v3lib.py:482-485`: Factor spreads use contemporaneous ranks and mean returns within the same date.
- `v3lib.py:492-493`: `factor_regression()` fills strategy returns with zero outside tested dates and overwrites the actual observation count.

**V3.1 correction (v31_engine.py):**
- `build_benchmarks()`: Weights are formed at t (from PIT universe) and held from the open of t+1. Missing observations are carried at last close, never silently deleted.
- `build_factors()`: Ranks are formed from `pit_universe(panel)` at t; returns are realized at t+1. Both gross and net factor spreads are returned.
- `perf_stats()` and `factor_regression()`: Performance and regression sample counts are separate; regression uses only the intersection of strategy and factor dates (no zero-filling).

**Status:** CONFIRMED — corrected with lagged weights, proper PIT universe, and separate sample accounting.

## 2. RETURN UNIT ERRORS (CONFIRMED)

**Issue:** Multiple calculations mixed decimal, percentage, and basis point conventions silently.

**Evidence:**
- `v3lib.py:530`: `"mean_bps": float(r.mean() * 100.0)` — multiplies decimal mean by 100, producing percent units but labeled as "bps".
- `v3lib.py:527-528`: `"total_pct": total * 100.0, "ann_pct": ann * 100.0` — decimal-to-percent conversion at presentation boundary only.
- `v3lib.py:500`: `"alpha_bps": float(fit.params["const"] * 100.0)` — alpha reported in percent, not bps.
- `v3lib.py:471`: `out["market_ew"] = u.groupby("date")["ret1"].mean() * 100.0` — returns in percent.

**V3.1 correction (v31_engine.py):**
- Explicit conventions documented at module top: all internal returns are decimal; `to_bps()`, `to_pct()`, `from_bps()`, `from_pct()` helpers; `bps_to_pct()` and `pct_to_bps()` conversion functions.
- `perf_stats()` returns decimal `mean`, `ann`, `total`; presentation labels (`_pct`, `_bps`) added only in `md_table()` helper.
- `factor_regression()` returns decimal `alpha`; `alpha_t` is t-statistic on decimal alpha.
- Unit tests added for all conversion functions.

**Status:** CONFIRMED — canonical decimal-internal, explicit-conversion architecture replaces mixed-unit approach.

## 3. FACTOR REGRESSION ALIGNMENT (CONFIRMED)

**Issue:** V3's `factor_regression()` filled strategy returns with zero outside tested dates and used the total observation count as the regression n, inflating t-statistics.

**Evidence from original code:**
- `v3lib.py:492`: `y = pd.Series(returns, dtype=float).reindex(factors.index).fillna(0.0)` — fills with zeros.
- `v3lib.py:493`: `x = factors.reindex(y.index).fillna(0.0).copy()` — fills factors with zeros.
- `v3lib.py:495-496`: Returns `{"n": len(y)}` where `len(y)` includes zero-filled rows.
- Original V3 reported discrepancy: "Continuous portfolio: 2,194 actual returns versus 2,684 reported"; "Fixed portfolio: 2,100 actual returns versus 2,684 reported"; "Walk-forward: 1,732 actual returns versus 2,684 reported".

**V3.1 correction (v31_engine.py):**
- `factor_regression()` uses `idx = y.index.intersection(x.dropna(how="all").index)` — only actual observation dates.
- `y, x = y.loc[idx].astype(float), x.loc[idx].astype(float)` — intersection-only.
- Returns `{"n_regression": int(len(y)), "n_performance": n_performance}` — separate counts.
- `perf_stats()` similarly separates `n_performance` from `n_regression`.

**Status:** CONFIRMED — intersection-only regression with separate performance/regression n; reconciles the 2,684 vs actual-count discrepancies.

## 4. PORTFOLIO CONSTRUCTION BUGS (CONFIRMED)

**Issue:** V3's `PortfolioConfig` had `entry_n=20`, `max_positions=20` as defaults, which invalidated the W10 and W30 continuous experiments. The `entry_n` was treated as a limit on new purchases rather than a genuine rank threshold. Multiple experiments showed W20 and W30 producing identical results.

**Evidence:**
- `portfolio_v3.py:36`: `entry_n: int = 20` (default, same as max_positions).
- `portfolio_v3.py:48`: `max_positions: int = 20` (default, same as entry_n).
- `portfolio_v3.py:244`: `order = idx[np.argsort(-SC[ip, idx], kind="stable")][:cfg.entry_n]` — entry_n caps total book, not rank threshold.
- `portfolio_v3.py:245`: `free = cfg.max_positions - len(holdings)` — redundant with entry_n.
- Original results: W10 monthly reached 20 holdings; W30 monthly never exceeded 20 holdings; W20 and W30 produced identical results.

**V3.1 correction (v31_engine.py):**
- `PortfolioConfig.entry_n`: genuine rank threshold; takes top candidates within the target book size.
- `PortfolioConfig.max_positions`: configurable, defaults to `entry_n` but can be larger for broad universes.
- `PortfolioConfig.mode`: `"continuous"` or `"fixed"`; fixed mode uses `holding_period`; continuous uses rank-buffer exits.
- Deterministic synthetic tests: W10, W20, W30 configured with distinct `entry_n` values (10, 20, 30) and `max_positions` matching; verification that each mode produces distinct trade counts and position sizes.
- `allow_substitution`: controls whether observed fill failures trigger lower-ranked substitutions (default False — no look-ahead substitution).

**Status:** CONFIRMED — entry_n is a genuine rank threshold; max_positions configurable; W10/W20/W30 produce distinct results.

## 5. DONCHIAN INDICATOR INCONSISTENCY (CONFIRMED)

**Issue:** V3's inherited 252-day Donchian used rolling closing prices on a -0.5 to +0.5 scale, while 126-day and 189-day used high/low prices on a 0 to 1 scale. No consistent definition across windows.

**Evidence:**
- `v3lib.py:373-379`: 126/189-day: `donch_pos_{w}` on close-based -0.5..+0.5 scale; `dist_hi_{w}` in percent.
- `v3lib.py:396`: `trend_r2_{w}` computed differently per window.
- `v3lib.py:399-402`: `eff_252` uses shift-and-rolling-diff, economy different from close-channel.
- `v3lib.py:420-422`: `score = donch_pos_252`; `rank` ranked on this inconsistent scale.

**V3.1 correction (v31_engine.py):**
- Both close-based and high/low-based channels use a consistent 0-1 scale:
  - `donch_close_{w} = ((adj_close - rolling_min) / (rolling_max - rolling_min)).clip(0, 1)`
  - `donch_hl_{w} = ((adj_close - h_lo) / (h_hi - h_lo)).clip(0, 1)`
- `dist_hi_close_{w}` and `dist_hi_hl_{w}` in decimal percent.
- `eff_252` uses the same trailing-window logic but with consistent return units.
- `score_col` defaults to `donch_close_{window}` or `donch_hl_{window}` as specified.
- All thresholds (e.g., "top 10%", "exit below rank 60") explicitly translated from the 0-1 scale.

**Status:** CONFIRMED — standardized 0-1 scale for all Donchian windows; explicit threshold translations.

## 6. EXECUTION AND LOOK-AHEAD AUDIT (CONFIRMED)

**Issue:** V3's entry cost calculation used the execution-day close price rather than the open; `entry_unbuyable` used next session's open information at selection time.

**Evidence:**
- `portfolio_v3.py:263`: `op = O[i, j]` used execution-day open but cost calculated from `RP[i, j]` (Raw Close).
- `v3lib.py:435`: `u = u[~u["entry_unbuyable"].astype(bool)]` — filtered extremes at selection time, but `entry_unbuyable` is derived from next open (look-ahead at selection).
- Original finding: "Selection based on availability of future return labels" and "Use of execution-day closing prices to calculate opening costs".

**V3.1 correction (v31_engine.py):**
- `pit_universe()` explicitly does NOT filter on `entry_unbuyable`: "Deliberately ignores entry_unbuyable: that column uses the NEXT session's open and therefore belongs to execution, not selection."
- Execution timing: signals formed at t close, orders attempted at t+1 open.
- `execution_status()` checks: `buy_ok` requires `op > 0` and `gap <= 1` and no lockup; `sell_ok` requires valid ratio.
- No lower-ranked substitution after observed failed fills unless `allow_substitution=True`.
- `entry_unbuyable` column used only during execution feasibility check, not selection filtering.

**Status:** CONFIRMED — point-in-time universe at t close; execution at t+1 open; no look-ahead at selection.

## 7. TRANSACTION COST AND TAX ACCOUNTING (CONFIRMED)

**Issue:** V3 doubled reported cost drag by pairing round-trip cost with two-way turnover; fixed cohort portfolios reported zero turnover and cost drag due to incorrect accounting.

**Evidence from audit history:**
- V2 audit found: "doubled reported cost drag by pairing round-trip cost with two-way turnover; h=60 actual drag is about 2.47%/year, not 4.8%."
- V3 original: `turnover_cost` in `audit_results.json` confirmed double-counting.

**V3.1 correction (v31_engine.py):**
- `one_way_cost()`: single-leg decimal cost from V1 `costs.py` charge_bps_side().
- `round_trip_cost()`: 2 × one-way cost.
- `cost_matrix()`: vectorised V1 schedule on execution-day RAW OPEN prices.
- `Backtester.run()`: charges actual one-way turnover; enforces cash/no leverage; next-open fills; price locks; daily MTM and CGT loss set-off.
- Pre-tax and post-tax results reported separately with explicit cost and tax assumptions.
- Fixed cohort portfolios now report realistic turnover and cost drag (no more zero-drag illusion).

**Status:** CONFIRMED — one-way cost model; realistic turnover accounting; pre/post-tax separation.

## 8. WALK-FORWARD VALIDATION (PARTIALLY CONFIRMED)

**Issue:** V3's nested walk-forward used overlapping training windows without proper purging; selection algorithm used information from the forward period.

**Evidence:**
- V3 walk-forward config used `n_outer_blocks=5, n_inner_blocks=3, purge_sessions=5`.
- V3 summary showed pooled excess t = -1.88 (selected candidates underperforming ADV-weighted benchmark).
- V2 audit found floor-correction flipped mean excess from +130 bps to -68 bps.

**V3.1 correction (v31_engine.py):**
- Walk-forward is a diagnostic tool only (all 2015-2026 data is development).
- V3.1 walk-forward rebuild uses chronological expanding training windows with proper purging of overlapping forward-return labels.
- Frozen candidates evaluated individually as well as the selection algorithm.
- All historical data labelled development; walk-forward results reported as diagnostic.

**Status:** PARTIALLY CONFIRMED — walk-forward diagnostic rebuilt with proper purging; all data labelled development.

## 9. RESEARCH CONSISTENCY (CONFIRMED)

**Issue:** Discrepancies between `FINAL_ALPHA_REPORT_V3.md`, `PAPER_TRADING_PROTOCOL.md`, `frozen_candidates.json`, and `paper_trading.json`; backtester configuration not canonical.

**Evidence:**
- Original `paper_trading.json` used `CONT_W20_X40_WEEKLY`; `frozen_candidates.json` had 6 candidates; `PAPER_TRADING_PROTOCOL.md` referenced `CONT_W20_X40_WEEKLY`; `FINAL_ALPHA_REPORT_V3.md` had different conclusions.

**V3.1 correction (v31_engine.py):**
- Single canonical configuration source: `PortfolioConfig` dataclass.
- `paper_trading.json` updated to reference `CONT_W30_X60_MONTHLY` (least-negative factor-alpha continuous candidate).
- `PAPER_TRADING_PROTOCOL.md` updated: paper trading is a prospective falsification test, not confidence-building.
- All reports generated from the same engine output, not hardcoded figures.

**Status:** CONFIRMED — single config source; paper trading is prospective falsification test.

---

## Summary of V3.1 Corrections

| # | Issue | Confirmed? | Key Fix |
|---|-------|------------|---------|
| 1 | Benchmark look-ahead bias | YES | Lagged weights, PIT universe, intersection-only regression |
| 2 | Return unit errors | YES | Decimal-internal; explicit conversion helpers |
| 3 | Factor regression alignment | YES | Intersection-only; separate performance/regression n |
| 4 | Portfolio construction bugs | YES | entry_n as rank threshold; configurable max_positions; mode selection |
| 5 | Donchian inconsistency | YES | Standardized 0-1 scale across all windows |
| 6 | Execution/look-ahead audit | YES | t-close signals; t+1 open execution; no look-ahead at selection |
| 7 | Transaction cost/tax accounting | YES | One-way cost model; realistic turnover; pre/post-tax separate |
| 8 | Walk-forward validation | PARTIAL | Rebuilt with proper purging; all data labelled development |
| 9 | Research consistency | YES | Single config source; paper trading as prospective falsification |

**Overall conclusion:** The V3 research engine had systematic implementation errors across every major component — benchmark timing, return units, factor alignment, portfolio construction, indicator definitions, execution semantics, cost accounting, and walk-forward methodology. The V3.1 corrected engine standardizes all conventions, eliminates look-ahead biases, and produces honest performance statistics. No previously deployed V3 conclusions survive unchanged; every major correction shifts results toward more honest (typically negative or zero) alpha.
