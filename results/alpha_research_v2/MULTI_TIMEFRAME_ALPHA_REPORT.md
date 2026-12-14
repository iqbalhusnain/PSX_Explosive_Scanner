# MULTI_TIMEFRAME_ALPHA_REPORT

**Rule:** no signal is ever resampled from a faster timeframe into a slower one. Each
timeframe's features are computed from that timeframe's own completed OHLCV bars. A
higher-timeframe bar is usable only after it is complete (weekly bar: week + 7 days;
monthly bar: first day of next month). Daily targets always enter at the next daily open.

**Evidence:** `mtf_weekly_on_daily.csv`, `mtf_conditional.csv`, `mtf_gated_books.csv`,
`mtf_agreement.csv`, `mtf_meta.json`, `monthly_ic.csv`, `monthly_books.csv`.
**Scripts:** `run_multitimeframe.py`, `build_monthly.py`, `run_monthly.py`.

---

## 0. Verdict

**Multi-timeframe confirmation does not create a new alpha. It explains the old one.**

| question | answer |
|---|---|
| Do weekly features predict daily returns? | **Yes, the same slow ones.** Weekly `vol_12` (IC −0.060, t −7.1 on 5-day forward), weekly `dist_high_52` (+0.048, t 5.5), weekly `donch_52` (+0.035, t 4.9). All BH-significant. |
| Is this different from the daily signal? | **No.** Within-date rank correlation between daily and weekly constructions is 0.95 (momentum), 0.90 (trend), 0.80 (reversal proxy), 0.71 (volatility). Same concept, different clock. |
| Does conditioning daily signals on weekly state help? | **Only for the broken case.** `wick_rev` excess t goes from −0.07 to +2.29 when restricted to weekly-down names, but at 98 % exposure that is mostly a sign the base book was bad. |
| Does a weekly market-timing overlay help? | **It cuts exposure, not risk.** Timing (`week30` above 30-week MA) keeps ~68 % exposure, leaves annualised return roughly flat, and max drawdown barely moves (donch −26.8 % → −26.8 %). |
| Monthly timeframe? | **Strong in-sample, structurally untestable here.** 32/95 monthly IC cells BH-significant; best 12-month books show 18–27 % ann. / 1,000–1,800 bps excess. But the panel has only 108 eligible months and 9 non-overlapping 12-month cohorts — too few to separate skill from the 2020–2026 bull regime. |

The multi-timeframe evidence reinforces the daily conclusion: the only robust structure is
slow (52-week / 252-day trend + low volatility). Faster confirmation adds correlation, not edge.

---

## 1. Weekly features on daily forward returns

Weekly state is attached with a strict lag (`usable = week + 7 days`, `merge_asof` backward,
no exact match). Coverage is 100 % of eligible daily rows.

Daily 5-session forward return (Spearman rank IC, HAC t with lag 5, 2,614 dates):

| weekly feature | IC | t | BH q |
|---|---:|---:|---:|
| `vol_12` | **−0.060** | **−7.14** | 0.000 |
| `dist_high_52` | +0.048 | 5.47 | 0.000 |
| `donch_52` | +0.035 | 4.90 | 0.000 |
| `gap_pct` | −0.017 | −4.17 | 0.000 |
| `up_share_12` | +0.020 | 3.69 | 0.001 |
| `liq_12` | +0.014 | 2.68 | 0.015 |
| `ret_26` | +0.014 | 1.92 | 0.086 |
| `ma_dist_26` | +0.011 | 1.45 | 0.200 |
| `ret_12` | +0.007 | 0.93 | 0.401 |
| `ret_4` | −0.003 | −0.48 | 0.671 |

This is the daily report in a different font: volatility and 52-week structure dominate;
short weekly momentum is noise; 26-week momentum is borderline. The weekly 12-week volatility
signal (t −7.1) is the same low-vol effect as daily `vol_20`/`vol_60` (t −7 to −16).

**Execution note:** this is a weekly signal with a daily entry. It is feasible (signal known
at week end, enter next open) but it does not improve the economics — the daily-volatility
book at h=5 is already net-negative (see `DAILY_ALPHA_REPORT.md`).

---

## 2. Daily IC conditioned on weekly trend state

Weekly state = `w_ma_dist_26 > 0` (weekly up) vs below. 20-session forward IC:

| daily feature | all | weekly_dn | weekly_up |
|---|---:|---:|---:|
| `beta_120` | −0.059 | −0.062 | −0.060 |
| `dist_hi_252` | 0.072 | 0.049 | **0.080** |
| `donch_pos_252` | 0.058 | 0.021 | **0.061** |
| `mom_120` | 0.023 | 0.023 | **−0.002** |
| `mom_20` | −0.005 | −0.033 | −0.010 |
| `vol_20` | −0.079 | −0.084 | −0.085 |
| `vol_60` | −0.093 | −0.089 | −0.105 |
| `wick_tail_10` | −0.079 | −0.075 | −0.083 |

