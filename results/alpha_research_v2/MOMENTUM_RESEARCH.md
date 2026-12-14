# MOMENTUM_RESEARCH

**Signal timeframe:** daily bars
**Entry:** next session's open
**Holding period:** 1, 2, 3, 5, 10, 20, 60 sessions
**Features:** 16, all price-based
**Evidence:** `daily_ic.csv`, `fam_composite.csv`, `fam_stability.csv`, `fam_regime.csv`,
`decile_detail.csv`, `port_results.csv`
**Scripts:** `build_features.py`, `daily_ic.py`, `run_daily_families.py`, `run_portfolio.py`

---

## 0. Verdict

**Daily momentum is not a signal at all at short horizons, becomes a weak signal at 120–252-day
lookbacks, and the only book that makes money at 60 days is the strongest full-sample result in
the programme and the *least* trustworthy one out of sample.**

| question | answer |
|---|---|
| Does 5–20-day momentum predict anything? | **Backwards.** `mom_5` IC at h=1 is −0.011 (t −3.08), `mom_20` at h=5 is −0.015 (t −2.29). Short-horizon "momentum" is reversal with a different name. |
| Does 120–252-day momentum predict anything? | **Yes, weakly.** `mom_120` IC at h=60 is +0.060 (t 2.41); `mom_252` is +0.040 at h=20 (t 2.60). |
| Is the best book profitable? | **In sample, dramatically.** `mom_20` h=60 n=10: +770 bps gross, +710 net, +337 excess (t 3.74), 22.8 % p.a., Sharpe 0.65. |
| Does it survive walk-forward? | **No.** Fold 1 (2015–2018) is −144 bps net and +6 bps excess. The entire edge is 2019 onward. |
| Why? | **Lookback lag plus survivorship.** A 20-day lookback used to select a 60-day hold means the signal is stale by the time the position is on; what it is really buying is the set of names that were rising in a market that only goes up in this store. |

The honest one-line summary: **what passes for momentum in PSX daily data is a 60-day
winner-selection rule that works only because the sample survives.**

---

## 1. The 16 features

| group | features |
|---|---|
| raw lookbacks | `mom_5`, `mom_10`, `mom_20`, `mom_60`, `mom_120`, `mom_252`, `ret_10`, `ret_20`, `ret_60`, `ret_120`, `ret_252` |
| exclusion momentum | `mom_20_ex5` (20-day return skipping the last 5), `mom_60_ex5`, `mom_120_ex20` |
| shape | `mom_accel_20` (5-day minus 20-day average return), `mom_diff_20_60` (20-day minus 60-day) |

`ret_*` and `mom_*` at the same lookback are near-duplicates by construction; they are kept
because the two definitions (simple return vs. log/summed) rank slightly differently in the
presence of extreme moves, and the duplicates are a free robustness check.

---

## 2. Rank IC — the sign flips with horizon

| feature | h=1 | h=5 | h=20 | h=60 |
|---|---:|---:|---:|---:|
| `mom_5` | **−0.011 (−3.08)** | **−0.028 (−4.81)** | −0.010 (−1.33) | +0.011 (1.25) |
| `mom_10` | −0.011 (−2.98) | −0.021 (−3.28) | −0.007 (−0.70) | +0.017 (1.41) |
| `mom_20` | −0.009 (−2.58) | −0.015 (−2.29) | −0.001 (−0.06) | +0.027 (1.90) |
| `mom_60` | −0.004 (−0.98) | −0.002 (−0.21) | +0.016 (1.23) | +0.036 (1.72) |
| `mom_120` | +0.001 (0.27) | +0.009 (1.18) | +0.029 (**2.03**) | +0.060 (**2.41**) |
| `mom_252` | +0.008 (2.25) | +0.018 (**2.47**) | +0.040 (**2.60**) | +0.057 (**2.09**) |
| `mom_20_ex5` | −0.000 (−0.04) | +0.002 (0.26) | +0.008 (0.71) | +0.028 (**2.22**) |
| `mom_120_ex20` | +0.009 (2.64) | +0.020 (**2.72**) | +0.035 (**2.52**) | +0.059 (**2.52**) |
| `mom_accel_20` | −0.009 (−2.59) | −0.022 (−3.98) | −0.013 (−2.07) | −0.004 (−0.82) |

This single table is the momentum story in PSX:

* **1–20 days: reversal.** Every short lookback has a negative IC, and it gets more negative as
  the holding period grows to 5 days.
