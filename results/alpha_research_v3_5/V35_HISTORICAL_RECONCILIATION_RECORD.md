# V3.5 Historical Reconciliation Record (privacy-safe aggregate)

## Scope
- Repository/worktree: `D:\github\PSX_Explosive_Scanner` (no `D:\github\Q_Trading` changes).
- Validation baseline before this closeout commit: `3049d44a6ee4823e28d64225ee7dc84152192a68` (`main` = `origin/main`).
- No private datasets, credentials, machine-specific paths, raw bars, holdings, or security-level trade ledgers committed.
- Local private artifacts remained under `.private_v351_tmp/` (untracked, local only).

## Local reference-benchmark fix (this closeout)
- Preserved original failing case: `results/alpha_research_v3_5/failing_benchmark_pit_universe_v352.json` (real-data benchmark mismatch before fix).
- Fix: `results/alpha_research_v3_5/run_historical_reconciliation.py` `build_reference_benchmarks()` now applies the same point-in-time eligibility rules as production (`v31_engine.pit_from_matrices`): `Raw Close` present, `Raw Close >= min_price`, `adv20_rs_m >= min_adv_m`, `bar_no >= min_bars`, `Gap Sessions <= STALE_GAP` (missing treated as 99 for exclusion), `eligible==True`, `extreme_move==False`, `Volume > 0`, and finite `adj_close`. ADVW normalization uses float64 promotion before division (matching production `_normalised`) to avoid float32 drift.
- Independence preserved: reference benchmark is still computed by the independent reference path (`run_reference_long_only` / reference weighted-book) with its own universe construction; it does **not** call production `build_benchmarks()` for compared series.
- Regression: `tests/test_v35_runner.py::test_reference_benchmarks_match_production_pit_universe` asserts reference PIT universe equals production PIT universe and EW/ADVW benchmark comparisons pass when production-only PIT filters are active.

## Inputs (local private, not committed)
- Raw per-symbol bars source: local PSX adjusted parquet store (555 symbol files; schema observed: Date, Open, High, Low, Close, Adj Close, Volume, Adj Factor, Raw Open/High/Low/Close, Raw Volume, Gap Sessions).
- Sector map: local `sym_sector.json` (574 symbols).
- Frozen candidates: `results/alpha_research_v3/configs/frozen_candidates.json`.
- Reconciliation engine: `results/alpha_research_v3_1/v31_engine.py` (unchanged).

## Exact rebuild procedure (local temp copies; originals unchanged)
1. Copied repo builders to a temp build dir: `results/alpha_research_v2/build_daily.py`, `build_features.py`, `v2lib.py`, `results/alpha_research_v3/v3lib.py`, `results/alpha_research_v3/build_v3_dataset.py`, and `results/alpha_research_v3_1/costs.py` (for v2lib import).
2. Applied sanitized path substitutions only (see `TEMP_BUILDER_PATCH_SANITIZED.diff`): local raw-bar dir, local sector JSON, temp V1/V2 dir placeholders. No builder logic changes.
3. Ran `python build_daily.py` (raw parquets -> `daily_panel.parquet`, `daily_quality.*`).
4. Ran `python build_features.py` (`daily_panel.parquet` -> `daily_research.parquet`).
5. Ran V3.1 feature enrichment in Python (`results.alpha_research_v3_1.v31_engine.add_features`) over rebuilt `daily_research.parquet` to produce a V3.1-compatible panel with required matrix columns (`v31_research_rebuilt.parquet`). Needed because V2 `build_features.py` does not emit V3.1 matrix columns such as `donch_close_252` / control fields expected by the frozen V3.1 engine.
6. Ran preflight fingerprint/coverage/PIT checks, then V3.5.1 reconciliation CLI.

