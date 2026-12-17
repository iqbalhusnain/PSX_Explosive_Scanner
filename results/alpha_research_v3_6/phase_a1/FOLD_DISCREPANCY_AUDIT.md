# V3.6-A.1 Fold Discrepancy Audit

## Committed baseline values (results/alpha_research_v3_6/fold_ic.csv, commit 7267564 baseline context)
Corrected B (row-based, PIT, as committed):
- Fold 1: mean IC 0.133730, HAC t 1.4107, n_dates 432
- Fold 2: mean IC 0.027480, HAC t 1.0288, n_dates 433
- Fold 3: mean IC 0.174115, HAC t 3.1588, n_dates 434
- Fold 4: mean IC 0.097485, HAC t 2.7384, n_dates 434
- Fold 5: mean IC 0.094461, HAC t 2.1840, n_dates 375

## Reproduction (before horizon-method change)
Recomputed using the original row-based method (`L.eligible` PIT, `shift(-60)` close-close, fold boundaries from walkforward_v3.json start=2018-01-01, n_outer_blocks=5, purge_sessions=5, test=cal[lo+purge:hi]):
| fold | test_start | test_end | n_valid_ic_dates | n_securities | mean_ic | conventional_se | hac_se | hac_t | ci95_hac_lo | ci95_hac_hi | ci95_boot_lo | ci95_boot_hi | pct_positive_dates | effective_n |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2018-01-08 | 2019-10-17 | 432 | 146 | 0.133730 | 0.015052 | 0.094795 | 1.410727 | -0.052069 | 0.319529 | -0.007017 | 0.322058 | 0.736111 | 4.256990 |
| 2 | 2019-10-25 | 2021-07-27 | 433 | 176 | 0.027480 | 0.007134 | 0.026710 | 1.028806 | -0.024873 | 0.079832 | -0.013593 | 0.091549 | 0.577367 | 12.952760 |
| 3 | 2021-08-04 | 2023-05-02 | 434 | 174 | 0.174115 | 0.010440 | 0.055120 | 3.158847 | 0.066080 | 0.282150 | 0.092992 | 0.301131 | 0.760369 | 6.898076 |
| 4 | 2023-05-10 | 2025-02-17 | 434 | 196 | 0.097485 | 0.007560 | 0.035600 | 2.738365 | 0.027709 | 0.167260 | 0.052051 | 0.182263 | 0.744240 | 10.816294 |
| 5 | 2025-02-25 | 2026-12-14 | 375 | 295 | 0.094461 | 0.008108 | 0.043251 | 2.184021 | 0.009689 | 0.179232 | -0.003743 | 0.165053 | 0.805333 | 6.521182 |

The reproduced row-based B fold means/t/n_dates match the committed values (within floating formatting): fold1 0.133730/1.410727/432, fold2 0.027480/1.028806/433, fold3 0.174115/3.158847/434, fold4 0.097485/2.738365/434, fold5 0.094461/2.184021/375.

## Source of previously reported conflicting values
The conflicting values reported in the prior assistant response (fold1 0.0418 t=0.95 n=434; fold2 0.1076 t=2.72 n=435; fold3 0.1284 t=6.11 n=434; fold4 0.1125 t=3.33 n=435; fold5 0.0938 t=4.66 n=435) do **not** match the committed `fold_ic.csv` and do **not** reproduce from the frozen fold construction.
Investigation: they also do not match no-purge boundaries (`cal[lo:hi]`) and do not match the committed CSV. The values appear to have been manually/transcriptively reported from an incorrect intermediate read and are **unsupported**. They are not used for any decision.

## Boundary-clean diagnostic
Descriptive fold stats use signal dates assigned to the fold test window (same as committed method). Boundary-clean diagnostic additionally excludes signal observations whose forward outcome extends beyond the fold test end date.
### B_corrected_pit_row_based
| fold | mode | test_end | n_valid_ic_dates | n_securities | mean_ic | hac_t | ci95_boot_lo | ci95_boot_hi | pct_positive_dates |
|---|---|---|---|---|---|---|---|---|---|
| 1 | descriptive | 2019-10-17 | 432 | 146 | 0.133730 | 1.410727 | -0.007017 | 0.322058 | 0.736111 |
| 2 | descriptive | 2021-07-27 | 433 | 176 | 0.027480 | 1.028806 | -0.013593 | 0.091549 | 0.577367 |
| 3 | descriptive | 2023-05-02 | 434 | 174 | 0.174115 | 3.158847 | 0.092992 | 0.301131 | 0.760369 |
| 4 | descriptive | 2025-02-17 | 434 | 196 | 0.097485 | 2.738365 | 0.052051 | 0.182263 | 0.744240 |
| 5 | descriptive | 2026-12-14 | 375 | 295 | 0.094461 | 2.184021 | -0.003743 | 0.165053 | 0.805333 |
| 1 | boundary_clean | 2019-10-17 | 372 | 144 | 0.229609 | 4.246393 | 0.143968 | 0.351765 | 0.854839 |
| 2 | boundary_clean | 2021-07-27 | 373 | 162 | 0.026852 | 0.886895 | 0.003978 | 0.106257 | 0.573727 |
| 3 | boundary_clean | 2023-05-02 | 374 | 168 | 0.200186 | 3.475395 | 0.100057 | 0.333296 | 0.786096 |
| 4 | boundary_clean | 2025-02-17 | 374 | 182 | 0.101472 | 2.470128 | 0.045619 | 0.196302 | 0.732620 |
| 5 | boundary_clean | 2026-12-14 | 375 | 295 | 0.094461 | 2.184021 | -0.003743 | 0.165053 | 0.805333 |

