# WEEKLY_ALPHA_REPORT

**Signal timeframe:** weekly bars (aggregated from the daily store)
**Entry timeframe:** next week's open
**Holding period:** 1, 2, 4, 8, 12 weeks
**Rebalancing:** every week (books), or every `h` weeks (cohort P&L)
**Evidence:** `weekly_panel.parquet`, `weekly_ic.csv`, `weekly_deciles.csv`,
`weekly_books.csv`, `weekly_monotone.csv`, `weekly_screen.csv`, `weekly_wf.json`
**Scripts:** `build_weekly.py`, `run_weekly.py`, `weekly_monotonicity.py`, `run_weekly_wf.py`

---

## 0. Verdict

**Weekly trend is the strongest absolute-return structure found anywhere in V2, and it is still
not a demonstrated excess-return strategy.**

| question | answer |
|---|---|
| Is there statistically robust weekly predictability? | **Yes.** 66 of 120 feature × horizon cells have `|t| ≥ 2`, 58 survive BH at q < 0.05, and 78 % keep their sign across the two halves of the sample. |
| Is any of it monotone? | **Yes, one family only.** 44 cells are monotone at \|ρ\| ≥ 0.8 and 24 of those are also net-positive. All 24 are trend/momentum at 8–12 weeks. |
| Does the best book make money after costs? | **Yes, in sample.** Top-10 `dist_high_52` at 12 weeks: +642 bps gross, −59 bps cost, **+583 bps net per 12-week hold**, +190 bps excess over the ADV-weighted universe (t 2.11), 33 % annualised. |
| Does it survive walk-forward selection? | **Partly.** 3 of 4 blocks positive on both net and excess, pooled OOS **+462 bps net per cohort (11.5 % p.a.)**, but pooled OOS **excess −11 bps (t −0.06)**. The last block is −367 bps excess. |
| Is it tradable? | **Not yet.** It is a long-only momentum book that beats the market in 3 of 4 blocks and then stops beating it. That is a regime claim, not an edge. |

The weekly book is also the single result in V2 most exposed to the survivorship tilt documented
in `DATA_AVAILABILITY.md` §3.4: long-horizon momentum winners are, almost by construction, the
names that survived. This is why the excess column, not the net column, drives the verdict.

---

## 1. Construction

Weekly bars are aggregated from the daily store — not re-downloaded, and not resampled from any
daily *signal*:

| field | rule |
|---|---|
| week definition | Monday-anchored ISO week ending on the last trading day |
| `open` | first daily total-return open of the week |
| `close` | last daily total-return close of the week |
| `high` / `low` | weekly extremes of the daily total-return series |
| `value_rs` | sum of daily traded value |
| eligibility | ≥ 52 weeks of history, ≥ 3 trading days in the week, weekly value ≥ Rs 50 m, raw price ≥ Rs 10 |

Every feature is computed **from the weekly series only**; no daily feature is carried across.
Every target is `open(week t+1) → close(week t+h)`.

| panel size | value |
|---|---:|
| weekly rows | 232,520 |
| symbols | 538 |
| weeks | 623 (2014-12-29 → 2026-12-07) |
| eligible rows | 56,234 |
| eligible weeks | 558 |
| eligible symbols | 295 |
| names per week (median / min / max) | 94 / 47 / 201 |
| median weekly traded value | Rs 220.8 m (≈ Rs 44 m/day) |
| median price | Rs 70.7 |
| next open unbuyable (> +7.5 %) | 0.44 % |

The 24 features are: 1/2/4/8/12/26/52-week returns, 4/12/26-week volatility, 4/12/26-week
distance from moving average, weekly range, weekly gap, close position in range, 52-week
Donchian position, distance from 52-week high, log liquidity, turnover ratio, 12-week skew, max
weekly return, up-week share, and 4-week-minus-12-week acceleration.

---

## 2. Rank IC

Spearman rank IC per week, HAC t with lag = horizon, BH-FDR across all 120 cells.

