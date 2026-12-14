# VOLATILITY_RESEARCH

**Signal timeframe:** daily bars
**Entry:** next session's open (total-return basis)
**Holding period:** 1, 2, 3, 5, 10, 20, 60 sessions
**Features:** 13, all computed from daily OHLC only
**Evidence:** `daily_ic.csv`, `fam_composite.csv`, `fam_stability.csv`, `fam_regime.csv`,
`decile_detail.csv`, `port_results.csv`
**Scripts:** `build_features.py`, `daily_ic.py`, `run_daily_families.py`, `run_portfolio.py`

---

## 0. Verdict

**Volatility is the single strongest and most persistent statistical signal in the entire V2
dataset, and it is still not a standalone long-only daily alpha.**

| question | answer |
|---|---|
| Is the relationship real? | **Yes, emphatically.** 90 of 117 family × horizon cells survive BH at q < 0.05. Mean IC is negative at every horizon, with mean \|t\| of 11.1 at h=1 falling to 2.7 at h=60. |
| Is it stable? | **Yes.** The *sign* is right in 11 of 11 calendar years (2016–2026). The weakest year (2020) is still +0.007; the strongest (2016) is +0.118. |
| Is it monotone? | **Partly.** `range_5_pct` is monotone at ρ = −0.88 over 5-day deciles and `vol_of_vol_20` at ρ = −0.95/−0.94 over 1- and 20-day deciles. The middle deciles are noisy. |
| Is it tradable at 1–5 days? | **No.** The best long-only decile earns +14 to +25 bps of *excess* return against a 57.5 bps round trip. |
| Is it tradable at 60 days? | **Marginally.** The low-vol top-10 book at h=60 nets +509 bps with +136 bps excess (t 2.83), Sharpe 0.84, max drawdown −37.6 %. |
| What is it, really? | **A risk/liquidity statement, not an alpha.** High-volatility names in PSX are the small, illiquid, retail-crowded names; they lose. The effect is a repricing of risk, which is already embedded in the benchmark. |

This is the family the whole V2 programme keeps rediscovering: it is the same signal whether it
is built as `vol_20`, `atr_5_pct`, `range_20_pct`, `bbw_20` or realised variance from intraday
bars (`INTRADAY_ALPHA_REPORT.md` §3). That convergence is the strongest evidence in the dataset
that *something* is there — and the portfolio section is the strongest evidence that the
something is not harvestable long-only at retail cost.

---

## 1. The 13 features

| feature | definition |
|---|---|
| `vol_10`, `vol_20`, `vol_60` | standard deviation of daily total-return returns |
| `atr_5_pct`, `atr_14_pct` | average true range ÷ close |
| `bbw_20` | Bollinger band width (20-day, 2σ) ÷ mid-band |
| `vol_ratio_20_60` | `vol_20 / vol_60` (volatility term structure) |
| `vol_of_vol_20` | 20-day standard deviation of the 5-day rolling volatility |
| `vr_20`, `vr_60` | variance ratio (20- and 60-day) |
| `range_5_pct`, `range_20_pct` | mean of (high−low)/close |
| `range_ratio_5_20` | `range_5_pct / range_20_pct` |

All are level features: the cross-section is ranked each date, so the absolute scale does not
matter. Both tails were tested; the a-priori direction is **short high volatility**, chosen from
the first half of the sample and never revisited.

---

## 2. Rank IC by feature and horizon

Spearman rank IC per date, HAC t with lag = horizon, 2,614 dates for the full-history features.

| feature | h=1 | h=5 | h=20 | h=60 |
|---|---:|---:|---:|---:|
| `range_5_pct` | **−0.077 (−17.7)** | **−0.076 (−9.3)** | −0.076 (−5.1) | −0.087 (−3.4) |
| `vol_60` | **−0.076 (−16.0)** | **−0.076 (−8.1)** | −0.092 (−5.1) | **−0.107 (−3.2)** |
| `atr_5_pct` | −0.076 (−17.4) | −0.073 (−8.9) | −0.073 (−4.7) | −0.089 (−3.3) |
| `range_20_pct` | −0.075 (−16.2) | −0.075 (−8.2) | −0.088 (−5.1) | −0.102 (−3.3) |
| `atr_14_pct` | −0.072 (−15.5) | −0.067 (−7.3) | −0.080 (−4.6) | −0.100 (−3.3) |
| `vol_20` | −0.066 (−14.7) | −0.063 (−7.3) | −0.078 (−4.6) | −0.097 (−3.4) |
| `vol_10` | −0.063 (−15.3) | −0.061 (−7.8) | −0.064 (−4.2) | −0.084 (−3.3) |
| `vol_of_vol_20` | −0.047 (−13.5) | −0.051 (−7.5) | −0.071 (−5.6) | −0.092 (−4.9) |
| `bbw_20` | −0.052 (−12.6) | −0.042 (−5.4) | −0.039 (−2.5) | −0.057 (−2.3) |
| `vr_20` | +0.010 (3.7) | −0.002 (−0.3) | −0.017 (−1.9) | −0.017 (−1.6) |
| `vol_ratio_20_60` | −0.008 (−3.0) | −0.007 (−1.3) | −0.005 (−0.5) | −0.009 (−0.9) |

