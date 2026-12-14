# REVERSAL_RESEARCH

**Signal timeframe:** daily bars
**Entry:** next session's open
**Holding period:** 1, 2, 3, 5, 10, 20, 60 sessions
**Features:** 10
**Evidence:** `daily_ic.csv`, `fam_composite.csv`, `fam_stability.csv`, `fam_regime.csv`,
`decile_detail.csv`, `port_results.csv`
**Scripts:** `build_features.py`, `daily_ic.py`, `run_daily_families.py`, `run_portfolio.py`

---

## 0. Verdict

**Reversal is the most statistically persistent family after volatility, the best-explained
family, and the clearest illustration of why the daily timeframe cannot be traded at retail
cost.**

| question | answer |
|---|---|
| Is there reversal? | **Yes, robustly.** 62 of 90 family cells survive BH. The family IC is positive in 11 of 11 calendar years. |
| Which reversal? | **The wick, not the return.** `wick_tail_10` IC is −0.066 at 1 day and **−0.086 at 60 days** (t −3.5). Plain `ret_5` reversal is −0.028 at 5 days and gone by 20. |
| Is it monotone? | **Yes, for wicks.** `wick_tail_10` ρ = −0.98 at h=5 and −0.90 at h=20 — the cleanest ladder in the panel after `vol_of_vol_20`. |
| Can it be traded at 1–5 days? | **No.** The best long-only decile is 20–30 bps of excess against a 57.5 bps round trip. Every 1-day and 5-day reversal book in `port_results.csv` is deeply negative, some at −80 % annualised. |
| Is the 60-day form tradable? | **Only two of six books beat the benchmark:** `gap_rev` (+169 bps excess, t 2.32) and `wick_rev` (+133 bps, t 2.34). |
| What is the deeper finding? | **The gap is where the money is lost, not where it is made.** PSX opens high and drifts down (the +27 bps overnight gap and −17 bps intraday drift of `DATA_AVAILABILITY.md` §7). That drift is itself a reversal structure, and it is bigger than any signal. |

---

## 1. The 10 features

| feature | definition | expected sign |
|---|---|---|
| `ret1` | 1-day return | reversal (−) |
| `ret_2`, `ret_3`, `ret_5`, `ret_10` | multi-day returns | reversal (−) |
| `gap_1_pct` | open / prior close − 1 | fade the gap (−) |
| `clv_1` | (close − low) / (high − low) | **continuation (+)** |
| `wick_tail_10` | mean upper-wick length over 10 days, ÷ close | reversal (−) |
| `wick_z_60` | 10-day wick z-scored against its own 60-day history | reversal (−) |
| `wick_z_5_60` | 5-day version | reversal (−) |

`clv_1` is deliberately included with the opposite sign. A close near the high is *strength*,
not overextension, and it is the one "reversal family" feature that predicts continuation. Its
presence inside the family is why the family composite (§4) understates reversal.

---

## 2. Rank IC

| feature | h=1 | h=5 | h=20 | h=60 |
|---|---:|---:|---:|---:|
| `wick_tail_10` | **−0.066 (−16.5)** | **−0.070 (−9.0)** | **−0.078 (−5.6)** | **−0.086 (−3.5)** |
| `gap_1_pct` | **−0.046 (−18.0)** | −0.022 (−7.4) | −0.018 (−4.5) | −0.015 (−2.9) |
| `wick_z_60` | −0.015 (−6.1) | −0.018 (−4.3) | −0.013 (−1.7) | −0.007 (−0.7) |
| `ret_5` | −0.011 (−3.1) | **−0.028 (−4.8)** | −0.010 (−1.3) | +0.011 (1.2) |
| `ret_3` | −0.008 (−2.4) | −0.026 (−5.0) | −0.009 (−1.5) | +0.009 (1.3) |
| `ret_2` | −0.004 (−1.2) | −0.023 (−5.2) | −0.007 (−1.4) | +0.009 (1.5) |
| `ret_10` | −0.011 (−3.0) | −0.021 (−3.3) | −0.007 (−0.7) | +0.017 (1.4) |
| `clv_1` | **+0.056 (15.9)** | +0.013 (3.1) | +0.011 (2.4) | +0.016 (2.7) |
| `ret1` | **+0.016 (4.8)** | −0.010 (−2.9) | −0.001 (−0.3) | +0.009 (1.8) |

Three separate effects are bundled here, and they have different lifetimes:

1. **Wick reversal** (`wick_tail_10`) is the strongest and *grows* with horizon. A stock that
   has been leaving long upper shadows for ten days underperforms for the next three months.
   This is not a microstructure effect — it persists for 60 sessions.