| horizon | cells | mean \|IC\| | max \|IC\| | `\|t\| ≥ 2` | BH q < 0.05 |
|---|---:|---:|---:|---:|---:|
| 1 week | 24 | 0.024 | 0.066 | 14 | 14 |
| 2 weeks | 24 | 0.027 | 0.071 | 16 | 13 |
| 4 weeks | 24 | 0.030 | 0.080 | 13 | 10 |
| 8 weeks | 24 | 0.038 | 0.092 | 11 | 10 |
| 12 weeks | 24 | 0.043 | 0.101 | 12 | 11 |

IC *rises* with horizon. Daily IC peaked at short horizons and decayed; weekly IC does the
opposite, which is the first sign that the weekly signal is genuinely a slower phenomenon and
not an artefact of the aggregation.

### 2.1 The six features that matter

| feature | h=1 | h=2 | h=4 | h=8 | h=12 |
|---|---|---|---|---|---|
| `dist_high_52` (close / 52w high − 1) | +0.039 (3.9) | +0.049 (3.6) | +0.070 (4.0) | +0.088 (3.7) | **+0.101 (3.4)** |
| `donch_52` (52w Donchian position) | +0.027 (3.2) | +0.039 (3.5) | +0.060 (4.0) | +0.077 (4.0) | **+0.089 (4.0)** |
| `vol_26` (26w return volatility) | −0.066 (−6.5) | −0.071 (−5.3) | −0.080 (−4.5) | −0.092 (−3.7) | **−0.094 (−3.0)** |
| `range_pct` (weekly high−low / close) | −0.062 (−7.2) | −0.065 (−6.3) | −0.062 (−4.7) | −0.075 (−4.3) | −0.073 (−3.4) |
| `ret_26` (26-week return) | +0.010 (1.0) | +0.014 (1.1) | +0.028 (2.0) | +0.044 (2.3) | +0.055 (2.4) |
| `ret_12` (12-week return) | +0.001 (0.1) | +0.006 (0.6) | +0.017 (1.3) | +0.026 (1.6) | +0.035 (1.7) |

Bracketed values are HAC t-statistics. Sign agreement across the first 60 % / last 40 % of
weeks is 78 % overall; all six features above keep their sign.

**Read carefully.** `ret_12` — the textbook 12-week momentum — is *not* significant. What works
is **position relative to the 52-week high** (`dist_high_52`, `donch_52`), which is a different
quantity: it is a distance-from-extreme measure that is bounded, scale-free, and much less
sensitive to a single large move. `ret_26` and `ret_52` are weaker versions of the same thing.

---

## 3. Monotonicity — the screen that does most of the work

An IC can be large and useless if the relationship is a U-shape or driven by one tail. For each
of the 120 cells the ten decile means were ranked and Spearman-correlated with decile number:

| screen | cells |
|---|---:|
| all feature × horizon cells | 120 |
| monotone, \|ρ\| ≥ 0.8 | **44** |
| monotone **and** net-positive best book | **24** |
| net-positive and excess-positive books, all 480 combinations | 59 |

Every one of the 24 monotone-and-economic cells is trend/momentum at 8–12 weeks. The monotone
table, top rows:

| feature | h | ρ | D1 mean | D10 mean | D10−D1 | best net | best excess | t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `dist_high_52` | 12 | 0.99 | +1.97 % | +5.86 % | +3.90 % | +585 | +191 | 2.25 |
| `donch_52` | 12 | 0.92 | +0.42 % | +5.77 % | +5.35 % | +576 | +182 | 2.13 |
| `ret_26` | 12 | 0.99 | +1.17 % | +5.13 % | +3.96 % | +517 | +123 | 1.33 |
| `dist_high_52` | 8 | 0.99 | +1.03 % | +4.00 % | +2.97 % | +372 | +116 | 1.92 |
| `donch_52` | 8 | 0.88 | −0.01 % | +3.97 % | +3.97 % | +369 | +113 | 1.81 |
| `ma_dist_26` | 12 | 0.99 | +1.42 % | +4.87 % | +3.45 % | +501 | +107 | 1.49 |

