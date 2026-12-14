# V2_AUDIT

**Scope.** Reproducible audit of the V2 slow-trend claim. No V1 or V2 file is modified.
**Script:** `audit_v2.py`  |  **Artefacts:** `results/audit_results.json`.
**Data:** V2 `daily_research.parquet` and V2 output CSV/JSON, read-only.

---

## Executive finding

The V2 slow-trend effect survives as a *hypothesis* but not as a deployable result. The audit finds one count inconsistency, one doubled cost-drag figure, one under-stated drawdown, an inconsistent HAC description, a cash-period CAGR overstatement, and a CGT overlay that is looser than a real taxed account. None of these corrections makes the t-statistic significant; several make the risk look worse.

---

## 1. 23 reported cohorts vs 20 listed across traded folds

| block | test days | floor(n/h) | ceil(n/h) | equity rows | first | last |
|---|---|---|---|---|---|---|
| 2 | 439 | 7 | 8 | 8 | 2019-10-18 | 2021-06-25 |
| 4 | 439 | 7 | 8 | 8 | 2023-05-03 | 2025-01-21 |
| 5 | 379 | 6 | 7 | 7 | 2025-02-18 | 2026-08-11 |

Published pooled cohorts: **23**. Sum of `test_cohorts` in the selection table: **20**. wf_equity uses per.iloc[::h] (ceil); wf_selection uses len(series)//h (floor). The 23 rows are the actual non-overlapping books; the 20 is an undercount in the selection metadata, not a different portfolio.

Corrected pooled metrics after dropping the final partial cohort in each traded block:

| metric | published (23) | floor-corrected (20) |
|---|---|---|
| cohorts | 23.0000 | 20.0000 |
| total_pct | 775.1850 | 601.6924 |
| ann_pct_calendar_span | 37.4830 | 34.5656 |
| max_dd_pct | -30.9140 | -30.9140 |
| mean_net_bps | 1,115.5405 | 1,160.8258 |
| mean_excess_advw_bps | 130.3464 | -67.8266 |
| excess_t_lags0 | 0.5982 | -0.3282 |

## 2. CAGR and CASH treatment

| item | value |
|---|---|
| published annualisation window | 6.81 y |
| published CAGR | 37.5% |
| full OOS window | 8.94 y (2018-01-01 to 2026-12-11) |
| CAGR over full OOS window | 27.5% |
| actual exposure years (23 x 60/252) | 5.48 y |
| CAGR over exposure years | 48.6% |
| CASH folds | 2 |

CASH folds contribute zero rows to wf_equity, so the published 37.5% CAGR annualises only the traded sub-period. A constantly invested investor over the full 2018-2026 OOS window would have earned the much lower full-span CAGR shown above.

## 3. Transaction-cost drag and double counting

| h | cohorts/y | V2 turnover/y | V2 drag % | actual RT drag % | one-way drag % |
|---|---|---|---|---|---|
| 1 | 252.0 | 504.0 | 289.80 | 148.29 | 144.90 |
| 5 | 50.4 | 100.8 | 57.96 | 29.66 | 28.98 |
| 20 | 12.6 | 25.2 | 14.49 | 7.42 | 7.25 |
| 60 | 4.2 | 8.4 | 4.83 | 2.47 | 2.42 |

V2 pairs a two-way round-trip cost with 'turnover = 2 x rebalances/year' (one-way legs), doubling the reported annual drag. P&L itself is correct because cohort_sim charges one full round trip per cohort.

## 4. Daily mark-to-market vs cohort-end drawdown

| book | cohort-end DD % | daily MTM DD % | daily obs |
|---|---|---|---|
| OOS_donch_h60_n10 | -30.9 | -44.8 | 1,339 |
| full_donch_h60_n10 | -25.7 | -47.9 | 2,640 |
| full_donch_h60_n20 | -31.5 | -54.4 | 2,640 |

V2 reports cohort-end drawdown only. A 60-session hold can suffer a deeper intra-cohort daily mark-to-market drawdown; the reconstructed daily series is the conservative risk number.

## 5. Benchmark return and cost alignment