Two shapes are visible:

1. **Level volatility is monotone in horizon.** `vol_60` goes −0.076 at one day to −0.107 at
   60 days. The t-statistic falls with horizon only because overlapping windows reduce the
   effective sample; the point estimate *grows*.
2. **Volatility term structure is worthless.** `vol_ratio_20_60` and `range_ratio_5_20` are
   within noise of zero. Whether volatility is rising or falling tells you nothing; the level
   tells you everything. This rules out the "volatility expansion" story that motivates most
   technical trading.

---

## 3. Decile ladders

### 3.1 Range at 5 days — the cleanest monotone ladder

`range_5_pct`, h=5, mean forward return by decile (bps), full sample:

```
D1      D2      D3      D4      D5      D6      D7      D8      D9     D10
+31.5   +24.3   +21.9   +17.4   +17.0   +14.2   +13.6    +8.8    +6.1    -0.4
                 ρ = -0.88      excess D1 +24.7 bps      excess D10 -7.2 bps
```

The ladder is not a fat left tail — it is a *slide*. Almost every step is in the right
direction, which is what makes the family credible and what distinguishes it from the
momentum family (`MOMENTUM_RESEARCH.md` §§3–4).

### 3.2 Vol-of-vol at 20 days — the strongest ladder in the dataset

`vol_of_vol_20`, h=20, bps:

```
D1      D2      D3      D4      D5      D6      D7      D8      D9     D10
+139.6  +151.4  +119.1   +98.1  +100.2  +104.9   +96.7   +90.6   +67.2   +52.9
                 ρ = -0.94
```

A near-perfect ordering from +140 bps to +53 bps over 20 sessions, on 2,614 dates. Nothing else
in the daily panel produces a ladder this clean at a 20-day horizon.

### 3.3 The same ladder at h=1 is uniformly negative

`vol_20`-like features at h=1 put **every** decile between −11 and −29 bps. That is not a
signal failure — it is the entry convention. The eligible universe returns −17 bps per session
from the next open to the close (`DATA_AVAILABILITY.md` §7). Only the *ordering* is
informative, which is why every table in this report quotes excess over the universe next to
the raw mean.

---

## 4. The family composite

All 13 features ranked within date, averaged, one family sign fitted on the first half only
(`run_daily_families.py`). Out-of-sample half is 2019-10 onward. Excess is over the
equal-weight eligible universe on the same entry convention.

| h | train IC | train t | test IC | test t | test 95 % CI | top-decile excess | excess t | cost | net |
|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| 1 | 0.063 | 8.6 | **0.086** | **14.4** | 0.073 … 0.098 | +17.1 | 7.35 | 57.5 | **−40.4** |
| 2 | 0.059 | 6.5 | 0.086 | 11.1 | 0.070 … 0.101 | +19.9 | 4.42 | 57.5 | −37.6 |
| 3 | 0.062 | 5.8 | 0.087 | 9.5 | 0.070 … 0.105 | +22.4 | 3.40 | 57.5 | −35.1 |
| 5 | 0.066 | 4.9 | 0.090 | 7.8 | 0.066 … 0.112 | +25.1 | 2.36 | 57.5 | −32.4 |
| 10 | 0.068 | 3.6 | 0.098 | 6.3 | 0.065 … 0.127 | +28.3 | 1.51 | 57.5 | −29.2 |
| 20 | 0.077 | 2.9 | 0.116 | 5.8 | 0.073 … 0.152 | +49.1 | 1.37 | 57.5 | −8.4 |
| 60 | 0.090 | 2.2 | **0.147** | **4.7** | 0.075 … 0.189 | **+176.6** | 1.67 | 57.5 | **+119.1** |

The composite IC *rises* with horizon (0.086 → 0.147) and the net flips sign at 60 days. This
is the only family × horizon cell in the whole daily programme with a positive net expectancy,
and it is the mechanism behind the `lowvol` portfolio book discussed below.

Note the CI on the top-decile excess at h=60: the point estimate is +176.6 bps but the excess
t is only 1.67. The IC is highly significant; the *book* is not, because a 10-name book has
enormous idiosyncratic variance and the benchmark has its own path.

---

## 5. Yearly stability

`fam_stability.csv`, family composite IC at h=5, one row per calendar year:

