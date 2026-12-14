# SURVIVORSHIP_ANALYSIS

**Question.** How much of the V3 result depends on the current-symbol snapshot that under-represents delisted losers?
**Script:** `run_portfolio_v3.py`  |  **Artefact:** `results/survivorship_sensitivity.csv`.

---

| universe | symbols | ann % | Sharpe | maxDD % | excess bps | excess t | alpha bps | alpha t |
|---|---|---|---|---|---|---|---|---|
| all | 335 | 27.08 | 1.21 | -50.30 | -0.01 | -0.27 | -0.13 | -4.73 |
| exclude_2026_listings | 335 | 27.08 | 1.21 | -50.30 | -0.01 | -0.27 | -0.13 | -4.73 |
| pre2015_and_2026 | 297 | 25.97 | 1.15 | -50.12 | -0.01 | -0.41 | -0.11 | -3.81 |

The store contains only 4 symbols that stop before 2026 and 92 first bars in 2026, so the all-symbol universe is already a surviving-symbol panel. Excess returns against a benchmark built from the same panel reduce but do not eliminate the bias: the ranking universe itself omits delisted losers. The restricted universes are sensitivity checks, not a complete correction. Prospective paper trading is the only clean test of this dimension.