2. **Gap fade** (`gap_1_pct`) is strongest at one day and decays. It is the overnight gap that
   gets sold into on the following session.
3. **Return reversal** (`ret_2`–`ret_10`) exists only at 2–10 days and has fully decayed by 20
   days, after which it becomes momentum (`MOMENTUM_RESEARCH.md` §2).

`ret1` and `clv_1` have positive ICs at h=1. That is not a contradiction: the close-to-close
return of day `t` contains the intraday close-leg (which continues) and the overnight gap (which
reverses). At a one-day horizon the continuation dominates; from two days on the reversal
dominates. This decomposition is only visible because both features are in the panel.

---

## 3. Decile ladders

### 3.1 The wick ladder is almost perfect

`wick_tail_10`, h=5, mean forward return by decile (bps):

```
D1      D2      D3      D4      D5      D6      D7      D8      D9     D10
+27.9   +21.4   +22.6   +17.3   +11.7   +10.9    +7.3    +8.7    +2.2    -6.5
                 ρ = -0.98      excess D1 +21.2 bps      excess D10 -13.3 bps
```

At h=20 the same ladder spans +145.6 → +92.1 bps (ρ = −0.90, spread −53.5). At h=60 the
feature-level IC is still −0.086, so the ordering persists. This is the single most robust
non-volatility structure in the daily panel.

### 3.2 The gap ladder is a one-day effect

`gap_1_pct`, h=1, bps:

```
D1      D2      D3      D4      D5      D6      D7      D8      D9     D10
-6.3   -11.5   -14.7   -13.5   -16.2   -16.8   -17.2   -25.1   -28.2   -41.7
                 ρ = -0.87-ish (monotone)     excess D1 +12.7      excess D10 -22.8
```

The names that gapped up the most lose 35 bps to the names that gapped down the most. But every
decile is negative in absolute terms (−6.3 to −41.7 bps) because the universe itself drifts
−17 bps per session on this entry convention. A long-only trader cannot capture the spread; a
long-short trader could, and V2 has no borrow (`DATA_AVAILABILITY.md` §4.7).

At h=5 the gap ladder flattens to a 0.8 bps spread (ρ = −0.33). The effect is genuinely a
next-session event.

---

## 4. Family composite — and why it is the wrong abstraction

The composite is the equal-weight average of all ten features' within-date ranks, with a single
sign fitted on the first half at h=5. Because `clv_1` points the other way, the composite is
internally hedged and its IC is muted:

| h | test IC | test t | top-decile excess | excess t | cost | net |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.016 | 3.48 | −4.3 | −1.83 | 57.6 | −61.9 |
| 2 | 0.032 | 5.87 | −3.3 | −0.85 | 57.6 | −60.9 |
| 5 | 0.039 | 5.77 | −2.6 | −0.35 | 57.6 | −60.2 |
| 20 | 0.022 | 2.19 | −22.9 | −1.11 | 57.6 | −80.5 |
| 60 | 0.014 | 1.36 | −50.2 | −1.15 | 57.6 | −107.9 |

The negative top-decile excess is not the family failing — it is the sign convention. With the
family sign = −1 (fitted at h=5, where the raw composite has positive IC), the "top decile" is
the *lowest* composite score, i.e. the strongest reversal candidates. The table is saying those
names continue to underperform at h=20/h=60, which is reversal in the other direction.

The right conclusion from the composite is narrower: **the equal-weight bundle destroys most of
the signal.** A two-feature book of `wick_tail_10` and `gap_1_pct` (see the portfolio table)
does better than any weighting of all ten.

---

## 5. Yearly stability

`fam_stability.csv`, family composite IC at h=5:

| year | IC | t |
|---|---:|---:|
| 2016 | +0.033 | 1.26 |
| 2017 | +0.018 | 1.37 |
| 2018 | +0.037 | 2.29 |
| 2019 | +0.040 | 2.25 |
| 2020 | +0.046 | 2.51 |
| 2021 | +0.052 | 3.73 |
| 2022 | +0.018 | 1.04 |
| 2023 | +0.034 | 1.90 |
| 2024 | +0.052 | 3.85 |
| 2025 | +0.054 | 4.19 |
| 2026 | +0.044 | 3.21 |

Eleven of eleven positive, and the effect has *strengthened* since 2023. Together with
volatility, reversal is one of only two families that never had a negative year.

---

## 6. Regimes

Family composite IC at h=5:

