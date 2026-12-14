# Data Quality and Leakage Report

## 1. Dataset Description

- **Source**: V2 `daily_research.parquet` (read-only, 2015-01-01 to 2026-12-31)
- **Size**: 954,085 rows × 160 columns
- **Symbols**: 538 unique PSX equities
- **Date range**: Full calendar 2015-2026 (all data is development data; none is an untouched holdout)
- **Frequency**: Daily bars, session close pricing

## 2. Key Columns and Conventions

| Column | Description | Notes |
|--------|-------------|-------|
| `date` | Session date | `pd.to_datetime`; sorted per symbol |
| `symbol` | Ticker identifier | 538 unique values |
| `sector` | Industry sector | Used for sector-relative controls |
| `eligible` | Boolean: passes basic screens | Used for PIT universe formation |
| `extreme_move` | Boolean: extreme price jump flag | Filtered out in most specifications |
| `entry_unbuyable` | Boolean: next-open price > 1.075× prior close | **Critical**: uses NEXT session's open; **not** used at selection time (look-ahead bias). Used only in execution feasibility check. |
| `bar_no` | Bar count since first observation | Minimum 250 bars required for PIT eligibility |
| `Gap Sessions` | Number of missing sessions since last bar | `≤ 1` considered fresh bar; `≥ 2` treated as stale |
| `Raw Close` | Unadjusted closing price in RS | Price floor ≥ Rs 20 applied; used for cost calculation |
| `adj_close` | Adjusted close (total return) | Used for Donchian channels and MTM |
| `adj_open` | Adjusted open | Used for next-open execution fills |
| `adj_high`, `adj_low` | Adjusted high/low | Used for HL-based Donchian channels |
| `Volume` | Trading volume | Must be `> 0` for PIT eligibility |
| `adv20_rs_m` | 20-day rolling average ADV (Rs m) | Liquidity floor: ≥ Rs 25m |
| `ret1` | 1-session return in **percent** | V2 convention; V3.1 converts to decimal (`/100`) |
| `ret_20`, `ret_60`, `ret_252` | Multi-session returns in **percent** | Converted to decimal in V3.1 engine |
| `mom_5`, `mom_10`, `mom_20`, `mom_60`, `mom_120` | Momentum factors in **percent** | V3.1: decimal conversion |
| `vol_10`, `vol_20`, `vol_60` | Realised volatility in **percent** | V3.1: decimal conversion, used for inv-vol sizing |
| `wick_tail_10` | Wick-tail indicator | Sign-adjusted; V3.1: `inv_wick_10 = -wick_tail_10` |
| `dist_hi_252` | Distance from 52-week high | In percent; sign: +1 = near high, −1 = near low |
| `donch_pos_252` | 252-day Donchian position | V2: close-based, −0.5..+0.5 scale; V3.1: 0-1 scale |
| `donch_pos_126`, `donch_pos_189` | Shorter Donchian positions | V3.1: consistent 0-1 scale |
| `fwd_ret_1`, `fwd_ret_60`, etc. | Forward returns h sessions ahead | Used as forward-looking labels; selection must not use future labels |
| `resid_mom_60`, `resid_mom_252` | Residual momentum after beta_120 market projection | In percent; V3.1: decimal |
| `rel_sec_60`, `sec_rel_252` | Sector-relative strength | In percent; V3.1: decimal |
| `mom_20_ex5`, `mom_60_ex5` | Momentum excess over 5-session start | In percent |
| `beta_120` | Beta against 120-session regression | Used for resid_mom computation |
| `log_value` | Log of price value | Used for size factor |
| `amihud_20` | Amihud illiquidity measure | Used for liquidity factor |
| `trend_r2_252` | 252-day log-price R² on time | Trend strength factor |
| `eff_252` | 252-day trend efficiency | Absolute price change over 252 days divided by sum of daily absolute changes |
| `up_day_share_60`, `up_path_60` | UP/Day statistics | Market breadth controls |
| `dir_eff_20` | Directional efficiency 20 | Breadth control |
| `pv_corr_20` | Price-volume correlation 20 | Liquidity control |

## 3. Leakage Audits

### 3.1 Same-Day Return Weights (LOOK-AHEAD BIAS)
**Finding**: V3's `factor_spreads()` used same-day ADV weights and same-day factor rankings with same-day returns — weights and rankings formed at t are correlated with returns at t.

**Evidence**:
- `v3lib.py:471`: `out["market_ew"] = u.groupby("date")["ret1"].mean() * 100.0` — uses all eligible on the date.
- `v3lib.py:473-474`: ADV-weighted return uses weight × return sum within same date.
- `v3lib.py:482-485`: Factor spreads use contemporaneous ranks and mean returns within same date.

**Correction (V3.1)**: `build_benchmarks()` forms weights at t from PIT universe; returns realised at t+1 open. `build_factors()` ranks from PIT universe at t; returns at t+1. Both gross and net spreads returned.

### 3.2 Zero-Filling in Factor Regression (OBSERVATION COUNT INFLATION)
**Finding**: V3's `factor_regression()` filled strategy returns with zero outside tested dates and filled factor returns with zero, then used the total count (including filled zeros) as the regression observation count.

**Evidence**:
- `v3lib.py:492-493`: `y = pd.Series(returns).reindex(factors.index).fillna(0.0)` and `x = factors.reindex(y.index).fillna(0.0)`.
- `v3lib.py:495-496`: Returns `{"n": len(y)}` where `len(y)` includes filled rows.
- Original discrepancy: "Continuous portfolio: 2,194 actual returns versus 2,684 reported"; "Fixed portfolio: 2,100 actual returns versus 2,684 reported"; "Walk-forward: 1,732 actual returns versus 2,684 reported".

