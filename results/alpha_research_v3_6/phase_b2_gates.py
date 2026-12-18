from __future__ import annotations

from typing import Any


def evaluate_overall_pass(gates: dict[str, bool]) -> bool:
    """Overall pass is true only when every mandatory gate is True."""
    if not gates:
        return False
    return all(bool(v) is True for v in gates.values())


def build_mandatory_gates(
    *,
    panel_fingerprint_ok: bool,
    c_valid_numeric: int,
    d_valid_numeric: int,
    c_fail: int,
    d_fail: int,
    targeted_fail: int,
    signal_max_abs_err: float | None,
    signal_tol: float,
    rank_max_abs_err: float | None,
    rank_tol: float,
    missing_mask_match: bool,
    eligible_symbol_identity_ok: bool,
    forward_return_date_identity_ok: bool,
    forward_return_numeric_max_abs_err: float | None,
    return_tol: float,
    top10_membership_mismatches: int,
    top20_membership_mismatches: int,
    top30_membership_mismatches: int,
    rank60_exit_membership_mismatches: int,
    trend_exit_membership_mismatches: int,
    min_valid_comparisons: int = 200,
) -> dict[str, bool]:
    """Build explicit mandatory boolean gates from actual verification results.

    Missing mandatory evidence (None) yields FAIL, never PASS.
    """
    def leq_tol(value: float | None, tol: float) -> bool:
        return value is not None and float(value) <= float(tol)

    def zero_or_fail(v):
        return v is not None and int(v) == 0

    gates = {
        "panel_fingerprint_ok": bool(panel_fingerprint_ok),
        "min_200_valid_C": int(c_valid_numeric) >= int(min_valid_comparisons),
        "min_200_valid_D": int(d_valid_numeric) >= int(min_valid_comparisons),
        "zero_fail_C": int(c_fail) == 0,
        "zero_fail_D": int(d_fail) == 0,
        "zero_fail_targeted": int(targeted_fail) == 0,
        "signal_values_within_tolerance": leq_tol(signal_max_abs_err, signal_tol),
        "signal_ranks_reconciled": leq_tol(rank_max_abs_err, rank_tol),
        "missing_value_mask_exact_match": bool(missing_mask_match),
        "eligible_symbol_identities_exact_match": bool(eligible_symbol_identity_ok),
        "forward_return_date_identities_exact_match": bool(forward_return_date_identity_ok),
        "forward_return_numeric_agreement": leq_tol(forward_return_numeric_max_abs_err, return_tol),
        "top10_membership_agreement": zero_or_fail(top10_membership_mismatches),
        "top20_membership_agreement": zero_or_fail(top20_membership_mismatches),
        "top30_membership_agreement": zero_or_fail(top30_membership_mismatches),
        "rank60_exit_membership_agreement": zero_or_fail(rank60_exit_membership_mismatches),
        "trend_exit_agreement_correctly_mapped": zero_or_fail(trend_exit_membership_mismatches),
    }
    return gates


def summarize_gate_failures(gates: dict[str, bool]) -> list[str]:
    return [k for k, v in gates.items() if not bool(v)]


def gate_report(gates: dict[str, bool]) -> dict[str, Any]:
    failures = summarize_gate_failures(gates)
    return {
        "gates": gates,
        "failed_gates": failures,
        "overall_pass": evaluate_overall_pass(gates),
    }


def _cli(argv=None):
    import argparse, json
    from pathlib import Path
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="JSON file with gate inputs")
    ap.add_argument("--out", required=True, help="Output JSON path")
    args = ap.parse_args(argv)
    inp = json.loads(Path(args.input).read_text(encoding="utf-8"))
    report = gate_report(build_mandatory_gates(**inp))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    if not report["overall_pass"]:
        raise SystemExit(2)


if __name__ == "__main__":
    _cli()
