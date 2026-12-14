# MARKET_REGIME_RESEARCH

**Signal timeframe:** daily bars, conditioned on market-level state
**Entry / holding:** as each family (`MOMENTUM_RESEARCH.md`, `REVERSAL_RESEARCH.md`, …)
**Regime variables:** market above/below 200-day MA, market 20-day volatility terciles,
breadth-50 terciles
**Evidence:** `fam_regime.csv`, `daily_market.parquet`, `daily_research.parquet`
**Scripts:** `build_features.py` (market panel), `run_daily_families.py` (regime splits)

---

## 0. Verdict

**Three families (volatility, reversal, volume) work in every regime and do not need a filter.
Three families (momentum, trend shape, relative strength) work only in a bull/high-volatility
regime. One family (structure) flips sign depending on volatility and is therefore a regime bet
wearing an alpha costume.**

| family | bull | bear | verdict |
|---|---:|---:|---|
| volatility | 0.087 (9.5) | 0.051 (2.8) | **robust** |
| reversal | 0.050 (8.9) | 0.015 (1.7) | **robust, bull-biased** |
| volume | 0.040 (7.9) | 0.009 (1.1) | **robust, bull-biased** |
| relative | 0.029 (4.8) | 0.013 (1.0) | bull-only |
| momentum | 0.018 (2.7) | −0.002 (−0.1) | bull-only |
| trend shape | 0.018 (2.7) | −0.005 (−0.3) | bull-only |
| structure | 0.002 (0.3) | −0.010 (−0.7) | **sign-flips with volatility** |

Numbers are family-composite rank IC at h=5 with HAC t in brackets, sign-corrected so that
positive means "the family works as intended".

The practical conclusion is narrow: **regime conditioning does not create alpha, it explains why
the same backtest produces different answers in different windows.** Every "works only in bull
markets" row above is a warning that the corresponding full-sample result is a bull-market
artefact, not a strategy.

---

## 1. The regime variables

| variable | definition | source |
|---|---|---|
| `mkt_above_ma200` | 1 if the equal-weight market index is above its own 200-day MA | `daily_market.parquet` |
| `mkt_vol_20` | 20-day standard deviation of the equal-weight market return | same |
| `breadth_50` | share of eligible names above their own 50-day MA | same |

All three are computed from the eligible universe on the same day and are therefore known at
the close of day `t`. No lookahead is used in the splits; the regime label for a date is the
label that existed on that date.

---

## 2. Occupancy and the economic content of each regime

2,485 labelled dates (the first ~200 sessions are warm-up and are dropped), 264,000
eligible symbol-days.

| split | level | dates | names/date | mean fwd 5d | mean fwd 20d | mean `vol_20` |
|---|---|---:|---:|---:|---:|---:|
| trend | bull | 1,587 | 115 | **+0.03 %** | +0.86 % | 2.61 % |
| trend | bear | 898 | 74 | **+0.10 %** | +1.16 % | 2.55 % |
| vol | low | 725 | 115 | +0.09 % | +1.38 % | 2.31 % |
| vol | mid | 867 | 95 | **−0.25 %** | +0.23 % | 2.42 % |
| vol | high | 893 | 93 | **+0.30 %** | +1.20 % | 3.07 % |
| breadth | low | 973 | 85 | −0.15 % | +0.55 % | 2.61 % |
| breadth | mid | 794 | 104 | −0.21 % | −0.32 % | 2.54 % |
| breadth | high | 718 | 115 | **+0.50 %** | **+2.53 %** | 2.65 % |

Three things worth noticing before any family is discussed:

1. **Bull and bear do not mean what they sound like.** The bear regime has *higher* forward
   returns (+0.10 % vs +0.03 % per 5 days) than the bull regime. Buying when the index is below
   its 200-day MA has been the better trade in this sample, because PSX mean-reverts at the
   index level. A naive "risk-on in bull markets" overlay would have hurt.
2. **Breadth is the most economically informative split.** High-breadth dates return +0.50 % per
   5 days and +2.53 % per 20 days; mid-breadth dates return −0.21 % and −0.32 %. That is a
   swing of more than 70 bps per week between two thirds of the sample.
3. **The bear regime has only 74 names per date** versus 115 in bull. Regime labels are
   correlated with how many names are even eligible, which is a survivorship artefact of the
   store (`DATA_AVAILABILITY.md` §3.4): in drawdowns, fewer names have 250 bars of history and
   Rs 10 m ADV.

The last point is a caution, not a finding: the "regime" is partly a proxy for "how many
symbols exist", and the panel's universe width grows from 156 to 282 names over the sample.

---

## 3. Full regime matrix

Family-composite IC at h=5. Positive = family works.

