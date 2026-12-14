# WALK_FORWARD_REPORT_V3

> **Diagnostic only.** All 2015-2026 data was used to develop V2 and V3. The nested purged walk-forward below cannot be interpreted as a fresh out-of-sample test or as discovery evidence.

**Scripts:** `run_walkforward_v3.py`  |  **Config:** `configs/walkforward_v3.json`.
**Artefacts:** `results/walkforward_v3_folds.csv`, `results/walkforward_v3_selection.csv`, `results/walkforward_v3_summary.json`.

---

## Design

- 5 chronological outer blocks from 2018-01-01; 5 sessions purged at each boundary.
- 3 inner blocks inside each training window select the candidate with the highest mean ADVW excess.
- The frozen continuous candidates are the only trials allowed in the selector; all evaluated cells are recorded, not just the winners.
- Each fold starts flat with unit capital; costs, locks and daily marking are identical to the continuous backtester.

## Fold selection

| fold | train end | test start | test end | days | inner selection | inner excess bps |
|---|---|---|---|---|---|---|
| 2 | 2019-10-10 | 2019-10-25 | 2021-07-27 | 434 | CONT_W20_X40_WEEKLY | 0.1 |
| 3 | 2021-07-14 | 2021-08-04 | 2023-05-02 | 434 | CONT_W20_X60_BIWEEKLY_VOL | -0.0 |
| 4 | 2023-04-19 | 2023-05-10 | 2025-02-17 | 434 | CONT_W20_X60_BIWEEKLY_VOL | -0.0 |
| 5 | 2025-02-10 | 2025-02-25 | 2026-12-11 | 434 | CONT_W20_X60_BIWEEKLY_VOL | -0.0 |

## Selected-candidate test results

| fold | candidate | ann % | Sharpe | maxDD % | excess bps | excess t | alpha bps | alpha t |
|---|---|---|---|---|---|---|---|---|
| 2 | CONT_W20_X40_WEEKLY | 17.1 | 0.74 | -41.8 | -0.2 | -3.45 | -0.0 | -0.96 |
| 3 | CONT_W20_X60_BIWEEKLY_VOL | 6.5 | 0.47 | -15.3 | 0.1 | 1.39 | -0.0 | -1.16 |
| 4 | CONT_W20_X60_BIWEEKLY_VOL | 72.6 | 2.69 | -20.8 | -0.1 | -1.31 | -0.0 | -1.26 |
| 5 | CONT_W20_X60_BIWEEKLY_VOL | 12.6 | 0.61 | -24.8 | -0.1 | -1.06 | -0.0 | -0.83 |

## Pooled selected-candidate series

| metric | value |
|---|---|
| days | 2684 |
| annualised return % | 24.76 |
| Sharpe | 1.11 |
| daily maxDD % | -41.79 |
| benchmark excess bps/day | -0.06 |
| excess t (HAC 5) | -1.88 |
| factor alpha bps/day | -0.09 |
| factor alpha t | -2.96 |

## What this can and cannot establish

A positive pooled number is a consistency check on the development sample, not validation. A negative or insignificant number is a warning that the effect is not stable even inside the development sample. Neither outcome replaces the prospective paper-trading protocol.