### C_corrected_pit_exact_calendar_close_close
| fold | mode | test_end | n_valid_ic_dates | n_securities | mean_ic | hac_t | ci95_boot_lo | ci95_boot_hi | pct_positive_dates |
|---|---|---|---|---|---|---|---|---|---|
| 1 | descriptive | 2019-10-17 | 431 | 146 | 0.134052 | 1.409209 | -0.005672 | 0.323011 | 0.744780 |
| 2 | descriptive | 2021-07-27 | 433 | 176 | 0.028967 | 1.076001 | -0.013138 | 0.093601 | 0.581986 |
| 3 | descriptive | 2023-05-02 | 434 | 174 | 0.174646 | 3.217725 | 0.094167 | 0.299844 | 0.762673 |
| 4 | descriptive | 2025-02-17 | 434 | 196 | 0.097784 | 2.731086 | 0.051809 | 0.182805 | 0.744240 |
| 5 | descriptive | 2026-12-14 | 375 | 295 | 0.094585 | 2.172464 | -0.004662 | 0.166174 | 0.802667 |
| 1 | boundary_clean | 2019-10-17 | 372 | 146 | 0.229349 | 4.233208 | 0.147664 | 0.352335 | 0.862903 |
| 2 | boundary_clean | 2021-07-27 | 373 | 164 | 0.028900 | 0.958117 | 0.005316 | 0.107788 | 0.573727 |
| 3 | boundary_clean | 2023-05-02 | 374 | 169 | 0.200207 | 3.515932 | 0.100142 | 0.331391 | 0.786096 |
| 4 | boundary_clean | 2025-02-17 | 374 | 182 | 0.101888 | 2.466509 | 0.045883 | 0.197072 | 0.735294 |
| 5 | boundary_clean | 2026-12-14 | 375 | 295 | 0.094585 | 2.172464 | -0.004662 | 0.166174 | 0.802667 |

### D_corrected_pit_exact_calendar_next_open_open
| fold | mode | test_end | n_valid_ic_dates | n_securities | mean_ic | hac_t | ci95_boot_lo | ci95_boot_hi | pct_positive_dates |
|---|---|---|---|---|---|---|---|---|---|
| 1 | descriptive | 2019-10-17 | 428 | 143 | 0.133572 | 1.409269 | -0.005980 | 0.321228 | 0.740654 |
| 2 | descriptive | 2021-07-27 | 432 | 176 | 0.027059 | 1.002792 | -0.015267 | 0.092245 | 0.585648 |
| 3 | descriptive | 2023-05-02 | 434 | 174 | 0.172779 | 3.145521 | 0.092018 | 0.299729 | 0.758065 |
| 4 | descriptive | 2025-02-17 | 434 | 196 | 0.095224 | 2.694007 | 0.049993 | 0.179287 | 0.735023 |
| 5 | descriptive | 2026-12-14 | 374 | 295 | 0.091198 | 2.106940 | -0.007672 | 0.161778 | 0.799465 |
| 1 | boundary_clean | 2019-10-17 | 369 | 143 | 0.229970 | 4.331066 | 0.146534 | 0.349896 | 0.859079 |
| 2 | boundary_clean | 2021-07-27 | 371 | 164 | 0.027841 | 0.923123 | 0.003380 | 0.107340 | 0.587601 |
| 3 | boundary_clean | 2023-05-02 | 373 | 169 | 0.199709 | 3.474780 | 0.099041 | 0.331574 | 0.790885 |
| 4 | boundary_clean | 2025-02-17 | 373 | 182 | 0.099539 | 2.437187 | 0.043420 | 0.193803 | 0.734584 |
| 5 | boundary_clean | 2026-12-14 | 374 | 295 | 0.091198 | 2.106940 | -0.007672 | 0.161778 | 0.799465 |

Descriptive vs boundary-clean are reported separately; boundary-clean is diagnostic (not a portfolio backtest).