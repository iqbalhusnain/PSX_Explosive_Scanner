# FACTOR_DECOMPOSITION

**Question.** Does the Donchian book earn alpha after market, size, liquidity, volatility, momentum and Donchian factor controls?
**Scripts:** `run_signal_research.py`  |  **Artefact:** `results/factor_decomposition.csv`.

---

## Full cross-section

| signal/book | factor alpha bps | alpha t | R2 | cohorts |
|---|---|---|---|---|
| Liquidity (ADV) | -738.6 | -4.31 | 0.496 | 44 |
| Residual momentum 60 | -1,043.5 | -2.83 | 0.467 | 42 |
| Distance from 52-week low | 821.8 | 2.28 | 0.455 | 44 |
| Low volume surprise | 653.6 | 1.98 | 0.360 | 44 |
| Donchian position 252 | -622.7 | -1.86 | 0.474 | 44 |
| 252-day trend efficiency | 1,043.9 | 1.70 | 0.387 | 44 |
| Residual momentum 252 | -474.6 | -1.48 | 0.397 | 42 |
| Long-term trend strength (R2) | 644.3 | 1.13 | 0.415 | 44 |
| Distance from 52-week high | -323.1 | -0.93 | 0.498 | 44 |
| Sector-relative strength 60 | -528.7 | -0.87 | 0.280 | 44 |
| Low upper-wick overhang | 322.8 | 0.83 | 0.391 | 44 |
| Low realised volatility | -352.0 | -0.78 | 0.444 | 44 |
| Sector-relative strength 252 | -281.8 | -0.69 | 0.168 | 44 |
| Donchian position 189 | -49.4 | -0.12 | 0.263 | 44 |
| Donchian position 126 | 0.7 | 0.00 | 0.256 | 44 |

## How to read this

Factor-adjusted alpha is the intercept of a regression of the 60-session benchmark-relative cohort return on contemporaneous 60-session factor returns. It is not a trading P&L. A statistically positive intercept is necessary but not sufficient for deployable alpha; costs, capacity and out-of-sample replication still have to clear.
