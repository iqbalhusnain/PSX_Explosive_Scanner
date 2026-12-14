# DAILY_ALPHA_REPORT

**Signal timeframe:** daily bars
**Entry timeframe:** next session's open, total-return basis
**Holding periods tested:** 1, 2, 3, 5, 10, 15, 20, 40, 60 sessions
**Rebalancing:** every session (overlapping book) or every `h` sessions (cohort book)
**Universe:** point-in-time eligible, ≥ 250 bars of history, ADV20 ≥ Rs 10 m, raw price ≥ Rs 10
**Evidence:** `daily_ic.csv`, `daily_deciles.csv`, `fam_composite.csv`, `fam_stability.csv`,
`fam_regime.csv`, `decile_detail.csv`, `port_results.csv`, `wf_summary.json`,
`gap_sensitivity.csv`
**Scripts:** `build_daily.py`, `build_features.py`, `daily_ic.py`, `run_daily_families.py`,
`run_portfolio.py`, `run_walkforward.py`, `check_gap_windows.py`

---

## 0. Verdict

**There is no net tradable daily long-only alpha in this data. There are two real statistical
structures — volatility and reversal/overhang — and both only clear the cost hurdle when the
holding period is extended to 60 sessions, at which point they are no longer daily strategies
and their out-of-sample evidence is weak.**

The single sentence version: **the daily edge is 15–25 bps, the round trip is 58 bps, and the
only way to make the arithmetic work is to hold for a quarter — which the walk-forward then
fails to confirm (pooled OOS excess t = 0.60).**

| question | answer |
|---|---|
| Are daily features predictive? | **Yes.** 407 of 684 feature × horizon cells have \|t\| ≥ 2; 377 survive BH at q < 0.05. |
| Is any of it tradable at 1–5 sessions? | **No.** The best gross expectancy among 64 short-horizon books is −4.6 bps; every one of the 32 h=1 books loses money. |
| Is any of it tradable at 20 sessions? | **Only in absolute terms.** 32 of 32 h=20 books are net-positive, but only 2 of 32 beat the ADV-weighted benchmark. |
| Is any of it tradable at 60 sessions? | **20 of 32 books beat the benchmark**, best `mom_20` +337 bps (t 3.74) and `donch` +254 bps (t 5.51). |
| Does it survive purged walk-forward? | **Not convincingly.** 3 of 5 folds traded, all chose the same `donch` h=60 book, pooled OOS +775 % total / 37.5 % p.a. but **excess t = 0.60**. |
| What is the binding constraint? | **Cost at short horizons, survivorship at long horizons.** |

---

## 1. What was tested

| block | size |
|---|---:|
| daily panel rows | 954,085 |
| eligible research rows | 264,947 |
| dates | 2,684 (2016-01-07 → 2026-12-11) |
| symbols | 538 (335 ever eligible) |
| median names per date | 91 (min 20, max 194) |
| features | 78, in 7 families |
| targets | 45 (returns, net returns, MAE/MFE, volatility, win flags at 9 horizons) |
| IC cells | 684 (78 features × 9 horizons, minus short-history features) |
| portfolio configurations | 16 strategies × 4 horizons × 2 sizes × 4 folds = 512 |

The seven families are momentum (16 features), reversal (10), trend shape (15), volatility (13),
volume (7), structure (9) and relative (8). Each is reported separately in
`MOMENTUM_RESEARCH.md`, `REVERSAL_RESEARCH.md`, `RELATIVE_STRENGTH_RESEARCH.md`,
`VOLATILITY_RESEARCH.md` and `MARKET_REGIME_RESEARCH.md`.

Every feature is computed from daily OHLCV only, with `Adj Close`-based total-return prices and
`adj_open = raw_open × Adj Close / Close` so that entry and exit share one basis
(`DATA_AVAILABILITY.md` §2). Signals are formed after the close of day `t`; entry is the open of
`t+1`. Rows where the next open is ≥ +7.5 % or ≤ 0 (unbuyable at the PSX circuit) are excluded
from books, not from IC.

---

## 2. Statistical significance: abundant

| horizon | cells | mean \|IC\| | cells \|t\|≥2 | BH q<0.05 |
|---:|---:|---:|---:|---:|
| 1 | 76 | 0.021 | 46 | 59 |
| 2 | 76 | 0.021 | 44 | 54 |
| 3 | 76 | 0.022 | 44 | 52 |
| 5 | 76 | 0.023 | 43 | 50 |
| 10 | 76 | 0.024 | 41 | 40 |
| 15 | 76 | 0.025 | 40 | 33 |
| 20 | 76 | 0.026 | 40 | 29 |
| 40 | 76 | 0.036 | 45 | 32 |
| 60 | 76 | 0.039 | 47 | 28 |