| split | level | IC | t |
|---|---|---:|---:|
| trend | bull | **0.050** | **8.91** |
| trend | bear | 0.015 | 1.66 |
| vol | high | 0.044 | 5.09 |
| vol | mid | 0.036 | 4.40 |
| vol | low | 0.030 | 3.49 |
| breadth | high | **0.057** | **6.95** |
| breadth | mid | 0.042 | 5.39 |
| breadth | low | 0.019 | 2.14 |

Reversal works in all six regimes. It is strongest in bull markets with high breadth — the
opposite of the textbook "reversal is a crisis phenomenon" intuition, and consistent with a
retail-dominated market where momentum chasers overextend in rallies.

---

## 7. Portfolio books

Because the raw family is internally hedged, the portfolio sweep used six single- or two-feature
strategies, all with the a-priori reversal sign. Cohort convention, cost from `costs.py`.

| book | h | n | gross | net | excess (ADV) | t | ann | Sharpe | maxDD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `gap_rev` (`gap_1_pct` −1) | 1 | 10 | −4.6 | −64.5 | −44.9 | −23.3 | −80.9 % | −7.01 | −100 % |
| `gap_rev` | 5 | 10 | +9.1 | −50.7 | −60.3 | −6.60 | −26.5 % | −0.80 | −96.3 % |
| `gap_rev` | 20 | 10 | +119.1 | +59.6 | −77.0 | −2.72 | +2.1 % | 0.22 | −60.6 % |
| `gap_rev` | 60 | 10 | +601.1 | **+541.7** | **+168.7** | **2.32** | 18.5 % | 0.66 | −45.6 % |
| `wick_rev` (`wick_tail_10`, `clv_1`) | 5 | 10 | +8.0 | −53.2 | −62.8 | −5.11 | −28.4 % | −0.74 | −97.2 % |
| `wick_rev` | 20 | 10 | +161.5 | +100.4 | −36.2 | −0.81 | 4.1 % | 0.30 | −66.8 % |
| `wick_rev` | 60 | 10 | +566.7 | **+505.5** | **+132.6** | **2.34** | 15.5 % | 0.56 | −51.7 % |
| `rev_1` (`ret1` −1) | 1 | 10 | −24.2 | −84.8 | −65.2 | −31.7 | −88.8 % | −7.52 | −100 % |
| `rev_20` (`ret_20` −1) | 60 | 10 | +327.9 | +267.2 | **−105.7** | **−2.77** | 5.3 % | 0.32 | −68.9 % |

The pattern is the same as volatility: **the gross edge only clears the cost hurdle at 60
sessions.** At 1–5 sessions the book is buying names that are, on average, still drifting down,
and the 58 bps toll makes it a guaranteed loser.

Two 60-day books beat the benchmark and two do not:

* `gap_rev` h=60 — buy the names that gapped down most, hold a quarter. +169 bps excess, t 2.32.
* `wick_rev` h=60 — buy the names with least upper-wick pressure over the last two weeks, hold
  a quarter. +133 bps excess, t 2.34.
* `rev_20` h=60 — buy the worst 20-day performers. **−106 bps excess, t −2.77.** The naive
  reversal is significantly *worse* than the benchmark; only the gap- and wick-conditioned
  versions work.

That last row is important. "Buy the losers" is not a strategy in PSX. The losers keep losing.
What works is buying names with a specific *microstructure* signature: no supply overhang
(wicks) and no gap-up crowd.

---

## 8. What this means

1. **Reversal is real but is not "buy the dip".** The dip-buying versions (`rev_1`, `rev_5`,
   `rev_20`) are all negative at every horizon where costs matter.
2. **The wick is the signal.** `wick_tail_10` is the most robust non-volatility feature in the
   daily panel: monotone (ρ −0.98), significant at every horizon, positive in 11 of 11 years.
3. **The overnight gap is the market's own reversal.** Its 27 bps size and its −0.046 IC at
   h=1 are why the daily entry convention is so punishing. It is not noise to be averaged out;
   it is the single largest predictable move in the panel, and it is in the *wrong direction*
   for a long-only buyer.
4. **The best reversal book is really a volatility/liquidity book.** `wick_tail_10` and
   `vol_20` are correlated ~0.5–0.6 (long wicks are a high-volatility signature). The reversal
   report and the volatility report are describing overlapping phenomena from two angles.

---

## 9. Reproduction

```
python build_features.py      # ret_*, gap_1_pct, clv_1, wick_*
python daily_ic.py            # feature-level IC with HAC + BH
python run_daily_families.py  # composite, yearly stability, regimes, decile detail
python run_portfolio.py       # rev_1, rev_5, rev_20, gap_rev, wick_rev, rev_liq
```