| year | IC | t | dates |
|---|---:|---:|---:|
| 2016 | 0.118 | 2.14 | 43 |
| 2017 | 0.070 | 2.65 | 247 |
| 2018 | 0.059 | 2.01 | 244 |
| 2019 | 0.105 | 2.71 | 220 |
| 2020 | **0.007** | 0.27 | 249 |
| 2021 | 0.084 | 2.71 | 246 |
| 2022 | 0.091 | 2.51 | 248 |
| 2023 | 0.046 | 1.89 | 244 |
| 2024 | 0.090 | 5.28 | 244 |
| 2025 | 0.111 | 4.93 | 246 |
| 2026 | 0.116 | 6.22 | 220 |

Eleven of eleven years positive. Only 2020 is statistically indistinguishable from zero — the
COVID crash-and-rebound year, when volatility ranking was dominated by the March 2020
discontinuity. 2016 has only 43 dates because the eligible panel starts in January 2016.

For comparison, the momentum family is positive in 7 of 11 years, reversal 11 of 11, relative
10 of 11, and structure only 4 of 11. Volatility and reversal are the two families that never
had a bad year.

---

## 6. Regimes

Family composite IC at h=5, split three ways (`fam_regime.csv`). 1,581 bull dates, 896 bear
dates; volatility, breadth and trend terciles.

| split | level | IC | t |
|---|---|---:|---:|
| trend | bull | 0.087 | 9.52 |
| trend | bear | **0.051** | **2.76** |
| vol | low | **0.109** | **8.15** |
| vol | mid | 0.075 | 5.30 |
| vol | high | 0.045 | 2.66 |
| breadth | high | 0.090 | 6.47 |
| breadth | mid | 0.105 | 7.64 |
| breadth | low | 0.037 | 2.28 |

It works everywhere, and it works *best* when the market is calm and trending (low volatility,
mid breadth). That is the opposite of a stress signal: the high-volatility names underperform
most when the market is quiet and least when everyone is already in distress. This is the
behaviour of a risk premium being repriced slowly, not of a panic indicator.

---

## 7. Portfolio books

`lowvol` = top-10/20 names on `vol_20` ranked ascending, re-formed every session, held `h`
sessions, cohort convention, cost from `costs.py` at half-spread 10 bps. Excess is over the
ADV-weighted eligible universe.

| h | n | gross | cost | net | excess (ADV) | t | ann | Sharpe | maxDD | break-even |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 10 | −8.0 | 58.1 | −66.1 | −46.5 | −22.9 | −81.4 % | −12.3 | −100 % | −8.0 |
| 5 | 10 | +18.3 | 58.1 | −39.8 | −49.4 | −5.2 | −19.6 % | −1.07 | −90.6 % | +18.3 |
| 20 | 10 | +128.0 | 58.2 | +69.8 | −66.8 | −1.5 | +6.5 % | 0.39 | −46.6 % | +128.0 |
| 60 | 10 | +567.3 | 58.1 | **+509.2** | **+136.3** | **2.83** | 19.8 % | 0.84 | −37.6 % | +567.3 |
| 60 | 20 | +519.8 | 58.1 | +461.7 | +88.8 | 2.49 | 17.4 % | 0.75 | −32.8 % | +519.8 |

The pattern is unambiguous: the *gross* edge grows with horizon and the *net* only turns
positive at 60 days. At one day the low-vol book is the worst book in the entire programme
(−81 % annualised) because it pays 58 bps to hold a name that returns −8 bps before costs.

At h=20 the book makes money in absolute terms (+70 bps, +6.5 % annualised) but **loses 67 bps
to the benchmark**. That is the survivorship tilt in its purest form: the low-vol book holds
the large, old, safe names, and the benchmark is dominated by them too.

---

## 8. What this means

1. **Volatility is a real cross-sectional fact, not an artefact.** It survives 11 years, every
   horizon, every regime, three independent construction paths (daily ranges, daily returns,
   15-minute realised variance), and both the daily and the intraday stores.
2. **It is a risk premium, not a mispricing.** The names that lose are the ones with the
   highest realised variance — which in PSX means small, illiquid, retail-crowded, and often
   near a circuit. Their underperformance is compensation for something real.
3. **The tradable form is a filter, not a signal.** Using `vol_60` to *exclude* the top vol
   decile from another strategy's book is worth roughly 20–50 bps per month at low turnover.
   Using it as the signal itself requires a 60-day hold, and 60-day holds are where the
   walk-forward starts to weaken (`WALK_FORWARD_REPORT.md`).
4. **Do not confuse significance with money.** A t-statistic of 15 on a 0.076 IC sounds
   overwhelming; in bps it is 17 bps of excess return per day against a 58 bps round trip.

---

## 9. Reproduction

```
python build_features.py      # 78 features, 45 targets -> daily_research.parquet
python daily_ic.py            # 684 IC cells -> daily_ic.csv
python run_daily_families.py  # composites, stability, regimes, deciles
python run_portfolio.py       # lowvol / vol_mom books -> port_results.csv
```

`vol_20` is the one feature that appears in three portfolio strategies (`lowvol`, `lowvol_rev`,
`vol_mom`), so this family's economics are already reflected in `PORTFOLIO_RESEARCH.md`.