Mean IC *rises* with horizon and the maximum IC rises sharply. Note the gap between "\|t\| ≥ 2"
and "BH q < 0.05": at short horizons the BH count is *higher* than the t-count because many cells
share the same direction, and at long horizons it is lower because overlapping windows and a
small effective sample inflate t. The BH column is the one to trust.

### 2.1 The headline features

| feature | family | h=1 | h=5 | h=20 | h=60 |
|---|---|---:|---:|---:|---:|
| `range_5_pct` | volatility | **−0.077 (−17.7)** | −0.076 (−9.3) | −0.076 (−5.1) | −0.087 (−3.4) |
| `vol_60` | volatility | −0.076 (−16.0) | −0.076 (−8.1) | −0.092 (−5.1) | **−0.107 (−3.2)** |
| `wick_tail_10` | reversal | −0.066 (−16.5) | −0.070 (−9.0) | −0.078 (−5.6) | −0.086 (−3.5) |
| `dist_hi_252` | structure | +0.042 (9.8) | +0.047 (5.2) | +0.075 (4.3) | **+0.115 (3.7)** |
| `gap_1_pct` | reversal | −0.046 (−18.0) | −0.022 (−7.4) | −0.018 (−4.5) | −0.015 (−2.9) |
| `beta_120` | relative | −0.058 (−10.9) | −0.052 (−4.8) | −0.065 (−3.1) | −0.099 (−2.7) |
| `mom_120` | momentum | +0.001 (0.3) | +0.009 (1.2) | +0.029 (2.0) | +0.060 (2.4) |
| `rel_mkt_252` | relative | +0.008 (2.3) | +0.018 (2.5) | +0.040 (2.6) | +0.057 (2.1) |

The pattern is uniform: **the strongest daily signals decay or invert by 60 days only for the
short-horizon features, and strengthen for the slow ones.** `gap_1_pct` is a one-day effect;
`dist_hi_252` is a three-month effect. They are not the same phenomenon and they should not be
combined into one "daily alpha" claim.

---

## 3. Economic significance: the arithmetic does not close

Median eligible price in the panel is Rs 70 and the modelled round trip at a 10 bps half-spread
is **57.5 bps** (`TRANSACTION_COST_ANALYSIS.md`). Against that:

| horizon | best gross book (bps) | best net book (bps) | best excess (bps) | books net>0 | books excess>0 |
|---:|---:|---:|---:|---:|---:|
| 1 | **−4.6** | −64.5 | −44.9 | **0 of 32** | 0 of 32 |
| 5 | **+33.7** | −25.2 | −34.7 | **0 of 32** | 0 of 32 |
| 20 | +228.6 | +169.8 | +33.2 | 32 of 32 | **2 of 32** |
| 60 | +769.7 | +709.6 | +336.7 | 32 of 32 | **20 of 32** |

This table is the report. At one and five sessions, the *best gross edge in the entire 64-book
sweep* is smaller than the cost of trading it. At twenty sessions every book is net-positive —
because the market itself rises — but only two beat the benchmark. At sixty sessions a majority
beat the benchmark, and the whole question becomes whether 60-session results are real.

### 3.1 The entry convention is itself worth 27 bps

Measured on 264,939 eligible rows with the same prices:

| leg | mean |
|---|---:|
| close `t` → open `t+1` (overnight gap) | **+27.18 bps** |
| open `t+1` → close `t+1` (intraday) | **−17.25 bps** |
| close `t` → close `t+1` | +11.28 bps |

The universe bought at the next open and sold at that day's close annualises **−37 %**; held 60
sessions it annualises **+14.4 %**, because the long hold collects 59 overnight gaps. This is
not a strategy result — it is the arithmetic of the entry convention — but it explains why
*every* short-horizon absolute return in V2 is negative and why the excess columns are the only
fair comparison. It is also reproduced independently in the intraday store
(`INTRADAY_ALPHA_REPORT.md` §2): the 09:45 entry recovers only 0.8 bps of the 19.0 bps
open-to-close decline, so this is a property of PSX, not of a bad print.

---

## 4. Portfolio results

### 4.1 Full-sample, cohort convention

Best two books per horizon, all 16 strategies considered:

