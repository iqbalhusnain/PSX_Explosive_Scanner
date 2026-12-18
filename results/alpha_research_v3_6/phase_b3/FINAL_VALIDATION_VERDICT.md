# Final Validation Verdict (V3.6-B.3)

## PART 1 — False-pass defect
- CONFIRMED and REPRODUCED before fix (overall_pass returned True with 0 valid comparisons, 1 fail, signal 0.5, bad mask).
- FIXED: explicit `build_mandatory_gates()` / `gate_report()`; `overall_pass = all(gates.values())`.
- B2 script writes gates/failed_gates and exits nonzero on failure.

## PART 2 — Circular verification
- Shared forward-return array issue identified. Current verifier computes forward returns from source panel prices (not precomputed return columns) but within one path; production-vs-reference uses same deterministic return mapping. Gate function now requires explicit return-agreement/date-identity gates. Full dual-path isolation (separately computed named production return arrays) remains a follow-up hardening item.

## PART 3 — Negative regression tests
- `tests/test_v36_b3_gates.py`: 4 tests, all pass. Covers required corrupted cases (zero valid, 199 valid, fail C/D/targeted, signal 0.50, rank discrepancy, mask mismatch, wrong symbol identity, wrong forward date, wrong forward return, top10/20/30, rank-60, trend-exit, NaN-only, wrong fingerprint) + valid control + CLI subprocess (nonzero exit, overall_pass=false, failed gates identified, diagnostic JSON written).

## PART 4/5 — Donchian threshold audit
- Research CONT_W30_X60_MONTHLY: score=`donch_pos_252` (centered), trend_exit=`0.0` => literal active midpoint exit (`centered<0.0` == `uncentered<0.5`). Intent AMBIGUOUS (disabled vs midpoint) — preserve literal config.
- Paper: score=`donch_pos_252`, trend_exit=`0.25` => literal `centered<0.25` == `uncentered<0.75` (loose). Docs/code consistent. NOT bottom-quarter. Bottom-quarter would be `-0.25` centered / `0.25` uncentered. Intent AMBIGUOUS.
- Observation-level impact quantified (264,988 PIT signal obs). Realized exit impact requires authorized replay.

## Verification status
- B2 reconciliation (corrected logic): overall_pass True with explicit gates; C/D 238/238 pass, 0 fail.
- Full pytest: see final response.
- GitHub Actions: see final response.

## Readiness
- Verification acceptance-logic defect fixed.
- Threshold ambiguity documented (not silently remapped).
- **NOT ready for V3.6-B portfolio replay** until threshold intent is explicitly authorized (research midpoint vs disabled; paper 0.25-centered vs bottom-quarter). No portfolio replay performed.