Two clean readings:

- **Volatility and wick reversal are regime-indifferent.** They work in weekly up and weekly
  down states at essentially the same magnitude. This matches `MARKET_REGIME_RESEARCH.md`.
- **Momentum needs a trend, but the weekly trend filter is the wrong one.** `mom_120` IC is
  +0.023 overall but *−0.002* in weekly-up names. `dist_hi_252`/`donch_pos_252` do the
  opposite: they concentrate in weekly-up names. The filter would keep the wrong momentum and
  the right trend — which is what "52-week high" already is.

---

## 3. Weekly-gated daily books

Base books are daily top-10, h-session hold, cohort convention, 10 bps half-spread.
"Name:weekly_up/dn" restricts the candidate set to names in that weekly state (exposure shown).
"Timing:week30" scales the whole book to cash when the equal-weight index is below its own
30-week MA.

| book | variant | h | exposure | net bps | excess bps | excess t | ann % | Sharpe | maxDD % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `donch` | base | 60 | 1.00 | 635 | 244 | 5.03 | 25.3 | 0.96 | −26.8 |
| `donch` | name:weekly_up | 60 | 0.99 | 667 | 215 | 5.25 | 26.8 | 1.00 | −34.3 |
| `donch` | timing:week30 | 60 | 0.68 | 576 | 220 | 7.90 | 22.8 | 0.91 | −26.8 |
| `mom_120` | base | 60 | 1.00 | 541 | 168 | 1.68 | 18.0 | 0.64 | −44.9 |
| `mom_120` | name:weekly_up | 60 | 0.99 | 525 | 83 | 0.91 | 18.0 | 0.65 | −42.4 |
| `mom_120` | timing:week30 | 60 | 0.68 | 502 | 176 | 2.06 | 17.1 | 0.64 | −52.8 |
| `lowvol` | base | 60 | 1.00 | 509 | 136 | 2.83 | 19.8 | 0.84 | −37.6 |
| `lowvol` | timing:week30 | 60 | 0.68 | 407 | 80 | 1.56 | 15.7 | 0.75 | −37.1 |
| `wick_rev` | base | 60 | 1.00 | 370 | −3 | −0.07 | 12.8 | 0.58 | −47.6 |
| `wick_rev` | name:weekly_dn | 60 | 0.98 | 358 | 97 | 2.29 | 12.8 | 0.61 | −37.0 |
| `wick_rev` | timing:week30 | 60 | 0.68 | 314 | −13 | −0.30 | 11.6 | 0.61 | −36.7 |
| `donch` | base | 20 | 1.00 | 199 | 77 | 1.86 | 21.6 | 0.75 | −54.7 |
| `donch` | name:weekly_up | 20 | 0.99 | 132 | −34 | −0.94 | 14.0 | 0.62 | −46.8 |
| `donch` | timing:week30 | 20 | 0.67 | 163 | 58 | 1.52 | 17.2 | 0.67 | −54.0 |

Interpretation:

- **The 30-week market timer does not protect drawdowns.** It cuts exposure to 67–68 % but the
  max drawdown is unchanged or worse in 4 of 5 books. It reduces gross return roughly in
  proportion to time out of the market.
- **Name-level weekly confirmation is redundant for donch.** Donch is already a 52-week-high
  condition; requiring `ma_dist_26 > 0` removes 1 % of names and slightly worsens excess.
- **The only interesting interaction is wick_rev in weekly down names.** Excess moves from
  −3 bps (t −0.07) to +97 bps (t 2.29). That is directionally sensible (buying the least
  extended names during a weekly pullback) but it is a single post-hoc split, not a pre-
  registered gate, and the base book's annualised return does not improve.
- **No gated variant beats the ungated donch on risk-adjusted net.** The best Sharpe remains
  donch base/name:weekly_up at ~1.0.

---

## 4. Cross-timeframe agreement

Within-date Spearman rank correlation between the daily and weekly construction of the same
concept (264,947 eligible symbol-days):

| concept | daily feature | weekly feature | xs rank corr |
|---|---|---|---:|
| momentum | `mom_120` | `ret_26` | **0.949** |
| trend | `donch_pos_252` | `donch_52` | **0.900** |
| reversal proxy | `mom_20` | `ret_4` | 0.799 |
| volatility | `vol_20` | `vol_12` | 0.709 |
| gap | `gap_1_pct` | `gap_pct` | **0.031** |