For scale: the average eligible name returned **+3.50 % per 12 weeks** (16.1 % p.a.) on the same
entry convention. The top decile of `dist_high_52` returns +5.86 %, the bottom decile +1.97 %.
The spread is 3.9 % per quarter, about **11× the 59 bps round-trip cost** — so unlike the daily
work, costs are *not* the binding constraint at weekly frequency. Monotonicity and
out-of-sample stability are.

### 3.1 Volatility is not monotone, and that matters

The volatility family has the highest t-statistics at short horizons (|t| up to 7.2) but the
decile pattern is not a low-vol premium:

`vol_26`, h = 4, mean forward return by decile:

```
D1     D2     D3     D4     D5     D6     D7     D8     D9     D10
+1.24  +1.35  +1.30  +0.82  +0.45  +1.12  +1.04  +0.80  +1.23  +0.36
```

This is "the most volatile decile loses", not "the least volatile decile wins". It is why both
the high-vol and low-vol books show *negative* excess over the ADV-weighted universe:
`vol_26` h=8 top-10 high-vol net +163 bps but excess −94 bps (t −1.0); the low-vol book nets
+229 bps with excess −27 bps (t −0.4). The volatility effect is real as a *risk* statement and
worthless as a long-only *alpha* statement at weekly frequency — the same conclusion the daily
work reached (`VOLATILITY_RESEARCH.md`).

---

## 4. Books, costs and break-even

Top-10 / bottom-10 long books, re-formed weekly, held `h` weeks, cost = one round trip at
`costs.py` (half-spread 10 bps + brokerage + CDC + PSX fee + SECP), benchmark = ADV-weighted
eligible universe over the identical window.

| book | gross | cost | net | cohort net | excess (EW) | excess (ADV) | t | ann | hit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `dist_high_52` h=12 top-10 | +642 | 59 | **+583** | +684 | +180 | +190 | 2.11 | 33.2 % | 0.70 |
| `dist_high_52` h=12 bottom-10 | +277 | 63 | +215 | +73 | −189 | −179 | −1.34 | 3.2 % | 0.50 |
| `donch_52` h=12 top-10 | +633 | 59 | **+574** | +678 | +171 | +180 | 2.00 | 32.9 % | 0.70 |
| `ret_26` h=12 top-10 | +576 | 59 | +517 | +447 | +114 | +123 | 1.13 | 20.9 % | 0.60 |
| `vol_26` h=8 high-vol-10 | +225 | 62 | +163 | +362 | −89 | −94 | −1.05 | 26.0 % | 0.50 |
| `range_pct` h=1 low-range-10 | +36 | 58 | −22 | −22 | −34 | −33 | −3.40 | −10.9 % | 0.40 |

All values in bps per holding period unless annualised.

Three things to note:

1. **The short side works too.** Bottom-10 `dist_high_52` at 12 weeks is −179 bps excess
   (t −1.34). The signal is directional and roughly symmetric in rank space, but the programme
   is long-only, so only the top book is tradable.
2. **The break-even cost is ~11× the modelled cost** for the top book (+642 bps gross vs 59 bps
   cost). Weekly holding is the first place in V2 where the cost model is not the binding
   constraint.
3. **Turnover is low by construction** (52/12 ≈ 4.3 round trips per year), so the annual cost
   drag is ≈ 255 bps — a third of the gross edge, not all of it.

---

## 5. Purged walk-forward

Four test blocks, ~101 weeks each, starting 2019-01-07. Training is strictly earlier data with
`h + 1` weeks purged before each block. Selection: highest training excess over the ADV-weighted
universe, subject to training net > 0 and training HAC t ≥ 1.5. Nothing from the test block
enters the choice.

