# PARAMETER_ROBUSTNESS

**Question.** Does the result survive changes to Donchian window, cost and liquidity filters, or does it disappear outside a narrow corner?
**Script:** `run_portfolio_v3.py`  |  **Artefact:** `results/parameter_robustness.csv`.

---

## Surface summary

Cells tested: **27**. Positive benchmark-excess cells: **0**. Positive factor-alpha cells: **0**. Median excess: **-0.0 bps**.

## Edge of the surface (sorted by excess)

| cell | ann % | Sharpe | maxDD % | excess bps | excess t | alpha bps | alpha t | cost drag %/y |
|---|---|---|---|---|---|---|---|---|
| R_donch_pos_126_S10_L10 | 26.09 | 1.13 | -48.48 | -0.01 | -0.36 | -0.16 | -5.48 | 4.70 |
| R_donch_pos_126_S10_L25 | 23.73 | 1.01 | -54.40 | -0.01 | -0.73 | -0.16 | -5.45 | 4.84 |
| R_donch_pos_126_S10_L50 | 22.30 | 0.93 | -53.52 | -0.02 | -1.02 | -0.13 | -4.88 | 4.93 |
| R_donch_pos_126_S20_L10 | 23.74 | 1.05 | -50.13 | -0.02 | -0.67 | -0.17 | -5.58 | 6.27 |
| R_donch_pos_126_S20_L25 | 22.17 | 0.95 | -55.40 | -0.02 | -0.96 | -0.16 | -5.51 | 6.48 |
| R_donch_pos_126_S20_L50 | 20.45 | 0.87 | -54.95 | -0.02 | -1.36 | -0.13 | -4.94 | 6.59 |
| R_donch_pos_126_S40_L10 | 20.76 | 0.94 | -52.02 | -0.03 | -1.07 | -0.18 | -5.97 | 9.35 |
| R_donch_pos_126_S40_L25 | 18.64 | 0.83 | -57.35 | -0.03 | -1.51 | -0.17 | -5.92 | 9.72 |
| R_donch_pos_252_S10_L25 | 22.68 | 1.00 | -52.50 | -0.02 | -0.90 | -0.13 | -4.69 | 4.44 |
| R_donch_pos_252_S10_L50 | 24.52 | 1.04 | -49.33 | -0.01 | -0.65 | -0.11 | -4.10 | 4.46 |
| R_donch_pos_252_S20_L10 | 23.75 | 1.08 | -50.41 | -0.02 | -0.71 | -0.15 | -5.29 | 5.77 |
| R_donch_pos_252_S20_L25 | 20.81 | 0.93 | -52.86 | -0.03 | -1.18 | -0.13 | -4.71 | 5.91 |
| R_donch_pos_252_S20_L50 | 22.61 | 0.97 | -50.32 | -0.02 | -0.97 | -0.12 | -4.25 | 5.97 |
| R_donch_pos_252_S40_L10 | 21.19 | 0.98 | -51.94 | -0.03 | -1.06 | -0.15 | -5.45 | 8.64 |
| R_donch_pos_252_S40_L25 | 17.71 | 0.82 | -54.36 | -0.04 | -1.66 | -0.14 | -4.99 | 8.86 |
| R_donch_pos_252_S40_L50 | 18.88 | 0.84 | -52.21 | -0.03 | -1.59 | -0.13 | -4.55 | 8.97 |

## Interpretation

If performance is concentrated at one Donchian window or one cost assumption, it is a parameter artefact. The frozen candidates were chosen before this surface was inspected; the surface is diagnostic, not a source of new candidates.