* **60 days: the crossover.** `mom_20` turns positive, `mom_60` turns positive. Nothing is
  significant yet.
* **120–252 days: momentum.** `mom_120` and `mom_252` are the only features with positive,
  significant IC, and they need a 20–60-day hold to show it.

Two useful controls:

* `mom_120_ex20` (skip the most recent month) is the **strongest momentum feature in the
  panel** at long horizons — +0.059 at h=60, t 2.52, slightly better than plain `mom_120`.
  Skipping the last month removes the short-term reversal contamination, exactly as the
  academic literature predicts. It is the only "sophisticated" momentum variant that survives
  contact with the data.
* `mom_accel_20` is negative at every horizon. Acceleration is a reversal signal, not a
  momentum signal, and it is the feature most likely to be misused by a naive implementation.

---

## 3. Decile ladder — `mom_60` at 20 days

Mean forward return by decile of `mom_60`, h=20, bps:

```
D1      D2      D3      D4      D5      D6      D7      D8      D9     D10
+98.3   +89.0   +97.4   +94.6  +107.6  +110.2  +104.0  +120.3  +129.7  +141.3
                 ρ = +0.79      excess D1 -4.2 bps      excess D10 +38.9 bps
```

Monotone-ish but not clean: D1 and D2 are within noise of each other, and most of the spread
comes from the top three deciles. This is a "winners keep winning" effect concentrated in a
third of the cross-section, not a smooth gradient. The bottom decile is **not** the loser — it
returns +98 bps, roughly the universe average. That asymmetry matters: a long-only momentum
book is betting on the top tail, not against the bottom tail.

At h=5 the same ladder is nearly flat (`mom_60` ρ = +0.72, spread +10.2 bps), which is why
every short-horizon momentum book in `port_results.csv` loses.

---

## 4. Family composite and the sign quirk

`run_daily_families.py` chooses one sign per family on the first half of the sample at **h=5**
and never revisits it. For momentum that sign is **−1**, because at h=5 the family is a
reversal family. The composite is therefore a *negative* momentum score, and its
`fam_composite.csv` rows must be read with that in mind:

| h | train IC | test IC | test t | top-decile excess | excess t | cost | net |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.001 | 0.007 | 1.27 | −2.6 | −1.10 | 58.0 | −60.6 |
| 5 | 0.007 | 0.009 | 0.89 | −2.5 | −0.23 | 58.0 | −60.5 |
| 20 | −0.013 | −0.012 | −0.65 | −40.4 | −0.94 | 58.0 | −98.4 |
| 60 | −0.044 | **−0.050** | **−1.79** | −169.5 | −1.53 | 58.0 | −227.5 |

Read literally, this says the *reverse-momentum* book loses 227 bps at 60 days, i.e. plain
long momentum earns roughly +170 bps of top-decile excess at 60 days — consistent with the
feature-level ICs. That is the whole momentum edge, and it is worth less than 3× the round-trip
cost even before survivorship.

The lesson is methodological: **a family-wide sign chosen at one horizon is the wrong
abstraction for momentum.** Momentum is a different signal at 5 days and at 252 days, and
collapsing it to one sign destroys the part that works. The feature-level table in §2 is the
correct view.

---

## 5. Yearly stability

`fam_stability.csv`, family composite (reverse-momentum) IC at h=5:

| year | IC | t |
|---|---:|---:|
| 2016 | +0.078 | 2.53 |
| 2017 | −0.003 | −0.14 |
| 2018 | −0.022 | −0.72 |
| 2019 | −0.015 | −0.39 |
| 2020 | +0.041 | 2.07 |
| 2021 | +0.022 | 0.97 |
| 2022 | **−0.049** | −1.67 |
| 2023 | +0.007 | 0.31 |
| 2024 | +0.004 | 0.25 |
| 2025 | +0.031 | 2.26 |
| 2026 | +0.052 | 2.86 |

Seven positive years, four negative, and the sign alternates year by year (2018–2019 negative,
2020–2021 positive, 2022 negative, 2025–2026 positive). The four negative years cluster around
the 2018 bear market and the 2022 drawdown. Momentum is a factor with a time-varying premium,
not a stable edge — it is the family most likely to look profitable in a backtest and disappear
live, which is precisely what the walk-forward shows.

---

## 6. Regimes

Family composite IC at h=5, sign-corrected (positive = the family works):