## Panel fingerprint / coverage (privacy-safe)
- Rebuilt panel SHA256 (full): `24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0`
- Rows/symbols/date range: 954,566 rows / 538 symbols / 2015-01-01 to 2026-12-14
- Calendar sessions: 2,935; duplicate (date,symbol): 0
- Start index 250 => start_date 2016-01-07
- Required/frozen field non-null coverage: date/symbol/Raw Close/adj_close/adj_open/Volume/Gap Sessions/eligible/bar_no/sector/breadth_200 = 954,566; extreme_move/entry_unbuyable = 954,028; adv20_rs_m = 944,496; vol_20 = 943,976; donch_pos_252/donch_close_252 = 835,501; resid_mom_252 = 809,124; sec_rel_252 = 835,056; inv_vol_20 = 943,976; inv_wick_10 = 949,730.
- PIT checks: signal fields from same completed bar = true; execution uses next-session open = true; candidate-eligible signal rows from start with valid next open = 163,845 / 164,106 = 99.8410%; recomputed trailing `donch_close_252` max abs diff = 0.0.

## Why 555 source files -> 538 panel symbols
- Source symbol parquet files: 555. Built panel symbols: 538 (17 excluded).
- Excluded by raw rebuild logic (`build_daily.py`: requires >=250 rows/bars after date parse/dedup/drop-null OHLC/Close/Volume): 17 files had <250 rows (all observed as 1–2 rows; ETF/instrument placeholders and P0* instrument stubs). 0 had >=250 rows but were excluded for other reasons.

## Reconciliation command / tolerances
- Command: `python -m results.alpha_research_v3_5.run_historical_reconciliation --panel <local_private_v31_research_rebuilt.parquet> --candidates results/alpha_research_v3/configs/frozen_candidates.json --out <local_private_out_dir> --start-index 250`
- Tolerances (fixed): `atol=1e-10`, `rtol=1e-9`.
- Fixed-cohort BASE_FIXED60 reported for both `replacement` and `netted` rollover (no performance choice).

## Reconciliation results (real private data)
- First run (before fix): EXIT 4 / STATUS MISMATCH. Earliest mismatch: `benchmark.ew 2022-11-11 field=cost prod=0.00044103970316110346 ref=0.00043001371058207623 abs_diff=1.1025992579027227e-05` (preserved in `failing_benchmark_pit_universe_v352.json`).
- Final run (after fix): EXIT 0 / STATUS PASS / first_mismatch=null.

### Benchmark reconciliation
| benchmark | sessions compared | pass | max abs gross | max abs net | max abs turnover | max abs cost | max abs cum_nav_net |
|---|---:|:---:|---:|---:|---:|---:|---:|
| EW | 2685 | PASS | 1.776e-15 | 1.887e-15 | 1.998e-15 | 4.201e-18 | 3.668e-13 |
| ADVW | 2685 | PASS | 1.332e-15 | 1.332e-15 | 7.772e-16 | 2.602e-18 | 3.162e-13 |

### Frozen candidate reconciliation (production vs independent reference)
| candidate | rollover | pass | sessions | trades prod/ref | rejections prod/ref | positions prod | max abs strategy err |
|---|---|:---:|---:|---:|---:|---:|---:|
| BASE_FIXED60_N10 | replacement | PASS | 2684 | 419/419 | 21/21 | 26295 | 7.105e-15 |
| BASE_FIXED60_N10 | netted | PASS | 2684 | 268/268 | 26/26 | 26010 | 7.105e-15 |
| BASE_FIXED60_N20 | replacement | PASS | 2684 | 848/848 | 23/23 | 52545 | 7.105e-15 |
| BASE_FIXED60_N20 | netted | PASS | 2684 | 411/411 | 75/75 | 49440 | 7.105e-15 |
| CONT_W20_X40_WEEKLY | n/a | PASS | 2684 | 2043/2043 | 593/593 | 47528 | 2.842e-14 |
| CONT_W10_X40_MONTHLY | n/a | PASS | 2684 | 564/564 | 615/615 | 19470 | 7.105e-15 |
| CONT_W20_X60_BIWEEKLY_VOL | n/a | PASS | 2684 | 501/501 | 1707/1707 | 31227 | 3.553e-15 |
| CONT_W30_X60_MONTHLY | n/a | PASS | 2684 | 1389/1389 | 726/726 | 55124 | 7.105e-15 |