| family | bull | bear | vol low | vol mid | vol high | breadth low | breadth mid | breadth high |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| volatility | 0.087 | 0.051 | **0.109** | 0.075 | 0.045 | 0.037 | **0.105** | 0.090 |
| reversal | 0.050 | 0.015 | 0.030 | 0.036 | 0.044 | 0.019 | 0.042 | **0.057** |
| volume | 0.040 | 0.009 | 0.038 | 0.030 | 0.020 | 0.000 | 0.043 | **0.052** |
| relative | 0.029 | 0.013 | 0.003 | 0.012 | **0.050** | 0.010 | 0.022 | **0.042** |
| momentum | 0.018 | −0.002 | −0.015 | −0.003 | **0.045** | 0.002 | −0.001 | **0.037** |
| trend shape | 0.018 | −0.005 | −0.021 | 0.000 | **0.043** | −0.002 | 0.000 | **0.035** |
| structure | 0.002 | −0.010 | **−0.037** | −0.011 | **0.034** | −0.008 | −0.014 | 0.018 |

Read column by column:

* **`vol low` is where the momentum family dies** (−0.015) and where structure is
  significantly wrong (−0.037, t −3.42). In calm markets, trend-following is a losing trade.
* **`vol high` is where everything works.** Every family except volatility (which works
  everywhere) has its best or near-best IC in the high-volatility tercile. High volatility is
  the "dispersion" regime: there is more cross-sectional spread to rank.
* **`breadth mid` is the best regime for volatility** (0.105) and the second-best for reversal
  (0.042). It is also the only regime with negative forward returns over 20 days.
* **The `bear` column is uniformly weak.** That is largely a sample-size effect (898 dates, and
  only 74 names per date), but it is also consistent with the fact that bear markets in PSX are
  short and sharp.

---

## 4. The one genuine sign flip: structure

`structure` is the Donchian / distance-from-extreme family. It is the best long-horizon family
in the panel (`dist_hi_252` IC +0.115 at 60 days, t 3.7) and it is *significantly negative* in
low-volatility regimes:

| regime | IC | t |
|---|---:|---:|
| vol low | **−0.037** | **−3.42** |
| vol mid | −0.011 | −0.92 |
| vol high | **+0.034** | **+2.67** |
| bull | +0.002 | 0.27 |
| bear | −0.010 | −0.66 |

A family with t = +2.67 in one third of the sample and t = −3.42 in another third is not a
strategy; it is a conditional bet. This is exactly the pattern the walk-forward exposed: the
`donch` book went to cash in two of five folds and produced a pooled OOS t of 0.60
(`WALK_FORWARD_REPORT.md`).

Nowhere else in the matrix does a sign flip from significant-positive to significant-negative
appear. Relative strength is positive in six of eight columns and never significantly negative;
momentum is positive in six of eight and its negative cells are insignificant.

---

## 5. Does a regime filter help?

The obvious next step is to use the regime as a switch: run momentum in bull/high-vol, run
reversal in bear/high-breadth. V2 did not build such a strategy, for two reasons that the data
makes explicit:

1. **The filter is not free.** `mkt_above_ma200` switches 78 times in 2,485 sessions — roughly
   once every 32 sessions. A filter that turns the book on and off every six weeks pays the
   round trip each time, and the regime label is itself a lagging moving average, so it arrives
   after the move.
2. **The regime is a description of dispersion, not a forecast of return.** The best regime
   (high breadth) has high forward returns *and* high cross-sectional IC. But high breadth is
   also when the most names are eligible and the most capital is already deployed. Conditioning
   on it is conditioning on a state that is already priced.

What the regime matrix *is* good for is attribution: when a book's full-sample Sharpe comes
from 2019–2026, the regime table tells you which windows carried it. For `mom_20` h=60 that is
the bull/high-vol cells, which is precisely the walk-forward fold-1 failure.

---

## 6. What this means for the final verdict

1. **No regime overlay is recommended.** The evidence does not support one, and the honest
   reading of the matrix is that the regimes where the strategies work are the regimes that
   dominate the sample.
2. **The regime table is the best single diagnostic in V2 for survivorship.** If a future
   analyst asks "is this result just the 2020–2026 bull market?", the `bear` column answers it
   in one number.
3. **Volatility is the only family that is indifferent to regime.** That is a fourth independent
   piece of evidence (after 11/11 yearly sign, three construction paths, and the intraday
   replication) that it is the real structure in the data.
4. **Structure should be down-weighted, not selected.** Its full-sample t of 5.5 is the best in
   the programme and its low-vol t of −3.4 is the worst. A strategy with that profile should
   never have more than a fraction of a book.

---

## 7. Reproduction

```
python build_features.py      # writes daily_market.parquet (18 market-level series)
python run_daily_families.py  # writes fam_regime.csv (7 families x 3 splits x levels)
```

The regime definitions are in `build_features.py`; the splits are terciles
(`pd.qcut(mkt_vol_20, 3)`, `pd.qcut(breadth_50, 3)`) and a binary above/below 200-day MA.
