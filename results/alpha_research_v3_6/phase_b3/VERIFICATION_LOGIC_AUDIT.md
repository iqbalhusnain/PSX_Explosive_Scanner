# Verification Logic Audit (V3.6-B.3)

## Confirmed defect (reproduced before fix)
File: `results/alpha_research_v3_6/run_phase_b2_reconcile.py`

Buggy expression:
```python
overall_pass = bool(
    ...mandatory gates...
    and disc_summary["ref_nan_prod_finite"] == 0 if False else True
)
```
Python parses this as `((...gates...) and disc_summary["ref_nan_prod_finite"] == 0) if False else True`, so the whole gate block is bypassed and returns `True`. A second line then ANDed only `missing_vs_finite == 0`.

### Failing-before reproduction (actual)
Input: `valid_numeric_C=0, valid_numeric_D=0, fail_C=1, fail_D=1, signal_max=0.50, rank_max=5.0, missing_mask_ok=False, ref_nan_prod_finite=999, missing_vs_finite=0`.
Result before fix: `overall_pass=True` (both before and after second line). Expected: `False`.
Evidence: `results/alpha_research_v3_6/phase_b3/failing_before_acceptance_logic.json`.

## Fix (passing-after)
- Replaced with explicit `build_mandatory_gates()` / `gate_report()` in `results/alpha_research_v3_6/phase_b2_gates.py`.
- `overall_pass = all(mandatory_gates.values())` (no hardcoded pass; missing evidence => False).
- B2 script now writes `gates`, `failed_gates`, and exits nonzero on any mandatory failure.
- A1 verifier (`run_phase_a1_independent_verify.py`) also exits nonzero on mandatory gate failure.

## Mandatory gates (explicit, from actual results)
1. `panel_fingerprint_ok`
2. `min_200_valid_C`
3. `min_200_valid_D`
4. `zero_fail_C`
5. `zero_fail_D`
6. `zero_fail_targeted`
7. `signal_values_within_tolerance`
8. `signal_ranks_reconciled`
9. `missing_value_mask_exact_match`
10. `eligible_symbol_identities_exact_match`
11. `forward_return_date_identities_exact_match`
12. `forward_return_numeric_agreement`
13. `top10_membership_agreement`
14. `top20_membership_agreement`
15. `top30_membership_agreement`
16. `rank60_exit_membership_agreement`
17. `trend_exit_agreement_correctly_mapped`

## Circular verification note
A1 compares reference vs stored signal and computes IC using forward returns reconstructed from source panel prices (not precomputed return columns), but return arrays are computed in one shared mapping path. Gate function now requires explicit return-agreement/date-identity gates. Full dual-path isolation (separately named production return arrays) is a follow-up hardening item; no precomputed return column is reused as proof.

## Negative regression tests
`tests/test_v36_b3_gates.py` exercises the actual acceptance function. All 16 required corrupted cases fail independently; valid control passes. CLI subprocess test confirms nonzero exit, `overall_pass=false`, failed gates identified, diagnostic JSON written.
