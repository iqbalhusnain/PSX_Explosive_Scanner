# DONCHIAN_SIGNAL_RESEARCH

**Question.** Is the slow-trend effect a specific 252-day Donchian/52-week-high phenomenon, or is it generic trend/volatility exposure?
**Data.** V3 development panel, 2016-2026, point-in-time eligible, next-open entry.
**Scripts:** `build_v3_dataset.py`, `run_signal_research.py`.

---

## 1. Donchian term structure

| signal | net bps/cohort | ADV excess bps | t | ann % | maxDD % |
|---|---|---|---|---|---|
| Donchian position 126 | 469.0 | 96.1 | 0.63 | 16.4 | -35.9 |
| Donchian position 189 | 479.0 | 106.1 | 0.73 | 17.3 | -31.2 |
| Donchian position 252 | 642.4 | 251.3 | 1.83 | 26.0 | -25.7 |

The 252-day signal is the slowest of the three and is the only one that V2's selector ever chose. Shorter Donchian windows are included as controls, not as a new optimisation sweep.

## 2. Information coefficients (HAC lag = 60)

| feature | mean IC | HAC t | BH q | dates |
|---|---|---|---|---|
| Donchian position 252 | 0.0920 | 3.90 | 0.0015 | 2,618 |
| Distance from 52-week high | 0.1086 | 3.55 | 0.0019 | 2,618 |
| Low upper-wick overhang | -0.0837 | -3.54 | 0.0019 | 2,619 |
| Low realised volatility | -0.0952 | -3.47 | 0.0019 | 2,619 |
| Donchian position 189 | 0.0798 | 3.42 | 0.0019 | 2,619 |
| Residual momentum 252 | 0.0792 | 3.35 | 0.0020 | 2,500 |
| Donchian position 126 | 0.0713 | 3.23 | 0.0026 | 2,619 |
| 252-day trend efficiency | 0.0467 | 2.78 | 0.0100 | 2,617 |
| Long-term trend strength (R2) | 0.0378 | 2.07 | 0.0642 | 2,618 |
| Distance from 52-week low | 0.0246 | 1.37 | 0.2466 | 2,618 |
| Residual momentum 60 | 0.0286 | 1.34 | 0.2466 | 2,500 |
| Liquidity (ADV) | 0.0119 | 0.80 | 0.5107 | 2,619 |

## 3. Factor-adjusted Donchian alpha

| signal | alpha bps/cohort | alpha t | R2 | market beta | lowvol beta | momentum beta |
|---|---|---|---|---|---|---|
| Donchian position 126 | 0.7 | 0.00 | 0.256 | 1.06 | 0.08 | 0.13 |
| Donchian position 189 | -49.4 | -0.12 | 0.263 | 0.84 | 0.06 | 0.13 |
| Donchian position 252 | -622.7 | -1.86 | 0.474 | 0.42 | 0.06 | 0.02 |

Factor windows are the 60 daily factor returns following each cohort formation date. A positive raw excess that becomes insignificant after these controls is exposure, not alpha.

## 4. Interpretation

- Distance from the 52-week high and Donchian position are mechanically related; they are not independent evidence.
- Low volatility and low upper-wick overhang are separate, stronger cross-sectional effects but do not by themselves explain the 60-day Donchian result.
- Sector-relative and residual-momentum controls are reported explicitly so the final claim can distinguish slow trend from conventional momentum and sector bets.
