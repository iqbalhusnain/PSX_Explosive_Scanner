# V3.6-A.1 Horizon Audit

## Canonical calendar
- Source: verified panel sorted unique trading dates (`date` column). No external PSX holiday calendar file was available in-repo; this is a documented limitation.
- Calendar sessions: 2935 (2015-01-01..2026-12-14)

## Method
- Row-based (legacy/original): `groupby(symbol).shift(-60)` / `shift(-61)` on available symbol rows. Measures 60 observations, not 60 exchange sessions; gaps/suspensions can extend calendar time.
- Exact exchange-calendar close-to-close (C): map signal date `t` to canonical calendar index `i`, require `t+60` calendar session date; return `adj_close[t+60cal]/adj_close[t]-1`. Missing exit price => missing outcome (no substitution).
- Exact exchange-calendar execution-aligned (D): require `t+1` and `t+61` canonical calendar dates; return `adj_open[t+61cal]/adj_open[t+1cal]-1`. Missing entry/exit => missing outcome (no substitution).
- Signal universe formed at close t (PIT eligibility) independent of future price availability.

## Row-based vs exact-calendar differences
| comparison | n_total | n_date_differs | pct_date_differs | median_extension_calendar_days | max_extension_calendar_days | mean_extension_calendar_days |
|---|---|---|---|---|---|---|
| B_row_vs_C_exact_close_exit | 264988 | 38095 | 0.143761 | 2.000000 | 686.000000 | 4.815724 |
| D_row_vs_exact_open_exit | 264988 | 38602 | 0.145675 | 2.000000 | 686.000000 | 4.841796 |
| D_row_vs_exact_open_entry | 264988 | 1114 | 0.004204 |  |  |  |

- Differing close-exit rows (B row vs C exact): 38095 of 954566 panel rows total context (see horizon_extensions.csv for full detail; summary counts are authoritative).
- Median extension (calendar days): 2.0
- Max extension (calendar days): 686.0

## Missing outcomes (C/D exact configs)
| config | reason | n | pct |
|---|---|---|---|
| C_corrected_pit_exact_calendar_close_close | end_of_sample_censoring | 8316 | 0.031383 |
| C_corrected_pit_exact_calendar_close_close | missing_exit_price_or_suspension_gap | 2004 | 0.007563 |
| C_corrected_pit_exact_calendar_close_close | ok | 254668 | 0.961055 |
| D_corrected_pit_exact_calendar_next_open_open | end_of_sample_censoring | 8472 | 0.031971 |
| D_corrected_pit_exact_calendar_next_open_open | missing_entry_price | 1035 | 0.003906 |
| D_corrected_pit_exact_calendar_next_open_open | missing_exit_price_or_suspension_gap | 2024 | 0.007638 |
| D_corrected_pit_exact_calendar_next_open_open | ok | 253457 | 0.956485 |

## Missingness by signal quintile (any missing outcome)
| config | reason | n | pct |
|---|---|---|---|
| A_legacy_row_based | missing_any__quintile_1 | 1728 | 0.032072 |
| A_legacy_row_based | missing_any__quintile_2 | 1804 | 0.034545 |
| A_legacy_row_based | missing_any__quintile_3 | 1686 | 0.032273 |
| A_legacy_row_based | missing_any__quintile_4 | 1707 | 0.032687 |
| A_legacy_row_based | missing_any__quintile_5 | 1749 | 0.032812 |
| A_legacy_row_based | missing_any__quintile_all | 8674 | 0.032872 |
| B_corrected_pit_row_based | missing_any__quintile_1 | 1746 | 0.032265 |
| B_corrected_pit_row_based | missing_any__quintile_2 | 1823 | 0.034759 |
| B_corrected_pit_row_based | missing_any__quintile_3 | 1707 | 0.032538 |
| B_corrected_pit_row_based | missing_any__quintile_4 | 1727 | 0.032928 |
| B_corrected_pit_row_based | missing_any__quintile_5 | 1768 | 0.033036 |
| B_corrected_pit_row_based | missing_any__quintile_all | 8771 | 0.033100 |
| C_corrected_pit_exact_calendar_close_close | missing_any__quintile_1 | 1980 | 0.036589 |
| C_corrected_pit_exact_calendar_close_close | missing_any__quintile_2 | 2086 | 0.039773 |
| C_corrected_pit_exact_calendar_close_close | missing_any__quintile_3 | 2038 | 0.038848 |
| C_corrected_pit_exact_calendar_close_close | missing_any__quintile_4 | 2092 | 0.039888 |
| C_corrected_pit_exact_calendar_close_close | missing_any__quintile_5 | 2124 | 0.039688 |
| C_corrected_pit_exact_calendar_close_close | missing_any__quintile_all | 10320 | 0.038945 |
| D_corrected_pit_exact_calendar_next_open_open | missing_any__quintile_1 | 2212 | 0.040876 |
| D_corrected_pit_exact_calendar_next_open_open | missing_any__quintile_2 | 2304 | 0.043930 |
| D_corrected_pit_exact_calendar_next_open_open | missing_any__quintile_3 | 2261 | 0.043099 |
| D_corrected_pit_exact_calendar_next_open_open | missing_any__quintile_4 | 2337 | 0.044559 |
| D_corrected_pit_exact_calendar_next_open_open | missing_any__quintile_5 | 2417 | 0.045162 |
| D_corrected_pit_exact_calendar_next_open_open | missing_any__quintile_all | 11531 | 0.043515 |

## Assessment
- Exact-calendar alignment removes row-count horizon drift from suspended/missing-bar cases by requiring the actual canonical session date. Missing required prices are left missing (no date substitution).
- Missingness is reported separately; see quintile breakdown for concentration.