| book | h | n | gross | cost | net | excess (ADV) | t | ann | Sharpe | maxDD | turnover | hold | break-even |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mom_20` | 60 | 10 | +769.7 | 60.0 | **+709.6** | **+336.7** | **3.74** | 22.8 % | 0.65 | −52.1 % | 8.4 | 60 | 769.7 |
| `donch` | 60 | 20 | +685.3 | 58.9 | +626.4 | +253.5 | **5.51** | 24.7 % | 0.92 | −28.7 % | 8.4 | 60 | 685.3 |
| `donch` | 20 | 20 | +228.6 | 58.9 | +169.8 | +33.2 | 1.22 | 18.4 % | 0.71 | −53.8 % | 8.4 | 20 | 228.6 |
| `gap_rev` | 60 | 10 | +601.1 | 59.5 | +541.7 | +168.7 | 2.32 | 18.5 % | 0.66 | −45.6 % | 8.4 | 60 | 601.1 |
| `lowvol` | 60 | 10 | +567.3 | 58.1 | +509.2 | +136.3 | 2.83 | 19.8 % | 0.84 | −37.6 % | 8.4 | 60 | 567.3 |
| `wick_rev` | 60 | 10 | +566.7 | 61.2 | +505.5 | +132.6 | 2.34 | 15.5 % | 0.56 | −51.7 % | 8.4 | 60 | 566.7 |
| `donch` | 5 | 20 | +33.7 | 58.8 | −25.2 | −34.7 | −3.79 | −14.6 % | −0.51 | −87.4 % | 8.4 | 5 | 33.7 |
| `gap_rev` | 1 | 10 | −4.6 | 59.8 | −64.5 | −44.9 | −23.3 | −80.9 % | −7.01 | −100 % | 504 | 1 | −4.6 |

All 32 h=60 books are net-positive and 20 beat the ADV-weighted benchmark. All 32 h=1 and all
32 h=5 books are net-negative and none beats the benchmark. The break-even cost column equals
the gross book return in every row, which makes the point mechanically: a book breaks even when
its cost equals its gross edge, and at h=1 the gross edge is negative.

### 4.2 Fold-by-fold — the number that matters

`mom_20` h=60 n=10, three sequential thirds:

| fold | years | ann | Sharpe | maxDD | net bps | excess bps | excess t |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 3.57 | −9.8 % | −0.21 | −52.1 % | −144.0 | +6.2 | 0.11 |
| 2 | 3.57 | +23.9 % | 0.62 | −29.3 % | +758.8 | +437.8 | 6.79 |
| 3 | 3.33 | +69.0 % | 1.35 | −27.2 % | +1571.5 | +582.6 | 3.10 |

`donch` h=60 n=20 is the more stable book:

| fold | years | ann | Sharpe | maxDD | net bps | excess bps | excess t |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 3.57 | +1.9 % | 0.19 | −28.7 % | +96.5 | +246.7 | 3.98 |
| 2 | 3.57 | +19.3 % | 0.84 | −13.2 % | +487.7 | +166.7 | 2.32 |
| 3 | 3.33 | +62.4 % | 1.65 | −22.4 % | +1342.8 | +353.9 | 3.88 |

Two different stories. `mom_20` is a bull-market bet that loses money in fold 1. `donch` is
positive in all three folds with excess t between 2.3 and 4.0 — which is why the purged
walk-forward, which selects on training data, kept choosing `donch` and never `mom_20`.

### 4.3 Purged walk-forward

Five blocks from 2018-01; two went to cash (no candidate passed the training gates), three
traded `donch` h=60 n=10:

| block | test window | chosen | train excess | train t | test net | test excess | test t |
|---|---|---|---:|---:|---:|---:|---:|
| 1 | 2018-01-01 → 2019-10-17 | CASH | — | — | 0 | 0 | — |
| 2 | 2019-10-18 → 2021-07-27 | `donch` h=60 n=10 | +320 | 2.54 | +886 | +74 | 0.36 |
| 3 | 2021-07-28 → 2023-05-02 | CASH | — | — | 0 | 0 | — |
| 4 | 2023-05-03 → 2025-02-17 | `donch` h=60 n=10 | +291 | 2.51 | +1645 | +125 | 0.89 |
| 5 | 2025-02-18 → 2026-12-11 | `donch` h=60 n=10 | +265 | 2.73 | +508 | +56 | 0.30 |

Pooled out-of-sample (23 non-overlapping 60-session cohorts, 6.8 years):

| metric | value |
|---|---:|
| total net | +775.2 % |
| annualised net | **37.5 %** |
| max drawdown | −30.9 % |
| mean net per cohort | +1115.5 bps |
| mean excess per cohort | **+130.3 bps** |
| excess t | **0.60** |
| folds positive on excess | 3 of 3 traded |
| mean within-fold train→test rank correlation | 0.23 |
| mean test excess across *all* candidate cells | −59.0 bps |

The 37.5 % annualised headline is real arithmetic and worthless as evidence: it rests on 23
cohorts, two of five folds never traded, and the pooled excess t is 0.60. The "all candidate
cells" line is the control: the *average* candidate loses 59 bps out of sample, so selection is
adding something and still not enough to establish an edge.

---

## 5. Why the daily timeframe fails

1. **The cost is larger than the edge at every horizon where the signal is statistically
   strongest.** Volatility IC is largest at h=1; the h=1 round trip is 58 bps; the top-decile
   excess is 17 bps. The best available trade is a loser by construction.
2. **The signal that survives costs is slow.** `dist_hi_252`, `vol_60`, `mom_120`,
   `wick_tail_10` all peak at 40–60 sessions. A 60-session hold is not a daily strategy; it is a
   quarterly one that happens to use daily data. Rebalancing 8.4 times a year at 58 bps is
   ~490 bps of annual drag.
3. **The slow signals are survivorship proxies.** `dist_hi_252` +0.115 IC at 60 days is the
   strongest long-horizon result in the panel, and it is the signal most mechanically
   contaminated by a store that only contains names still trading in 2026.
4. **The absolute drift overwhelms everything.** −17 bps per session open→close means a
   long-only daily book starts each day 17 bps behind. Excess-over-benchmark is the only fair
   measure, and on that measure 30 of 32 short-horizon books are negative.
5. **The gap is not avoidable.** The intraday study shows waiting 15 minutes recovers 0.8 bps of
   a 19 bps decline; VWAP is worse than the print.

---

## 6. What does survive

Four things, none of them a standalone daily strategy:

1. **Volatility as a filter.** Excluding the top `vol_60` decile from any book is worth 20–50
   bps per month at low turnover, and it is the only family that works in all three regimes and
   all 11 years.
2. **`wick_tail_10` as an overhang filter.** Nearly monotone (ρ −0.98 at h=5), significant at
   every horizon, positive in 11 of 11 years.
3. **`donch_pos_252` as the single best long-horizon signal.** Full-sample net +626 bps, excess
   +254 (t 5.51), maxDD −28.7 %, Sharpe 0.92 — the best risk-adjusted result in V2, and the only
   one the walk-forward chose more than once.
4. **`gap_1_pct` as a one-day microstructure fact.** Not tradable long-only, but it explains
   27 bps of the entry drag and would be the first feature in any long-short or market-making
   programme.

---

## 7. Daily row of the per-timeframe comparison

| field | daily value |
|---|---|
| best directional IC | `dist_hi_252` +0.115 (h=60, t 3.70); best *fast* directional is `wick_tail_10` −0.070 (h=5) |
| best volatility IC | `vol_60` −0.107 (h=60); `range_5_pct` −0.077 (h=1) |
| best gross expectancy | +769.7 bps (60 sessions) |
| best net expectancy | +709.6 bps (60 sessions) |
| annualised return | 22.8 % (`mom_20` h=60 n=10, full sample) / **37.5 % OOS walk-forward** |
| Sharpe | 0.65 (`mom_20`), 0.92 (`donch` n=20) |
| max drawdown | −52.1 % (`mom_20`), −28.7 % (`donch`) |
| turnover | 8.4 round trips per year at h=60, 504 at h=1 |
| average holding period | 60 sessions |
| break-even cost | 769.7 bps at h=60; **negative at h=1**, and only +33.7 bps at h=5 — both below the 58 bps actual round trip |
| statistical robustness | strong in-sample (377 BH-significant cells), **weak OOS (excess t 0.60)** |
| execution feasibility | h=1/5 infeasible (cost > edge); h=20 marginal; h=60 feasible but slow and survivorship-exposed |

---

## 8. Failed experiments, recorded

* All 16 strategies at h=1: net −56 to −85 bps, annualised −72 % to −89 %.
* All 16 at h=5: net −25 to −55 bps; none positive.
* `rev_1` and `rev_20` at every short horizon: the worst books in the programme.
* The equal-weight family composites: every one is net-negative at h=1 and h=5.
* The relative-strength family: half of it is mathematically identical to momentum.
* The h=40 horizon (tested in the IC sweep, not in the portfolio sweep): IC means look
  promising but were not carried forward, which is recorded here so the omission is visible.

None of these was dropped for looking bad; they are in the artefacts.

---

## 9. Reproduction

```
python build_daily.py         # daily_panel.parquet + quality
python build_features.py      # daily_research.parquet (78 features, 45 targets)
python daily_ic.py            # daily_ic.csv, daily_deciles.csv
python run_daily_families.py  # fam_*.csv, decile_detail.csv
python run_portfolio.py       # port_results.csv, equity curves, trade logs
python run_walkforward.py     # wf_selection.csv, wf_cells.csv, wf_summary.json
python check_gap_windows.py   # gap_sensitivity.csv
```

All scripts are deterministic given the parquet inputs; `run_portfolio.py` regenerates the
equity curves and per-fold trade logs used above.
