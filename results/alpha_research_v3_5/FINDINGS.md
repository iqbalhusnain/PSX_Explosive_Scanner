# V3.5 Reproduction / Accounting Validation Notes

## What was executed (real, local)

- Environment: Windows, Python 3.13.12, pytest 9.0.2.
- Working repo: `D:\github\PSX_Explosive_Scanner` at `main` / `64a78559ea0b70af9c6b2aafaaa8c197db28cd5e` before V3.5 edits.
- Full test suite after V3.5 gap-closure: **220 passed, 4 skipped, 0 failed**.
- Targeted V3.4/V3.5 reconciliation tests:
  - `tests/test_v34_reconciliation.py`: **133 passed** (33 named scenarios x 4 cost/tax modes + 1 count test). Named scenarios now include continuous rank-buffer exits, inv-vol unequal-vol sizing, netted rollover partial overlap, suspended holding at rebalance, and frozen-config-shape cases.
  - `tests/test_v34_randomized.py`: **8 passed** (500 deterministic scenarios, master seed `20261215`, no failing seeds).
- Synthetic reconciliation max abs diffs (from `results/alpha_research_v3_5/synthetic_reconciliation_summary.json`):
  - named: strategy max `0.0`; benchmark/weighted max `1.3322676295501878e-15` (<=1e-12).
  - randomized (500): strategy max `1.0408340855860843e-17`; benchmark/weighted max `1.7763568394002505e-15`; failing seeds `[]`.

## V3.4 gap-closure changes made

- Extended `tests/reference_shares_cash.py` fixed-mode reference to also support continuous-mode logic used by frozen candidates (rank-buffer exit, min/max hold, trend exit, partial rebalance, inv-vol sizing, rebalance frequency) while remaining independent of production accounting functions.
- Extended `tests/test_v34_reconciliation.py`:
  - added continuous/inv-vol/netted-partial-overlap/suspended-at-rebalance/frozen-config-shape deterministic scenarios;
  - asserted exact date-index identity before array comparisons;
  - asserted trade/rejection identity/order fields and row counts;
  - recorded benchmark max errors separately.
- Extended `tests/test_v34_randomized.py` to report strategy-vs-benchmark max error fields.

## Historical PSX data availability

**NOT RUN (real data unavailable in workspace).**

Searched local workspace for private panel/factor parquets/CSVs (`*daily_research*`, `*daily_panel*`, `*v3_panel*`, `*v3_factors*`, `*.parquet`): none found.
Expected V3 paths missing: `results/alpha_research_v3/results/v3_panel.parquet`, `results/alpha_research_v3/results/v3_factors.parquet`.
V2 inputs also missing: `results/alpha_research_v2/daily_research.parquet` etc.
Env vars unset: `V2_DIR`, `V1_DIR`, `V3_RESEARCH`, `V2_PANEL`, `V3_OUT`.

## What could not be honestly reproduced

- Real historical independent shares+cash reconciliation against actual PSX bars: **NOT RUN** (no private data).
- Frozen V3.1/V4 candidate reruns on actual historical data: **NOT RUN** (no private data).
- Original V3 engine replay on identical historical dataset: **NOT RUN** (no private data).
- V4 report regeneration from executable source-of-truth: **NOT POSSIBLE FROM CURRENT WORKSPACE** (no V4 generation script; V4 equity_curves/trade_logs dirs are empty; V4 markdown appears manually compiled and has narrative inconsistencies vs saved V3 artifacts).

## Frozen-candidate reproducibility map (source inspection)

- `results/alpha_research_v3/run_portfolio_v3.py` and `run_walkforward_v3.py` import `portfolio_v3`/`v3lib` (original V3 engine), not `results/alpha_research_v3_1/v31_engine.py`.
- V4 manifest/reports claim V3.1-corrected-engine results, but no runnable V4 script and no V4 raw result files are present in workspace.
- Therefore published V3/V4 numbers cannot be independently attributed/replayed here without the private dataset and the original execution environment/artifacts.

## Fixed-cohort rollover rule (required before historical rerun)

Published BASE_FIXED60 candidates (V3 fixed-cohort evaluator) do not document V3.1 rollover semantics. V3.1 supports `legacy`/`replacement`/`netted` (default `legacy`).
**Decision rule (pre-registered for V3.5):** do not choose on performance. If historical rerun is executed, report `replacement` and `netted` side-by-side for BASE_FIXED60_N10/N20 and label `legacy` as engine default only; any single-rule claim requires documented intent from original research notes (not found in workspace).

## Verdict impact

- Synthetic/accounting reconciliation: PASS within tolerance (`abs<=1e-10`, `rel<=1e-9`) for all executed deterministic/randomized scenarios.
- Real-data historical reconciliation: NOT RUN.
- V3.1/V4 frozen-candidate historical reproduction: NOT RUN.
- Classification `B — Predictive signal exists but is economically untradeable`: **PROVISIONAL / UNCHANGED BY V3.5** because the required actual-data accounting validation and frozen-candidate historical rerun could not be executed locally. V3.5 closes synthetic test gaps but does not provide new historical performance evidence.

## Required next action when private data is available

Run:

```powershell
cd D:\github\PSX_Explosive_Scanner
$env:V3_RESEARCH='C:\path\to\daily_research.parquet'   # private/local only
$env:V3_FACTORS='C:\path\to\v3_factors.parquet'         # optional
python results/alpha_research_v3_5/run_historical_reconciliation.py --panel $env:V3_RESEARCH --factors $env:V3_FACTORS --candidates results/alpha_research_v3/configs/frozen_candidates.json --out results/alpha_research_v3_5/historical_reconciliation
```

Expected panel schema (minimum): `date,symbol,adj_open,adj_high,adj_low,adj_close,Raw Open,Raw Close,Raw High,Raw Low,Volume,adv20_rs_m,eligible,extreme_move,bar_no,Gap Sessions` plus score column used by candidates (default `donch_pos_252` / score as configured). The runner fingerprints rows/symbols/date range/duplicate keys and raw/adjusted coverage before reconciliation.