| block | test window | chosen | train excess | train t | test net | test excess | test cohorts |
|---|---|---|---:|---:|---:|---:|---:|
| 1 | 2019-01-07 → 2020-12-28 | `ret_26` h=12 n=10 | +363 | +1.78 | +722 | +61 | 10 |
| 2 | 2021-01-04 → 2022-12-26 | `up_share_12` h=12 n=10 | +175 | +1.95 | −22 | **+393** | 10 |
| 3 | 2023-01-02 → 2024-12-23 | `dist_high_52` h=12 n=10 | +225 | +1.91 | +1482 | +159 | 10 |
| 4 | 2024-12-30 → 2026-12-07 | `ret_26` h=12 n=10 | +235 | +2.24 | +17 | **−367** | 8 |

Pooled out-of-sample (35 non-overlapping 12-week cohorts, 7.6 years):

| metric | value |
|---|---:|
| total net return | +130.1 % |
| annualised net | **+11.5 %** |
| max drawdown | −50.6 % |
| mean net per cohort | +462 bps |
| mean excess per cohort | **−11 bps** |
| excess t | **−0.06** |
| blocks positive on net | 3 of 4 |
| blocks positive on excess | 3 of 4 |

**This is the most important table in the report.** The walk-forward makes money in absolute
terms — 11.5 % annualised, 3 of 4 blocks positive — and does not beat the benchmark. The whole
apparent edge is the selection of a long-only momentum book during a period when long-only
momentum books did well.

Note also the selection instability: four blocks, four different winners (`ret_26`,
`up_share_12`, `dist_high_52`, `ret_26`). A signal family that keeps being re-selected but never
in the same form is behaving like a factor exposure, not like an edge.

---

## 6. Multiple-testing and what the count does to the claim

* 120 IC cells → 58 BH-significant. At a 5 % false-discovery rate under the global null you
  would expect ≈ 6, so the statistical signal is real.
* 480 book combinations → 59 (12.3 %) are net-positive *and* excess-positive. With 480
  combinations and a between-book dispersion that is itself several hundred bps, a dozen
  percent clearing both screens is what one expects from resampling the same underlying
  exposures, not evidence of 59 independent edges.
* The monotone screen (44 of 120) is the strongest discriminator, and it is a screen applied
  *after* seeing the ICs. It is not an independent test. The walk-forward is, and it says the
  excess is zero.

The honest summary is: **weekly trend has real statistical structure, a large gross spread, a
break-even cost 11× the modelled cost, and no demonstrated excess return out of sample.**

---

## 7. What would change the verdict

1. A point-in-time universe that includes delisted names. If the momentum premium here is
   mostly survivor selection, a complete universe would cut the +583 bps toward the benchmark.
   No such data is available in this store (`DATA_AVAILABILITY.md` §3.4).
2. A longer sample. 46 non-overlapping 12-week cohorts is 11 years of quarterly bets; the
   standard error on a 583 bps mean with σ ≈ 2,000 bps is ≈ 290 bps. The point estimate is
   significant only because the cohorts are unusually consistent in the first 60 % of the
   sample.
3. A cross-sectional model that neutralises size and sector. `dist_high_52` loads on both:
   names near their 52-week high in 2023–2026 were disproportionately large-cap, and the
   ADV-weighted benchmark already reflects that. A size-neutral version is the natural next
   test and is specified in `MODEL_COMPARISON.md`.

---

## 8. Reproduction

```
python build_weekly.py        # weekly_panel.parquet + weekly_quality.json
python run_weekly.py          # weekly_ic.csv, weekly_deciles.csv, weekly_books.csv, ...
python weekly_monotonicity.py # weekly_monotone.csv, weekly_screen.csv
python run_weekly_wf.py       # weekly_wf.csv, weekly_wf_selection.csv, weekly_wf.json
```

All four are deterministic. `weekly_wf.json` carries the exact pooled statistics quoted in §5.
