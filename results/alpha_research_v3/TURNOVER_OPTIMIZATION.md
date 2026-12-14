# TURNOVER_OPTIMIZATION

**Question.** How much of the slow-trend edge is consumed by turnover? **Scripts:** `portfolio_v3.py`, `run_portfolio_v3.py`.
**Artefact:** `results/turnover_optimization.csv` (all 72 cells).

---

## Highest benchmark excess

| cell | turnover x/y | cost drag %/y | ann % | excess bps | excess t | alpha bps | alpha t | break-even bps/leg |
|---|---|---|---|---|---|---|---|---|
| T_E10_X60_weekly_H20_B3 | 10.78 | 3.19 | 31.13 | 0.01 | 0.25 | -0.10 | -3.89 | 0.00 |
| T_E20_X60_weekly_H20_B3 | 10.86 | 3.22 | 31.02 | 0.01 | 0.24 | -0.11 | -4.07 | 0.00 |
| T_E30_X60_weekly_H20_B3 | 10.86 | 3.22 | 31.02 | 0.01 | 0.24 | -0.11 | -4.07 | 0.00 |
| T_E10_X30_weekly_H60_B1 | 7.18 | 2.16 | 29.98 | 0.00 | 0.14 | -0.09 | -3.28 | 0.00 |
| T_E20_X30_weekly_H60_B1 | 7.19 | 2.16 | 28.81 | -0.00 | -0.01 | -0.10 | -3.58 | -0.00 |
| T_E10_X30_weekly_H60_B3 | 6.96 | 2.08 | 28.37 | -0.00 | -0.08 | -0.10 | -3.89 | -0.00 |
| T_E20_X30_weekly_H60_B3 | 7.01 | 2.10 | 28.00 | -0.00 | -0.13 | -0.08 | -3.00 | -0.00 |
| T_E10_X40_weekly_H20_B1 | 17.27 | 5.09 | 27.71 | -0.00 | -0.16 | -0.13 | -4.63 | -0.00 |
| T_E20_X40_weekly_H20_B1 | 17.29 | 5.10 | 27.64 | -0.00 | -0.17 | -0.13 | -4.60 | -0.00 |
| T_E30_X40_weekly_H20_B1 | 17.29 | 5.10 | 27.64 | -0.00 | -0.17 | -0.13 | -4.60 | -0.00 |
| T_E20_X30_weekly_H20_B1 | 18.92 | 5.58 | 26.88 | -0.01 | -0.28 | -0.14 | -5.35 | -0.00 |
| T_E10_X60_weekly_H20_B1 | 12.81 | 3.79 | 26.81 | -0.01 | -0.31 | -0.12 | -4.30 | -0.00 |

## Lowest-turnover cells

| cell | turnover x/y | cost drag %/y | ann % | excess bps | excess t | alpha bps | alpha t | break-even bps/leg |
|---|---|---|---|---|---|---|---|---|
| T_E10_X60_monthly_H60_B3 | 5.25 | 1.58 | 22.64 | -0.02 | -0.92 | -0.08 | -3.17 | -0.00 |
| T_E20_X60_monthly_H60_B3 | 5.28 | 1.59 | 22.14 | -0.02 | -1.01 | -0.08 | -3.18 | -0.00 |
| T_E30_X60_monthly_H60_B3 | 5.28 | 1.59 | 22.14 | -0.02 | -1.01 | -0.08 | -3.18 | -0.00 |
| T_E30_X60_biweekly_H60_B3 | 5.46 | 1.64 | 23.42 | -0.02 | -0.77 | -0.06 | -2.32 | -0.00 |
| T_E20_X60_biweekly_H60_B3 | 5.46 | 1.64 | 23.42 | -0.02 | -0.77 | -0.06 | -2.32 | -0.00 |
| T_E10_X60_biweekly_H60_B3 | 5.47 | 1.64 | 22.74 | -0.02 | -0.87 | -0.06 | -2.29 | -0.00 |
| T_E10_X60_monthly_H60_B1 | 5.54 | 1.66 | 21.36 | -0.03 | -1.09 | -0.07 | -2.58 | -0.00 |
| T_E20_X60_monthly_H60_B1 | 5.56 | 1.67 | 21.42 | -0.03 | -1.09 | -0.07 | -2.67 | -0.00 |
| T_E30_X60_monthly_H60_B1 | 5.56 | 1.67 | 21.42 | -0.03 | -1.09 | -0.07 | -2.67 | -0.00 |
| T_E30_X60_weekly_H60_B3 | 5.74 | 1.69 | 25.17 | -0.01 | -0.52 | -0.07 | -2.89 | -0.00 |
| T_E20_X60_weekly_H60_B3 | 5.74 | 1.69 | 25.17 | -0.01 | -0.52 | -0.07 | -2.89 | -0.00 |
| T_E10_X60_weekly_H60_B3 | 5.75 | 1.70 | 26.14 | -0.01 | -0.40 | -0.08 | -2.99 | -0.00 |

Break-even bps/leg is the additional one-way cost per executed leg that would reduce arithmetic benchmark excess to zero. It is a capacity warning, not a profit forecast. The full grid is written to CSV so no cell is hidden by selective reporting.
