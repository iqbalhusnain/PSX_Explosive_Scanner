# MANIFEST — alpha_research_v3

All files are regenerated from `daily_research.parquet` (V2, read-only) and the V1 `costs.py` model. No V1 or V2 file was modified. Large parquet caches are intentionally excluded and can be rebuilt with `build_v3_dataset.py`.

| path | bytes | type |
|---|---|---|
| audit_v2.py | 31,458 | text |
| build_v3_dataset.py | 1,175 | text |
| configs/donchian.json | 525 | text |
| configs/frozen_candidates.json | 2,033 | text |
| configs/paper_trading.json | 1,638 | text |
| configs/walkforward_v3.json | 365 | text |
| CONTINUOUS_PORTFOLIO_REPORT.md | 2,702 | text |
| DONCHIAN_SIGNAL_RESEARCH.md | 2,712 | text |
| equity_curves/BASE_FIXED60_N10.csv | 177,213 | text |
| equity_curves/BASE_FIXED60_N20.csv | 177,562 | text |
| equity_curves/CONT_W10_X40_MONTHLY.csv | 393,768 | text |
| equity_curves/CONT_W20_X40_WEEKLY.csv | 386,954 | text |
| equity_curves/CONT_W20_X60_BIWEEKLY_VOL.csv | 366,568 | text |
| equity_curves/CONT_W30_X60_MONTHLY.csv | 392,644 | text |
| FACTOR_DECOMPOSITION.md | 1,599 | text |
| FINAL_ALPHA_REPORT_V3.md | 4,649 | text |
| MANIFEST.md | 3,318 | text |
| PAPER_TRADING_PROTOCOL.md | 5,032 | text |
| PARAMETER_ROBUSTNESS.md | 2,330 | text |
| portfolio_v3.py | 17,824 | text |
| results/audit_results.json | 15,112 | text |
| results/continuous_portfolio_summary.csv | 2,998 | text |
| results/experiment_registry.csv | 986 | text |
| results/factor_decomposition.csv | 3,356 | text |
| results/parameter_robustness.csv | 12,129 | text |
| results/position_history_BASE_FIXED60_N10.csv | 9,841 | text |
| results/position_history_BASE_FIXED60_N20.csv | 20,311 | text |
| results/position_history_CONT_W10_X40_MONTHLY.csv | 3,000,037 | text |
| results/position_history_CONT_W20_X40_WEEKLY.csv | 4,375,239 | text |
| results/position_history_CONT_W20_X60_BIWEEKLY_VOL.csv | 2,748,105 | text |
| results/position_history_CONT_W30_X60_MONTHLY.csv | 3,823,499 | text |
| results/signal_books.csv | 2,379 | text |
| results/signal_deciles.csv | 884 | text |
| results/signal_ic.csv | 2,306 | text |
| results/survivorship_sensitivity.csv | 1,634 | text |
| results/turnover_optimization.csv | 42,441 | text |
| results/walkforward_v3_folds.csv | 3,639 | text |
| results/walkforward_v3_selection.csv | 419 | text |
| results/walkforward_v3_summary.json | 11,096 | text |
| run_portfolio_v3.py | 17,141 | text |
| run_signal_research.py | 11,462 | text |
| run_walkforward_v3.py | 8,643 | text |
| SURVIVORSHIP_ANALYSIS.md | 1,072 | text |
| tests/test_v3_research.py | 5,574 | text |
| trade_logs/BASE_FIXED60_N10_trades.csv | 18,339 | text |
| trade_logs/BASE_FIXED60_N20_trades.csv | 36,505 | text |
| trade_logs/CONT_W10_X40_MONTHLY_trades.csv | 165,308 | text |
| trade_logs/CONT_W20_X40_WEEKLY_trades.csv | 301,669 | text |
| trade_logs/CONT_W20_X60_BIWEEKLY_VOL_trades.csv | 94,887 | text |
| trade_logs/CONT_W30_X60_MONTHLY_trades.csv | 153,411 | text |
| TURNOVER_OPTIMIZATION.md | 3,044 | text |
| V2_AUDIT.md | 7,296 | text |
| v3lib.py | 23,372 | text |
| WALK_FORWARD_REPORT_V3.md | 2,511 | text |
| write_final_report.py | 9,125 | text |

**Git note:** only this sanitised V3 tree is copied into the public results directory. Parquet caches, private absolute paths, credentials and databases are never pushed.
