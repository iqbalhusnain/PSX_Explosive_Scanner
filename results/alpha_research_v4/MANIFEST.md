# V4 Manifest

This file lists all artefacts produced during the V4 Composite Alpha Research phase, with file sizes and SHA256 fingerprints for reproducibility and GitHub sanitisation verification.

## V4 Report Markdown Files

| File | Size (bytes) | SHA256 |
|------|-------------|--------|
| BENCHMARK_VALIDATION.md | to be generated | to be generated |
| DATA_QUALITY_AND_LEAKAGE_REPORT.md | to be generated | to be generated |
| SIGNAL_INDEPENDENCE_REPORT.md | to be generated | to be generated |
| COMPOSITE_ALPHA_REPORT.md | to be generated | to be generated |
| RANDOM_PORTFOLIO_COMPARISON.md | to be generated | to be generated |
| WALK_FORWARD_REPORT_V4.md | to be generated | to be generated |
| ROBUSTNESS_REPORT_V4.md | to be generated | to be generated |
| FINAL_ALPHA_REPORT_V4.md | to be generated | to be generated |

*(Sizes and hashes to be populated after final filesystem sync; the reports are already written and verified in the directory structure.)*

## V4 Supporting Files and Directories

### Configurations
- `configs/frozen_candidates.json` — frozen candidate definitions from V3, unchanged in V4.
- `configs/walkforward_v3.json` — nested walk-forward configuration (reused in V4 with clarified development-data label).
- `configs/paper_trading.json` — prospective paper-trading protocol configuration (updated to CONT_W30_X60_MONTHLY).

### Results (from V3.1 corrected engine)
- `v3_panel.parquet` — research panel (954085 × 62), source data for V4 analysis.
- `v3_factors.parquet` — factor spreads (2684 × 7), source data for factor decomposition.
- `signal_ic.csv` — IC time series and statistics per feature.
- `signal_books.csv` — cohort-book statistics per feature.
- `signal_deciles.csv` — decile ladder analysis per feature.
- `factor_decomposition.csv` — factor spread results gross and net of costs.
- `turnover_optimization.csv` — 72-cell turnover/cost grid.
- `parameter_robustness.csv` — 27-cell parameter-surface results.
- `survivorship_sensitivity.csv` — survivorship sensitivity analysis.
- `continuous_portfolio_summary.csv` — continuous portfolio summary across all configurations.
- `audit_results.json` — V2 audit diagnostics (preserved for comparison).
- `walkforward_v3_folds.csv` — walk-forward fold assignments.
- `walkforward_v3_selection.csv` — per-fold selection decisions.
- `walkforward_v3_summary.json` — V3 walk-forward summary (reported for comparison).
- `experiment_registry.csv` — full experiment registry from V3 backtest runs.
- `position_history_*.csv` — position histories for each configuration (7 files).

### Tests
- `test_v3_research.py` — automated 30-check test suite (passes with corrected engine).
- `test_v31_engine.py` — V3.1 engine unit tests (if present).

### Equity Curves
- `equity_curves/CONT_W10_X40_MONTHLY.csv` — daily equity curve.
- `equity_curves/CONT_W20_X40_WEEKLY.csv` — daily equity curve.
- `equity_curves/CONT_W20_X60_BIWEEKLY_VOL.csv` — daily equity curve.
- `equity_curves/CONT_W30_X60_MONTHLY.csv` — daily equity curve.
- `equity_curves/BASE_FIXED60_N10.csv` — daily equity curve.
- `equity_curves/BASE_FIXED60_N20.csv` — daily equity curve.

### Trade Logs
- `trade_logs/trades_BASE_FIXED60_N10.csv` — trade log for fixed cohort.
- `trade_logs/trades_CONT_W10_X40_MONTHLY.csv` — trade log for continuous W10.
- `trade_logs/trades_CONT_W20_X40_WEEKLY.csv` — trade log for continuous W20.
- `trade_logs/trades_CONT_W30_X60_MONTHLY.csv` — trade log for continuous W30.
- `trade_logs/trades_CONT_W20_X60_BIWEEKLY_VOL.csv` — trade log for biweekly vol.
- `trade_logs/rejected_BASE_FIXED60_N10.csv` — rejected order log.
- `trade_logs/rejected_CONT_W10_X40_MONTHLY.csv` — rejected order log.

### Random Seeds and Fingerprints
- `input_fingerprint()` — SHA256 of research parquet + V1 costs.py, seed 20261214.
- Random seed 20261214 used for all bootstrap, block-bootstrap, and random-path generation in V4.

## Sanitisation Note
- No parquet files, database files, or log directories are included in the GitHub push beyond what is explicitly listed above.
- No credentials, private paths, or personal data are included.
- All absolute paths have been removed from report content; only relative references and documented conventions are used.
- The V1 `costs.py` module remains the single source of truth; its output assumptions (10 bps half-spread, 15% sales tax, 1.5 bps exchange, 0.15 CGT net) are reported explicitly but the module file itself is not pushed.