## Excess-return verification (daily series)
- Benchmarks named: **EW net-of-cost** and **ADVW net-of-cost** (production `v31_engine.build_benchmarks` / reconciled independent reference; same PIT universe/cost params: min_price=20, min_adv_m=25, min_bars=250, half_spread_bps=10, impact_bps=0, costs_enabled=true).
- Daily series columns used (strategy equity CSV): `ret` = net daily return (decimal), `cost` and `equity` used to reconstruct gross daily return as `gross_ret_t = ret_t + cost_t / equity_{t-1}`; `after_tax_ret` = after-tax daily return. Benchmark daily series: `bmk['ew']['net']`, `bmk['advw']['net']`.
- Formula (decimal return units): `excess_t = strategy_net_return_t - benchmark_net_return_t` for the same date `t`.
- Units: returns/excess in decimal (0.01 = +1%); basis points: `excess_bps_t = excess_t * 10000` (1 bp = 0.0001 decimal = 0.01%).

### Worked example (from daily series)
- Candidate: `CONT_W20_X40_WEEKLY` (reconciled PASS). Date: `2016-01-08` (first common strategy/benchmark comparison date).
- `strategy_net_return_t` (`equity.ret`) = `0.0`
- `benchmark_ew_net_return_t` (EW net-of-cost) = `-0.008978646253632983`
- `excess_t = 0.0 - (-0.008978646253632983) = 0.008978646253632983` (decimal)
- `excess_bps_t = 0.008978646253632983 * 10000 = 89.78646253632982 bps`

### Alignment (why 2,684 vs 2,685)
- Benchmark net series covers calendar return dates 2015-01-02..2026-12-14 (2,934 rows total). Windowed to `start_index=250` / `start_date=2016-01-07`: **2,685 rows** (2016-01-07..2026-12-14), first = 2016-01-07.
- Strategy equity/return series starts at 2016-01-08 and ends 2026-12-14: **2,684 rows**. Strategy has no 2016-01-07 return row because the first executed/marked strategy return is recorded on 2016-01-08 (start-date is the evaluation boundary; benchmark includes that date’s return, strategy return series begins on the next marked date).
- Exact alignment assertion for reported comparisons: intersection = 2,684 dates; strategy-only = 0; benchmark-only = 1 date = **2016-01-07** (`benchmark_ew_net` on 2016-01-07 = 0.0 in this run). All excess/benchmark comparisons below use the identical 2,684 strategy dates.

## Aggregate frozen-candidate comparison (real rebuilt panel)
- Cumulative totals over 2016-01-08..2026-12-14 (2,684 strategy return observations), decimal units unless labeled bps.
- `gross_total = Π(1 + gross_ret_t) - 1`, where `gross_ret_t = net_ret_t + cost_t/equity_{t-1}`; `net_total = Π(1 + net_ret_t) - 1`; `after_tax_total = Π(1 + after_tax_ret_t) - 1`.
- `Total return excess` is cumulative total-return difference (decimal), not annualized. `Mean daily excess` is arithmetic mean of daily (`strategy_net_return_t - benchmark_net_return_t`) over the same 2,684 dates, in **bps/day**.
- Source (aggregate): `v35_frozen_candidate_aggregate_comparison.csv`.