The gap is the only concept that does *not* transfer across timeframes: a daily gap is a
microstructure event, a weekly gap is a different object. Everything else is the same signal
sampled at different frequencies. This is why the "multi-timeframe" layer cannot manufacture
independent alpha — it mostly re-measures the same cross-sectional ranking.

---

## 5. Monthly timeframe (separate, own bars)

Monthly panel: 57,202 rows / 538 symbols / 144 months; eligible 10,978 rows / 108 months /
277 symbols (median 94 names/month, median price Rs 71.4, median monthly value Rs 1.02 bn,
entry-unbuyable 0.05 %).

Monthly IC (95 cells = 19 features × 5 horizons). 48/95 |t|≥2, 32/95 BH-significant:

| feature | h=1 | h=3 | h=6 | h=12 |
|---|---:|---:|---:|---:|
| `vol_12` | −0.080 (−3.74) | −0.098 (−2.60) | −0.130 (−2.31) | **−0.184 (−2.45)** |
| `vol_6` | −0.074 (−3.55) | −0.098 (−2.85) | −0.108 (−2.14) | −0.149 (−2.18) |
| `donch_12` | +0.055 (2.72) | +0.108 (3.86) | +0.130 (3.48) | +0.120 (2.27) |
| `dist_high_12` | +0.065 (2.63) | +0.113 (2.91) | +0.147 (3.03) | +0.149 (2.00) |
| `range_pct` | −0.064 (−2.78) | −0.094 (−2.72) | −0.111 (−2.19) | −0.134 (−1.81) |
| `ma_dist_6` | +0.032 (1.34) | +0.038 (1.12) | +0.058 (1.41) | +0.081 (1.87) |
| `accel` | −0.050 (−2.64) | −0.079 (−3.13) | −0.075 (−2.49) | −0.061 (−1.72) |

Best monthly books (top-10, non-overlapping cohort, 10 bps half-spread, ADV-weighted excess):

| feature | h | net bps | excess bps | excess t | ann % | Sharpe | maxDD % | cohorts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ma_dist_6` | 12 | 2996 | 1258 | 1.37 | 19.8 | 0.49 | −22.1 | 9 |
| `range_pct` | 12 | 3565 | 1828 | 1.26 | 26.8 | 0.57 | −4.9 | 9 |
| `vol_12` | 12 | 3111 | 1373 | 1.38 | 24.5 | 0.64 | −7.4 | 9 |
| `donch_12` | 6 | 1212 | 502 | 1.26 | 19.7 | 0.66 | −23.3 | 18 |
| `range_pct` | 6 | 1303 | 594 | 1.14 | 23.2 | 0.80 | −29.1 | 18 |
| `donch_12` | 3 | 607 | 221 | 1.31 | 20.6 | 0.72 | −38.0 | 36 |
| `ma_dist_6` | 1 | 181 | 65 | 1.17 | 17.0 | 0.61 | −46.0 | 108 |

**How to read this:** the numbers are large but the sample is small. A 12-month hold gives 9
non-overlapping cohorts over 9 years; the excess t-statistics are 0.7–1.4, not 3–5. The
12-month `range_pct` Sharpe of 0.57 with maxDD −4.9 % looks attractive precisely because 9
observations cannot draw a realistic drawdown. Monthly confirms the same direction as daily
(low vol / trend / 12-month momentum) but does not add independent statistical evidence.

**Execution:** monthly rebalancing (12×/year, 58 bps round trip = ~700 bps/year drag on a
fully turning book) is feasible. But the monthly result is dominated by the same survivorship
and bull-regime caveats as daily, with fewer observations.

---

## 6. Synthesis

| timeframe | own-signal strength | independent of daily? | tradable after costs? | evidence quality |
|---|---|---|---|---|
| 15-minute | weak (IC −0.13, bps-scale) | yes (microstructure) | no | moderate (278 sessions) |
| daily | strong IC, weak economics | baseline | no at h≤20, marginal at h=60 | good (2,684 dates) |
| weekly | strong IC | **no** (0.71–0.95 rank corr) | no for weekly hold; daily entry of weekly signal = daily result | good (557 weeks) |
| monthly | strong IC | partially (slower) | plausible on paper, unproven | weak (108 months, 9 cohorts at h=12) |

**Bottom line:** the cross-section of PSX contains one slow, low-volatility / trend structure.
It is visible at daily, weekly and monthly sampling. Measuring it more often does not make it
more real, and the cost of acting on it more often makes it less profitable.

---

## 7. Reproduction

```powershell
python build_monthly.py
python run_monthly.py
python run_multitimeframe.py
```

Outputs: `monthly_panel.parquet`, `monthly_ic.csv`, `monthly_books.csv`,
`mtf_weekly_on_daily.csv`, `mtf_conditional.csv`, `mtf_gated_books.csv`,
`mtf_agreement.csv`, `mtf_meta.json`.