| item | value |
|---|---|
| V2 benchmark summary (EW total / ann) | 961.5% / 24.8% |
| V2 benchmark summary (ADVW total / ann) | 1050.4% / 25.8% |
| cohort-matched ADVW total (gross) | 235.9% |
| donch n20 net total | 953.3% |
| geometric excess | 213.6% |
| arithmetic excess | 253.5 bps |

Cohort excess is net strategy minus a gross, cost-free universe over the identical 60-session window; that is conservative for a long-only claim. The daily benchmark_equity curve is rebalanced daily and annualised over 2,684 sessions, so it is not directly comparable with a 44-cohort curve. Arithmetic cohort excess and compounded geometric excess differ.

## 6. Historical price-lock and execution rules

Rule: entry blocked when next adj_open >= 1.075 x adj_close or <= 0. Locked eligible rows: 1,120 / 264,947 (0.42%).

V2 excludes locked names from books and the benchmark on the same date, but retains suspended names inside forward windows and assumes full fills at the next open. Gap sensitivity shows the retained windows cost ~3-7% of h=60 P&L.

Unmodelled: partial fills, limit-down exits, halted-day exits, market impact, corporate-action cash dividends.

## 7. CGT implementation and loss set-off

| item | value |
|---|---|
| OOS pre-tax total | 775.2% |
| OOS after annual loss set-off | 536.9% |
| OOS V2-style winner haircut | 489.3% |
| donch n20 pre-tax | 953.3% |
| donch n20 after set-off | 610.2% |

`costs.py` CGT branches are identical in costs.py lines 74-78; loss set-off is not implemented. V2's reported haircut taxes winners at 15% with no set-off. A proper annual loss set-off is materially smaller because losing cohorts offset gains.

## 8. Survivorship bias and universe reconstruction

| item | value |
|---|---|
| symbols | 538 |
| dead before 2026 | 4 |
| first bar in 2026 | 92 |
| first bar after 2015-H1 | 142 |

| universe definition | symbols | net bps | ADV excess bps | t |
|---|---|---|---|---|
| all | 335 | 634.4 | 243.4 | 1.79 |
| no_2026_listings | 335 | 634.4 | 243.4 | 1.79 |
| continuous | 297 | 578.7 | 182.1 | 1.39 |
| pre2015_listed | 300 | 597.6 | 201.1 | 1.56 |

The store is a current-symbol snapshot. Dead names are almost absent, so absolute returns are upward biased. Excess over a same-panel benchmark is less biased but not immune because the ranking universe also omits delisted losers.

## 9. Top-10 vs top-20 Donchian

| book | net bps | ADV excess bps | t | Sharpe | maxDD % |
|---|---|---|---|---|---|
| top-10 | 524.7 | 151.8 | 2.50 | 0.79 | -26.9 |
| top-20 | 626.4 | 253.5 | 5.51 | 0.92 | -28.7 |

n20 is stronger full-sample on risk-adjusted metrics, but n10 had higher training excess in every traded fold and was therefore the only cell the pre-registered selector could choose.

## 10. OOS t-statistic: sampling frequency and HAC lag

| variant | t |
|---|---|
| published headline | 0.598 |
| 23 cohorts, HAC lag 0 | 0.598 |
| 20 cohorts, HAC lag 0 | -0.328 |
| daily ADV excess, traded, HAC lag 60 | 0.830 |
| daily ADV excess, incl. CASH as zero, HAC lag 60 | 0.772 |
| daily ADV excess, traded, HAC lag 0 (misspecified) | 2.640 |
| daily net return, traded, HAC lag 60 | 4.224 |

For a non-overlapping cohort-end series HAC lag 0 is correct; for a daily overlapping book HAC lag h is correct. V2's report text says the latter but its headline t uses the former. Both variants are shown; none reaches conventional significance.

---

## Audit verdict

> The slow-trend point estimate is positive but fragile. Correcting the cohort metadata, cash-period CAGR, cost-drag arithmetic, drawdown convention and CGT treatment does not turn t = 0.60 into evidence. V3 must therefore treat 2015-2026 as development data and test whether lower turnover and better portfolio construction improve the *economics*, not merely re-optimise the statistic.