| split | level | IC | t |
|---|---|---:|---:|
| trend | bull | **0.018** | **2.74** |
| trend | bear | −0.002 | −0.12 |
| vol | high | **0.045** | **3.19** |
| vol | mid | −0.003 | −0.25 |
| vol | low | −0.015 | −1.34 |
| breadth | high | **0.037** | **3.69** |
| breadth | low | 0.002 | 0.12 |
| breadth | mid | −0.001 | −0.13 |

Momentum only works in a bull market with high volatility and high breadth. That is a
*description of 2023–2026 PSX*, not a general property. It is also the reason the walk-forward
fold that spans 2015–2018 (a bear/choppy period) went to cash.

---

## 7. Portfolio books

Top-`n` `mom_20` book, cohort convention, net of `costs.py` at 10 bps half-spread:

| h | n | gross | net | excess (ADV) | t | ann | Sharpe | maxDD | break-even |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 10 | −22.8 | −83.0 | −63.4 | −26.4 | −88.2 % | −7.6 | −99.5 % | −22.8 |
| 5 | 10 | +13.8 | −46.4 | −56.0 | −4.0 | −25.5 % | −0.68 | −96.5 % | +13.8 |
| 20 | 10 | +180.8 | +120.5 | −16.1 | −0.4 | +7.4 % | 0.38 | −64.6 % | +180.8 |
| 60 | 10 | **+769.7** | **+709.6** | **+336.7** | **3.74** | 22.8 % | 0.65 | −52.1 % | +769.7 |
| 60 | 20 | +599.6 | +539.8 | +166.9 | 3.51 | 17.5 % | 0.60 | −35.7 % | +599.6 |

Fold-by-fold, `mom_20` h=60 n=10 (three roughly equal chronological folds):

| fold | years | ann | Sharpe | maxDD | net | excess | excess t |
|---|---:|---:|---:|---:|---:|---:|---:|
| fold 1 | 3.57 | −9.8 % | −0.21 | −52.1 % | −144.0 | +6.2 | 0.11 |
| fold 2 | 3.57 | +23.9 % | 0.62 | −29.3 % | +758.8 | +437.8 | 6.79 |
| fold 3 | 3.33 | +69.0 % | 1.35 | −27.2 % | +1571.5 | +582.6 | 3.10 |

**Fold 1 loses money.** The full-sample annualised 22.8 % is the average of −10 %, +24 % and
+69 %. The fold structure is also a bull-market detector: fold 1 contains the 2018 bear market,
folds 2–3 contain the 2020–2026 bull run.

Longer-lookback books do worse, not better, which is the opposite of what the IC table
suggests:

| book (h=60) | net | excess | t |
|---|---:|---:|---:|
| `mom_20` n=10 | +710 | +337 | 3.74 |
| `mom_20` n=20 | +540 | +167 | 3.51 |
| `mom_252` n=20 | +419 | +46 | 0.64 |
| `mom_60` n=10 | +374 | +1 | 0.02 |

`mom_252` has the better IC and the worse book. The reason is concentration: the top-10
`mom_252` book is dominated by the handful of names that have been rising for a year, which in
this store are the largest survivors. It is a size bet, and the ADV-weighted benchmark already
holds those names. `mom_20` at h=60 accidentally holds a more diversified, less-crowded set.

---

## 8. What this means

1. **"Momentum" in a daily panel is three different things.** At 5 days it is reversal. At 20
   days it is noise. At 120–252 days with a 20–60-day hold it is a weak size-and-survivorship
   proxy.
2. **The kill signal is fold 1.** Any momentum claim that does not include a pre-2019 window is
   not a claim about momentum; it is a claim about 2019–2026 PSX.
3. **Do not use a family-wide sign for momentum.** The factor's sign is horizon-dependent; the
   composite construction in `run_daily_families.py` is deliberately naive and it shows why the
   naive version fails.
4. **The best momentum implementation in the whole programme is not called momentum.** It is
   `donch` — 252-day Donchian position, ranked, held 60 days. It is the same idea expressed as
   a bounded [0, 1] position instead of an unbounded return, and it is more stable
   (full-sample net +626, excess +254, t 5.51; see `PORTFOLIO_RESEARCH.md`). That is evidence
   that the *boundedness* of the signal, not the lookback, is doing the work.

---

## 9. Reproduction

```
python build_features.py      # mom_* features
python daily_ic.py            # feature-level IC with HAC + BH
python run_daily_families.py  # composite, yearly stability, regimes
python run_portfolio.py       # mom_20 / mom_60 / mom_252 books
python run_walkforward.py     # purged walk-forward (chooses donch, not mom_20)
```