**Correction (V3.1)**: `factor_regression()` uses `idx = y.index.intersection(x.dropna(how="all").index)` — only actual observation dates. Returns separate `n_regression` and `n_performance` counts. `perf_stats()` similarly separates performance n from regression n.

### 3.3 `entry_unbuyable` at Selection Time (LOOK-AHEAD)
**Finding**: V3 filtered `entry_unbuyable` at selection time, but this column is derived from the NEXT session's open price — a look-ahead at the point of signal formation.

**Evidence**:
- `v3lib.py:435`: `u = u[~u["entry_unbuyable"].astype(bool)]` — extremes filtered at selection.
- Original finding: "Selection based on availability of future execution information to improve signal selection."

**Correction (V3.1)**: `pit_universe()` explicitly does NOT filter on `entry_unbuyable`: "Deliberately ignores entry_unbuyable: that column uses the NEXT session's open and therefore belongs to execution, not selection." `select_ok` in V3.1 backtester uses only t-close information: eligible, not extreme, min bars, price floor, min ADV, positive volume, stale gap check.

### 3.4 Double-Counted Transaction Costs
**Finding**: V3 paired round-trip cost with two-way turnover, doubling the annual cost drag.

**Evidence**: V2 audit found "doubled reported cost drag by pairing round-trip cost with two-way turnover (one-way legs)"; h=60 actual drag is about 2.47%/year, not 4.8%.

**Correction (V3.1)**: `one_way_cost()` uses V1 `costs.py` `charge_bps_side()` per leg; `cost_matrix()` charges actual one-way turnover in backtester; no more double-counting.

### 3.5 CGT Overstatement (WINNER-ONLY HAIRCUT vs LOSS SET-OFF)
**Finding**: V2 CGT overlay taxed winners only, overstating tax relative to annual realised-loss set-off that actual retail accounts use.

**Evidence**: V1 `costs.py` `cgt_mode` branches are identical; V2 audit found "V2 CGT overlay taxes winners only and overstates tax relative to annual realised-loss set-off".

**Correction (V3.1)**: `cgt()` function implements annual realised-gain set-off: tax on net realised gains after loss set-off across the book; pre-tax and post-tax results reported separately.

### 3.6 Cohort vs Floor-Corrected Statistics
**Finding**: V2 used cohort-based statistics (every h-th date) while the true out-of-sample window includes partial edge cohorts.

**Evidence**: V2 audit floor-correction removed 3 partial cohorts; mean ADV excess flipped from +130 bps (V2) to −67.8 bps; t flipped from +0.598 to −0.328.

**Correction (V3.1)**: `pit_universe()` and backtester use full calendar; floor-correction applied via proper cohort counting (floor vs ceiling distinction documented).

### 3.7 Daily MTM vs Cohort-End Drawdown
**Finding**: V2 reported cohort-end drawdown (~26-32%) while daily mark-to-material drawdown was materially worse (~45-54%).

**Evidence**: V2 audit found "daily MTM drawdown materially worse than cohort-end drawdown: about 45-54% versus 26-32%".

**Correction (V3.1)**: V3.1 backtester reports daily MTM drawdown as primary metric; cohort-end drawdown available as secondary diagnostic.

### 3.8 Survivorship Bias
**Finding**: Minimal — only 4 of 538 symbols stop before 2026; 92 first bars in 2026; 516 still trading into 2026-Q4.

**Evidence**: V2 audit counted survivorship; confirmed in V3.1.

**Correction (V3.1)**: Survivorship confirmed; no special correction needed beyond standard PIT universe formation.

## 4. Summary of Leakage Sources and Corrections

| # | Leakage Source | V3 Treatment | V3.1 Correction |
|---|---------------|--------------|-----------------|
| 1 | Same-day weights × returns | Used contemporaneously | Lagged to t+1 |
| 2 | Zero-filled regression | n = total rows incl. fill | Intersection-only; separate n counts |
| 3 | entry_unbuyable at selection | Filtered (look-ahead) | Excluded from PIT universe |
| 4 | Double-counted costs | Round-trip + two-way turnover | One-way cost, one-way turnover |
| 5 | CGT winner-only haircut | Overstates tax | Net gain set-off with loss carry-forward |
| 6 | Cohort vs full OOS window | Published overstates | Full-window CAGR; floor-corrected statistics |
| 7 | Daily MTM vs cohort-end DD | Cohort-end reported | Daily MTM as primary; cohort-end diagnostic |
| 8 | Survivorship bias | Counted, minimal impact | Confirmed minimal; no distortion |

## 5. Recommendations

1. All future research using this dataset must lag benchmark weights and factor memberships by one session (t → t+1).
2. All internal returns must use decimal representation (1% = 0.01 = 100 bps) with explicit conversion at the presentation boundary.
3. Factor regressions must use intersection-only samples with separate performance and regression observation counts.
4. `entry_unbuyable` must not be used to filter the selection universe; it belongs to the execution feasibility check.
5. Transaction costs must be charged on a one-leg basis using the V1 `costs.py` model; round-trip cost must not be paired with two-way turnover.
6. CGT must use annual realised-gain set-off with loss set-off; winner-only haircuts must not be applied.
7. All 2015-2026 data must be labelled "development data"; no period should be described as an untouched holdout.
8. Donchian indicators must use a consistent 0-1 scale across all window lengths, with explicit threshold translations.