| candidate | rollover | gross total (cum) | net total (cum) | after-tax total (cum) | EW net bench total (cum) | ADVW net bench total (cum) | excess vs EW total (cum) | excess vs ADVW total (cum) | mean daily excess vs EW (bps/day) | mean daily excess vs ADVW (bps/day) | max DD net | turnover one-way total (x) | cost total | tax total |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BASE_FIXED60_N10 | replacement | 7.752574 | 6.686383 | 4.375408 | 2.572657 | 2.058759 | 4.113726 | 4.627624 | 2.739937 | 3.018533 | -0.528877 | 83.867959 | 0.241371 | 1.322961 |
| BASE_FIXED60_N10 | netted | 7.029472 | 6.460237 | 4.529126 | 2.572657 | 2.058759 | 3.887580 | 4.401478 | 2.631818 | 2.910415 | -0.524763 | 51.832549 | 0.149230 | 1.139774 |
| BASE_FIXED60_N20 | replacement | 5.335151 | 4.480895 | 3.022265 | 2.572657 | 2.058759 | 1.908238 | 2.422136 | 1.493512 | 1.772108 | -0.580642 | 85.149571 | 0.245126 | 0.946971 |
| BASE_FIXED60_N20 | netted | 6.793728 | 6.376233 | 4.715160 | 2.572657 | 2.058759 | 3.803575 | 4.317474 | 2.590092 | 2.868688 | -0.564035 | 39.023801 | 0.112450 | 1.040486 |
| CONT_W20_X40_WEEKLY | n/a | 4.865803 | 2.401515 | 1.757468 | 2.572657 | 2.058759 | -0.171142 | 0.342756 | -0.444991 | -0.166395 | -0.697514 | 192.286686 | 0.553480 | 0.425202 |
| CONT_W10_X40_MONTHLY | n/a | 3.513987 | 2.624882 | 2.136281 | 2.572657 | 2.058759 | 0.052225 | 0.566124 | -0.518975 | -0.240378 | -0.430881 | 107.534281 | 0.309219 | 0.327214 |
| CONT_W20_X60_BIWEEKLY_VOL | n/a | 9.361813 | 8.017394 | 5.933611 | 2.572657 | 2.058759 | 5.444737 | 5.958635 | 3.145931 | 3.424527 | -0.533475 | 76.936199 | 0.221639 | 1.017110 |
| CONT_W30_X60_MONTHLY | n/a | 4.299200 | 3.384571 | 2.669895 | 2.572657 | 2.058759 | 0.811913 | 1.325812 | 0.299155 | 0.577751 | -0.571045 | 88.020460 | 0.253210 | 0.485535 |

## Real suspension/reopening/rebalance trace (both ledgers)
- Candidate `CONT_W20_X40_WEEKLY`, symbol `SFL` (real gap sessions present). Entry 2017-04-10 (open 1011.5413208), exit signal 2017-05-18, exit execution 2017-05-19 (open 1128.00390625), reason `rank`.
- Both ledgers identical: same trade row (shares 5.9249854578895483e-05, pnl_before_tax 0.006535933989, tax 0.0009803900983). Positions on 2017-05-17/18 identical (MV 0.070934 / 0.067636). Rejections 2017-05-15..2017-05-18 identical in both ledgers: EXIT / locked_or_stale (4 rows). Confirms suspension/gap handling and signal-vs-next-open execution alignment.

## Accounting verdict vs economic verdict (separate)
- **Accounting verdict (evidence-supported): PASS (real private rebuilt panel).** V3.1 production engine reconciles to independent reference for all frozen candidates (both fixed-cohort rollover modes) and both EW/ADVW benchmarks within fixed tolerances; trade/rejection/position identity/order/counts match; suspension/reopening/rebalance trace matches both ledgers.
- **Economic verdict (limited, no new confirmation claim): NOT CONFIRMED.** Aggregate returns above are accounting-reconciled replay outputs on the rebuilt panel, not a fresh predictive validation. Outcomes are mixed by candidate/metric (e.g., CONT_W20_X40_WEEKLY mean daily excess vs EW/ADVW is negative in bps/day despite positive total-return excess vs ADVW; others positive). These do not satisfy frozen predictive/economic confirmation criteria as a standalone claim.

## What reproduces / changes / lacks executable evidence
- Reproduces (accounting): V3.1 frozen-candidate execution accounting and EW/ADVW benchmark accounting vs independent reference on real private rebuilt panel (PASS).
- Reproduces (roughly, original-engine replay, 2018-01-01 window, local): V3 published fixed-cohort net/DD closely (BASE_FIXED60 N10/N20 net/DD match in replay; continuous candidates close but not identical).
- Changes materially: corrected V3.1 replay vs published/original V3 differs materially for several candidates (especially continuous), consistent with V3.1 accounting/execution corrections.
- Still lacks executable evidence: V4 published numeric claims (report markdown only in `results/alpha_research_v4/`; no V4 run script/config/result bundle/curves/trade logs). V4 numbers are not independently reproducible from workspace artifacts alone.

## Classification B
- **B — Predictive signal exists but is economically untradeable: PROVISIONAL / UNCHANGED.** Accounting reconciliation is now evidenced on real private data; frozen predictive/economic criteria are not both freshly evaluated as a confirmed pass here. No historical confirmation claim.
