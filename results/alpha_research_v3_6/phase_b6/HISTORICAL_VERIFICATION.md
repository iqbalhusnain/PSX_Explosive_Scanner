# V3.6-B.6 Phase 1 — Historical Verification

## Verdict

**FAIL — mandatory gates failed. Stopped before Phase 2 portfolio replays.**

- `overall_pass = false`
- Failed gates: `zero_fail_D, forward_return_numeric_agreement`
- No thresholds were relaxed, no observations were excluded, and no gates were redefined.
- Per Phase 1 instructions, the nine portfolio replays and Phase 2–7 deliverables were **not** started.

## Inputs and repository verification

- Repository branch: `main`
- Starting HEAD / origin/main matched `33c5f712de5863bd06e68ba6afe60d600ae615d9`
- Private panel: `.private_v351_tmp/v31_research_rebuilt.parquet` (local only, not committed)
- Panel SHA256 verified: `24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0`
- Frozen protocol: `results/alpha_research_v3_6/FROZEN_VALIDATION_PROTOCOL.md`
- Threshold mapping: `results/alpha_research_v3_6/phase_b4/FROZEN_THRESHOLD_MAPPING.md`
- Historical verification command:

```powershell
python results/alpha_research_v3_6/run_phase_b2_reconcile.py `
  --panel .private_v351_tmp/v31_research_rebuilt.parquet `
  --out results/alpha_research_v3_6/phase_b6/historical_verification
```

## Coverage and frozen tolerances

- Sample dates attempted: 240
- Targeted dates attempted: 34
- Combined date evaluations: 274
- Tolerances: signal `1e-06`, rank `1.0`, forward return `1e-06`, IC `5e-05`; identities/dates/masks/membership exact

## Gate-by-gate results (all 17 gates regenerated fresh)

| # | Gate | Observed | Threshold | Evaluable count | Result | Failure reason |
|---:|---|---|---|---|---|---|
| 1 | `panel_fingerprint_ok` | SHA256 match (24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0) | exact SHA256 match to expected private panel | 1 panel file | PASS |  |
| 2 | `min_200_valid_C` | 238 | >= 200 valid numeric C comparisons | attempted=240, valid_numeric=238, not_evaluable=2 | PASS |  |
| 3 | `min_200_valid_D` | 238 | >= 200 valid numeric D comparisons | attempted=240, valid_numeric=238, not_evaluable=2 | PASS |  |
| 4 | `zero_fail_C` | 0 | == 0 C failures | valid_numeric=238, pass=238, fail=0 | PASS |  |
| 5 | `zero_fail_D` | 4 | == 0 D failures | valid_numeric=238, pass=234, fail=4 | FAIL | 4 D comparisons exceeded IC_TOL=5e-05: 2016-09-06 (0.000198575258); 2021-06-29 (0.0001386171535); 2023-11-24 (8.682533347e-05); 2025-03-11 (0.000175844947). Each is a genuine float32 production-return vs float64 reference rank/tie difference; tolerances were not relaxed and observations were not excluded. |
| 6 | `zero_fail_targeted` | 0 | == 0 targeted failures (C and D combined) | targeted C valid=31 (fail=0); targeted D valid=31 (fail=0) | PASS |  |
| 7 | `signal_values_within_tolerance` | 5.066394805908203e-07 | <= 1e-06 | combined 274 date evaluations (sample=240, targeted=34) | PASS |  |
| 8 | `signal_ranks_reconciled` | 1.0 | <= 1.0 | combined 274 date evaluations | PASS |  |
| 9 | `missing_value_mask_exact_match` | signal mask all match=True; C missing-vs-finite=0; D missing-vs-finite=0 | exact mask match; zero missing-vs-finite | combined 274 date evaluations; 50903 finite return comparisons; panel-level missing_vs_finite=0 | PASS |  |
| 10 | `eligible_symbol_identities_exact_match` | 0 | == 0 eligible-symbol mismatches | combined 274 date evaluations | PASS |  |
| 11 | `forward_return_date_identities_exact_match` | 0 | == 0 forward-date mismatches | combined 274 date evaluations; production output dates and calendars checked against independent reference dates | PASS |  |
| 12 | `forward_return_numeric_agreement` | 3.5212839861742395e-05 | <= 1e-06 | C comparisons=25498 (max abs err=1.8242184637529132e-05); D comparisons=25405 (max abs err=3.5212839861742395e-05); 270/274 date rows exceed RET_TOL | FAIL | Observed combined max abs return error 3.5212839861742395e-05 > RET_TOL=1e-06 (C max=1.8242184637529132e-05, D max=3.5212839861742395e-05; 270/274 date rows exceed tolerance). Production output columns are computed in float32 from the float32 source panel; the independent reference computes returns in float64 from the same raw source prices. All 5 production-output corruption regressions still fail under this verifier. |
| 13 | `top10_membership_agreement` | 0 | == 0 membership changes | 200 boundary-impact dates (n_eligible 47..191) | PASS |  |
| 14 | `top20_membership_agreement` | 0 | == 0 membership changes | 200 boundary-impact dates | PASS |  |
| 15 | `top30_membership_agreement` | 0 | == 0 membership changes | 200 boundary-impact dates | PASS |  |
| 16 | `rank60_exit_membership_agreement` | 0 | == 0 membership changes | 200 boundary-impact dates | PASS |  |
| 17 | `trend_exit_agreement_correctly_mapped` | 0 | == 0 membership changes (both thresholds strict <) | 200 boundary-impact dates; research centered<0.00=0, uncentered<0.50=0, precision_diff=0; paper centered<0.25=0, uncentered<0.75=0, precision_diff=0 | PASS |  |

## Independent C/D comparison counts

| Block | Attempted | Valid numeric | Pass | Fail | Not evaluable | Max abs IC err |
|---|---:|---:|---:|---:|---:|---:|
| C (sample) | 240 | 238 | 238 | 0 | 2 | 3.3874686075942295e-05 |
| D (sample) | 240 | 238 | 234 | 4 | 2 | 0.00019857525796734832 |
| C (targeted) | 34 | 31 | 31 | 0 | 3 | 3.3874686075942295e-05 |
| D (targeted) | 34 | 31 | 31 | 0 | 3 | 1.541948879763e-05 |

## Failure evidence and diagnosis

### 1. Forward-return numeric agreement (`forward_return_numeric_agreement`)

- Frozen threshold: `<= 1e-06`
- Observed combined max abs error: `3.5212839861742395e-05`
- C max abs error: `1.8242184637529132e-05` across 25498 finite comparisons
- D max abs error: `3.5212839861742395e-05` across 25405 finite comparisons
- Date rows exceeding tolerance: 270/274
- Missing-vs-finite discrepancies: C=0, D=0
- Root cause: actual production output columns are `float32` (source panel `adj_close`/`adj_open` are `float32` and `add_exact_calendar_returns` performs Series arithmetic in that dtype), while the independent reference computes its own returns in `float64` from the same raw source prices. Casting production outputs to `float64` does not restore precision. The precision difference exceeds the frozen return tolerance.

### 2. D IC zero-fail gate (`zero_fail_D`)

- Frozen threshold: `4 == 0`; observed `4` failures among 238 valid D comparisons (IC tolerance `5e-05`).
- Failing D dates (all `sample`):

| Date | n_valid_D | IC reference | IC production | Abs err |
|---|---:|---:|---:|---:|
| 2016-09-06 | 98 | 0.157627089898907 | 0.1578256651568744 | 0.0001985752579673 |
| 2021-06-29 | 123 | 0.0236810029606178 | 0.0235423858071285 | 0.0001386171534893 |
| 2023-11-24 | 120 | 0.2194176320112483 | 0.219330806677781 | 8.68253334672664e-05 |
| 2025-03-11 | 113 | 0.2838535818647474 | 0.2840294268117931 | 0.0001758449470457 |

- Cause: the tiny `float32` return differences create or break rank ties in D returns (rank-average tie handling changes), moving Spearman IC by more than `IC_TOL=5e-5` on those four dates even though C IC and all date/return identities agree.
- The targeted C/D comparisons all pass (31/31 C, 31/31 D) but cannot override sample failures.

### 3. Passing controls

- Signal values max abs error `5.066394805908203e-07` within `1e-06`; rank max abs error `1.0` within `1.0`.
- Eligible-symbol mismatches total `0`; forward-date mismatches total `0`; missing-mask mismatches total `0`.
- Boundary impact on 200 dates (eligible universe 47–191): top10/top20/top30/rank60 max membership changes all `0`.
- Both authorized trend-exit thresholds pass with strict `<`: research centered `<0.00` = uncentered `<0.50` (mismatches 0/0, precision diff 0); paper centered `<0.25` = uncentered `<0.75` (mismatches 0/0, precision diff 0).

## Consequence

Per the assignment stop condition, Phases 2–7 (nine portfolio replays A10/A20/A40, B10/B20/B40, C10/C20/C40, independent accounting, baseline reproduction, economic results, cost-stress decomposition) were **not executed**, and no portfolio result CSV files were created. No portfolio numbers or economic conclusions are claimed here.

## Privacy

Only aggregate/privacy-safe outputs are committed under `results/alpha_research_v3_6/phase_b6/`: gate table, summary, manifest, per-date aggregate verification evidence, and boundary-impact aggregate evidence. The private panel and raw reconcile security-level detail files remain local and untracked.
