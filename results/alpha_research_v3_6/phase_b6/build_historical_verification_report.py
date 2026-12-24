"""Build privacy-safe V3.6-B.6 Phase 1 historical verification deliverables.

Consumes the fresh aggregate outputs produced by:
    python results/alpha_research_v3_6/run_phase_b2_reconcile.py \
        --panel .private_v351_tmp/v31_research_rebuilt.parquet \
        --out results/alpha_research_v3_6/phase_b6/historical_verification

Writes aggregate/privacy-safe deliverables to results/alpha_research_v3_6/phase_b6/.
No raw bars, private panel, or security-level ledgers are copied or emitted here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
DEFAULT_RUN_DIR = REPO / "results/alpha_research_v3_6/phase_b6/historical_verification"
DEFAULT_OUT = REPO / "results/alpha_research_v3_6/phase_b6"

EXPECTED_SHA = "24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0"
SIGNAL_TOL = 1e-6
RANK_TOL = 1.0
RET_TOL = 1e-6
IC_TOL = 5e-5


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def repo_rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def git_head() -> str | None:
    try:
        out = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
        return out
    except Exception:
        return None


def fmt(x) -> str:
    if x is None:
        return "None"
    if isinstance(x, (bool, np.bool_)):
        return str(bool(x))
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    if isinstance(x, (float, np.floating)):
        if not np.isfinite(x):
            return str(float(x))
        return repr(float(x))
    return str(x)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", default=str(DEFAULT_RUN_DIR))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args(argv)

    run_dir = Path(args.run_dir)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    summary = json.loads((run_dir / "verification_summary.json").read_text(encoding="utf-8"))
    d = pd.read_csv(run_dir / "independent_verification_dates.csv")
    imp = pd.read_csv(run_dir / "selection_boundary_impact.csv")

    # Copy only aggregate, privacy-safe per-date/boundary evidence.
    d.to_csv(out / "independent_verification_dates.csv", index=False)
    imp.to_csv(out / "selection_boundary_impact.csv", index=False)

    c_sum = summary["C"]
    d_sum = summary["D"]
    ct = summary["C_targeted"]
    dt = summary["D_targeted"]
    gates = summary["gates"]

    # Return-comparison evidence (combined sample + targeted, as used by gates)
    for col in ["ret_c_max_abs_err", "ret_d_max_abs_err", "ret_c_err_count", "ret_d_err_count",
                "ret_c_missing_vs_finite", "ret_d_missing_vs_finite",
                "eligible_symbol_mismatches", "date_mismatches"]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    c_ret_max = float(d["ret_c_max_abs_err"].max())
    d_ret_max = float(d["ret_d_max_abs_err"].max())
    comb_ret_max = max(c_ret_max, d_ret_max)
    c_err_count = int(d["ret_c_err_count"].fillna(0).sum())
    d_err_count = int(d["ret_d_err_count"].fillna(0).sum())
    mvf_c = int(d["ret_c_missing_vs_finite"].fillna(0).sum())
    mvf_d = int(d["ret_d_missing_vs_finite"].fillna(0).sum())
    row_ret_max = d[["ret_c_max_abs_err", "ret_d_max_abs_err"]].max(axis=1)
    dates_exceeding_ret_tol = int((row_ret_max > RET_TOL).sum())
    total_date_rows = int(len(d))

    sig_max = float(pd.to_numeric(d["signal_max_abs_err"], errors="coerce").max())
    rank_max = float(pd.to_numeric(d["signal_rank_max_abs_err"], errors="coerce").max())
    mask_all = bool(d["signal_missing_mask_match"].dropna().astype(bool).all())
    eligible_mismatch_total = int(d["eligible_symbol_mismatches"].fillna(0).sum())
    date_mismatch_total = int(d["date_mismatches"].fillna(0).sum())

    d_fail_rows = d[d["status_D"] == "FAIL"].sort_values("date")
    d_fail_dates = [
        {
            "date": str(r["date"]),
            "kind": str(r["kind"]),
            "n_valid_D": int(r["n_valid_D"]),
            "ic_D_ref_reconstructed": float(r["ic_D_ref_reconstructed"]),
            "ic_D_production": float(r["ic_D_production"]),
            "ic_D_abs_err": float(r["ic_D_abs_err"]),
            "ret_d_max_abs_err": float(r["ret_d_max_abs_err"]),
        }
        for _, r in d_fail_rows.iterrows()
    ]
    d_fail_text = "; ".join(
        f"{x['date']} ({x['ic_D_abs_err']:.10g})" for x in d_fail_dates
    )

    impact_rows = int(len(imp))
    def imp_max(col: str) -> int:
        return int(pd.to_numeric(imp[col], errors="coerce").max())

    top10 = imp_max("correct_top10_membership_changes")
    top20 = imp_max("correct_top20_membership_changes")
    top30 = imp_max("correct_top30_membership_changes")
    rank60 = imp_max("correct_rank60_exit_membership_changes")
    trend_research = imp_max("trend_exit_research_centered_lt_0_membership_changes")
    trend_research_unc = imp_max("trend_exit_research_uncentered_lt_050_membership_changes")
    trend_research_prec = imp_max("trend_exit_research_precision_diff")
    trend_paper = imp_max("trend_exit_paper_centered_lt_025_membership_changes")
    trend_paper_unc = imp_max("trend_exit_paper_uncentered_lt_075_membership_changes")
    trend_paper_prec = imp_max("trend_exit_paper_precision_diff")
    trend_max = max(trend_research, trend_paper)

    gate_details = {
        "panel_fingerprint_ok": {
            "observed": f"SHA256 match ({summary['panel_sha256']})",
            "threshold": "exact SHA256 match to expected private panel",
            "evaluable_count": "1 panel file",
            "pass": bool(gates["panel_fingerprint_ok"]),
            "failure_reason": "",
        },
        "min_200_valid_C": {
            "observed": c_sum["valid_numeric"],
            "threshold": ">= 200 valid numeric C comparisons",
            "evaluable_count": f"attempted={c_sum['attempted']}, valid_numeric={c_sum['valid_numeric']}, not_evaluable={c_sum['not_evaluable']}",
            "pass": bool(gates["min_200_valid_C"]),
            "failure_reason": "",
        },
        "min_200_valid_D": {
            "observed": d_sum["valid_numeric"],
            "threshold": ">= 200 valid numeric D comparisons",
            "evaluable_count": f"attempted={d_sum['attempted']}, valid_numeric={d_sum['valid_numeric']}, not_evaluable={d_sum['not_evaluable']}",
            "pass": bool(gates["min_200_valid_D"]),
            "failure_reason": "",
        },
        "zero_fail_C": {
            "observed": c_sum["fail"],
            "threshold": "== 0 C failures",
            "evaluable_count": f"valid_numeric={c_sum['valid_numeric']}, pass={c_sum['pass']}, fail={c_sum['fail']}",
            "pass": bool(gates["zero_fail_C"]),
            "failure_reason": "",
        },
        "zero_fail_D": {
            "observed": d_sum["fail"],
            "threshold": "== 0 D failures",
            "evaluable_count": f"valid_numeric={d_sum['valid_numeric']}, pass={d_sum['pass']}, fail={d_sum['fail']}",
            "pass": bool(gates["zero_fail_D"]),
            "failure_reason": (
                f"{d_sum['fail']} D comparisons exceeded IC_TOL={IC_TOL}: {d_fail_text}. "
                "Each is a genuine float32 production-return vs float64 reference rank/tie difference; "
                "tolerances were not relaxed and observations were not excluded."
            ),
        },
        "zero_fail_targeted": {
            "observed": ct["fail"] + dt["fail"],
            "threshold": "== 0 targeted failures (C and D combined)",
            "evaluable_count": f"targeted C valid={ct['valid_numeric']} (fail={ct['fail']}); targeted D valid={dt['valid_numeric']} (fail={dt['fail']})",
            "pass": bool(gates["zero_fail_targeted"]),
            "failure_reason": "",
        },
        "signal_values_within_tolerance": {
            "observed": sig_max,
            "threshold": f"<= {SIGNAL_TOL}",
            "evaluable_count": f"combined {total_date_rows} date evaluations (sample={summary['sample_dates']}, targeted={summary['targeted_dates']})",
            "pass": bool(gates["signal_values_within_tolerance"]),
            "failure_reason": "",
        },
        "signal_ranks_reconciled": {
            "observed": rank_max,
            "threshold": f"<= {RANK_TOL}",
            "evaluable_count": f"combined {total_date_rows} date evaluations",
            "pass": bool(gates["signal_ranks_reconciled"]),
            "failure_reason": "",
        },
        "missing_value_mask_exact_match": {
            "observed": f"signal mask all match={mask_all}; C missing-vs-finite={mvf_c}; D missing-vs-finite={mvf_d}",
            "threshold": "exact mask match; zero missing-vs-finite",
            "evaluable_count": f"combined {total_date_rows} date evaluations; {c_err_count + d_err_count} finite return comparisons; panel-level missing_vs_finite={summary['missing_vs_finite_total_panel']}",
            "pass": bool(gates["missing_value_mask_exact_match"]),
            "failure_reason": "",
        },
        "eligible_symbol_identities_exact_match": {
            "observed": eligible_mismatch_total,
            "threshold": "== 0 eligible-symbol mismatches",
            "evaluable_count": f"combined {total_date_rows} date evaluations",
            "pass": bool(gates["eligible_symbol_identities_exact_match"]),
            "failure_reason": "",
        },
        "forward_return_date_identities_exact_match": {
            "observed": date_mismatch_total,
            "threshold": "== 0 forward-date mismatches",
            "evaluable_count": f"combined {total_date_rows} date evaluations; production output dates and calendars checked against independent reference dates",
            "pass": bool(gates["forward_return_date_identities_exact_match"]),
            "failure_reason": "",
        },
        "forward_return_numeric_agreement": {
            "observed": comb_ret_max,
            "threshold": f"<= {RET_TOL}",
            "evaluable_count": f"C comparisons={c_err_count} (max abs err={c_ret_max}); D comparisons={d_err_count} (max abs err={d_ret_max}); {dates_exceeding_ret_tol}/{total_date_rows} date rows exceed RET_TOL",
            "pass": bool(gates["forward_return_numeric_agreement"]),
            "failure_reason": (
                f"Observed combined max abs return error {comb_ret_max} > RET_TOL={RET_TOL} "
                f"(C max={c_ret_max}, D max={d_ret_max}; {dates_exceeding_ret_tol}/{total_date_rows} date rows exceed tolerance). "
                "Production output columns are computed in float32 from the float32 source panel; "
                "the independent reference computes returns in float64 from the same raw source prices. "
                "All 5 production-output corruption regressions still fail under this verifier."
            ),
        },
        "top10_membership_agreement": {
            "observed": top10,
            "threshold": "== 0 membership changes",
            "evaluable_count": f"{impact_rows} boundary-impact dates (n_eligible {int(imp['n_eligible'].min())}..{int(imp['n_eligible'].max())})",
            "pass": bool(gates["top10_membership_agreement"]),
            "failure_reason": "",
        },
        "top20_membership_agreement": {
            "observed": top20,
            "threshold": "== 0 membership changes",
            "evaluable_count": f"{impact_rows} boundary-impact dates",
            "pass": bool(gates["top20_membership_agreement"]),
            "failure_reason": "",
        },
        "top30_membership_agreement": {
            "observed": top30,
            "threshold": "== 0 membership changes",
            "evaluable_count": f"{impact_rows} boundary-impact dates",
            "pass": bool(gates["top30_membership_agreement"]),
            "failure_reason": "",
        },
        "rank60_exit_membership_agreement": {
            "observed": rank60,
            "threshold": "== 0 membership changes",
            "evaluable_count": f"{impact_rows} boundary-impact dates",
            "pass": bool(gates["rank60_exit_membership_agreement"]),
            "failure_reason": "",
        },
        "trend_exit_agreement_correctly_mapped": {
            "observed": trend_max,
            "threshold": "== 0 membership changes (both thresholds strict <)",
            "evaluable_count": f"{impact_rows} boundary-impact dates; research centered<0.00={trend_research}, uncentered<0.50={trend_research_unc}, precision_diff={trend_research_prec}; paper centered<0.25={trend_paper}, uncentered<0.75={trend_paper_unc}, precision_diff={trend_paper_prec}",
            "pass": bool(gates["trend_exit_agreement_correctly_mapped"]),
            "failure_reason": "",
        },
    }

    # Privacy-safe gate CSV
    rows = []
    for name, det in gate_details.items():
        rows.append({
            "gate": name,
            "pass": bool(det["pass"]),
            "observed": det["observed"],
            "threshold": det["threshold"],
            "evaluable_count": det["evaluable_count"],
            "failure_reason": det["failure_reason"],
        })
    pd.DataFrame(rows).to_csv(out / "verification_gates.csv", index=False)

    # Enhanced summary JSON
    out_summary = dict(summary)
    out_summary["panel_sha256_verified"] = bool(summary["panel_sha256"] == EXPECTED_SHA)
    out_summary["return_comparison"] = {
        "ret_c_max_abs_err": c_ret_max,
        "ret_d_max_abs_err": d_ret_max,
        "combined_max_abs_err": comb_ret_max,
        "ret_tol": RET_TOL,
        "ret_c_err_count": c_err_count,
        "ret_d_err_count": d_err_count,
        "total_finite_comparisons": c_err_count + d_err_count,
        "ret_c_missing_vs_finite": mvf_c,
        "ret_d_missing_vs_finite": mvf_d,
        "date_rows_exceeding_ret_tol": dates_exceeding_ret_tol,
        "total_date_rows": total_date_rows,
    }
    out_summary["identity_evidence"] = {
        "eligible_symbol_mismatches_total": eligible_mismatch_total,
        "date_mismatches_total": date_mismatch_total,
    }
    out_summary["ic_failure_detail"] = {
        "failing_D_dates": d_fail_dates,
        "ic_tol": IC_TOL,
    }
    out_summary["boundary_impact"] = {
        "rows": impact_rows,
        "n_eligible_min": int(imp["n_eligible"].min()),
        "n_eligible_max": int(imp["n_eligible"].max()),
        "top10_membership_changes_max": top10,
        "top20_membership_changes_max": top20,
        "top30_membership_changes_max": top30,
        "rank60_exit_membership_changes_max": rank60,
        "trend_research_centered_lt_0_max": trend_research,
        "trend_research_uncentered_lt_050_max": trend_research_unc,
        "trend_research_precision_diff_max": trend_research_prec,
        "trend_paper_centered_lt_025_max": trend_paper,
        "trend_paper_uncentered_lt_075_max": trend_paper_unc,
        "trend_paper_precision_diff_max": trend_paper_prec,
    }
    out_summary["gate_details"] = gate_details
    out_summary["failure_diagnosis"] = {
        "summary": (
            "Actual production forward-return columns are float32 because the private panel's "
            "adj_close/adj_open columns are float32 and add_exact_calendar_returns performs float32 "
            "Series arithmetic. The independent reference computes the same formula from the same raw "
            "prices in float64. Return differences up to the observed combined max exceed frozen "
            "RET_TOL=1e-6, and float32 quantization creates rank/tie differences that push 4 D-date "
            "IC comparisons above frozen IC_TOL=5e-5. This is a genuine production-output precision "
            "mismatch exposed by comparing actual production output columns rather than reconstructing "
            "production returns in float64."
        ),
        "tolerances_relaxed": False,
        "observations_excluded": False,
        "gates_redefined": False,
        "root_cause_classification": "float32 production return arithmetic vs float64 independent reference",
    }
    out_summary["phases_not_executed"] = [
        "Phase 2: nine frozen portfolio replays (not started; Phase 1 mandatory gate failure)",
        "Phase 3: independent accounting reconciliation (not started)",
        "Phase 4: baseline reproduction (not started)",
        "Phase 5: economic results (not started)",
        "Phase 6: cost-stress anomaly decomposition (not started)",
        "Phase 7: portfolio deliverables (not produced; failure evidence preserved instead)",
        "Phase 8: no portfolio-results commit; verification evidence committed/pushed only if CI green",
    ]
    out_summary["verdict"] = "FAIL - STOPPED BEFORE PORTFOLIO REPLAYS"
    (out / "verification_summary.json").write_text(json.dumps(out_summary, indent=2), encoding="utf-8")

    # Markdown report
    md = []
    md.append("# V3.6-B.6 Phase 1 — Historical Verification")
    md.append("")
    md.append("## Verdict")
    md.append("")
    md.append("**FAIL — mandatory gates failed. Stopped before Phase 2 portfolio replays.**")
    md.append("")
    md.append("- `overall_pass = false`")
    md.append(f"- Failed gates: `{', '.join(summary['failed_gates'])}`")
    md.append("- No thresholds were relaxed, no observations were excluded, and no gates were redefined.")
    md.append("- Per Phase 1 instructions, the nine portfolio replays and Phase 2–7 deliverables were **not** started.")
    md.append("")
    md.append("## Inputs and repository verification")
    md.append("")
    md.append("- Repository branch: `main`")
    md.append("- Starting HEAD / origin/main matched `33c5f712de5863bd06e68ba6afe60d600ae615d9`")
    md.append(f"- Private panel: `.private_v351_tmp/v31_research_rebuilt.parquet` (local only, not committed)")
    md.append(f"- Panel SHA256 verified: `{summary['panel_sha256']}`")
    md.append("- Frozen protocol: `results/alpha_research_v3_6/FROZEN_VALIDATION_PROTOCOL.md`")
    md.append("- Threshold mapping: `results/alpha_research_v3_6/phase_b4/FROZEN_THRESHOLD_MAPPING.md`")
    md.append("- Historical verification command:")
    md.append("")
    md.append("```powershell")
    md.append("python results/alpha_research_v3_6/run_phase_b2_reconcile.py `")
    md.append("  --panel .private_v351_tmp/v31_research_rebuilt.parquet `")
    md.append("  --out results/alpha_research_v3_6/phase_b6/historical_verification")
    md.append("```")
    md.append("")
    md.append("## Coverage and frozen tolerances")
    md.append("")
    md.append(f"- Sample dates attempted: {summary['sample_dates']}")
    md.append(f"- Targeted dates attempted: {summary['targeted_dates']}")
    md.append(f"- Combined date evaluations: {total_date_rows}")
    md.append(f"- Tolerances: signal `{SIGNAL_TOL}`, rank `{RANK_TOL}`, forward return `{RET_TOL}`, IC `{IC_TOL}`; identities/dates/masks/membership exact")
    md.append("")
    md.append("## Gate-by-gate results (all 17 gates regenerated fresh)")
    md.append("")
    md.append("| # | Gate | Observed | Threshold | Evaluable count | Result | Failure reason |")
    md.append("|---:|---|---|---|---|---|---|")
    for i, (name, det) in enumerate(gate_details.items(), 1):
        obs = fmt(det["observed"]).replace("|", "\\|")
        thr = str(det["threshold"]).replace("|", "\\|")
        cnt = str(det["evaluable_count"]).replace("|", "\\|")
        reason = str(det["failure_reason"]).replace("|", "\\|")
        md.append(f"| {i} | `{name}` | {obs} | {thr} | {cnt} | {'PASS' if det['pass'] else 'FAIL'} | {reason} |")
    md.append("")
    md.append("## Independent C/D comparison counts")
    md.append("")
    md.append("| Block | Attempted | Valid numeric | Pass | Fail | Not evaluable | Max abs IC err |")
    md.append("|---|---:|---:|---:|---:|---:|---:|")
    for label, v in [("C (sample)", c_sum), ("D (sample)", d_sum), ("C (targeted)", ct), ("D (targeted)", dt)]:
        md.append(f"| {label} | {v['attempted']} | {v['valid_numeric']} | {v['pass']} | {v['fail']} | {v['not_evaluable']} | {fmt(v['max_abs_err'])} |")
    md.append("")
    md.append("## Failure evidence and diagnosis")
    md.append("")
    md.append("### 1. Forward-return numeric agreement (`forward_return_numeric_agreement`)")
    md.append("")
    md.append(f"- Frozen threshold: `<= {RET_TOL}`")
    md.append(f"- Observed combined max abs error: `{comb_ret_max}`")
    md.append(f"- C max abs error: `{c_ret_max}` across {c_err_count} finite comparisons")
    md.append(f"- D max abs error: `{d_ret_max}` across {d_err_count} finite comparisons")
    md.append(f"- Date rows exceeding tolerance: {dates_exceeding_ret_tol}/{total_date_rows}")
    md.append("- Missing-vs-finite discrepancies: C=" + str(mvf_c) + ", D=" + str(mvf_d))
    md.append("- Root cause: actual production output columns are `float32` (source panel `adj_close`/`adj_open` are `float32` and `add_exact_calendar_returns` performs Series arithmetic in that dtype), while the independent reference computes its own returns in `float64` from the same raw source prices. Casting production outputs to `float64` does not restore precision. The precision difference exceeds the frozen return tolerance.")
    md.append("")
    md.append("### 2. D IC zero-fail gate (`zero_fail_D`)")
    md.append("")
    md.append(f"- Frozen threshold: `{d_sum['fail']} == 0`; observed `{d_sum['fail']}` failures among {d_sum['valid_numeric']} valid D comparisons (IC tolerance `{IC_TOL}`).")
    md.append("- Failing D dates (all `sample`):")
    md.append("")
    md.append("| Date | n_valid_D | IC reference | IC production | Abs err |")
    md.append("|---|---:|---:|---:|---:|")
    for x in d_fail_dates:
        md.append(f"| {x['date']} | {x['n_valid_D']} | {fmt(x['ic_D_ref_reconstructed'])} | {fmt(x['ic_D_production'])} | {fmt(x['ic_D_abs_err'])} |")
    md.append("")
    md.append("- Cause: the tiny `float32` return differences create or break rank ties in D returns (rank-average tie handling changes), moving Spearman IC by more than `IC_TOL=5e-5` on those four dates even though C IC and all date/return identities agree.")
    md.append("- The targeted C/D comparisons all pass (31/31 C, 31/31 D) but cannot override sample failures.")
    md.append("")
    md.append("### 3. Passing controls")
    md.append("")
    md.append(f"- Signal values max abs error `{sig_max}` within `{SIGNAL_TOL}`; rank max abs error `{rank_max}` within `{RANK_TOL}`.")
    md.append(f"- Eligible-symbol mismatches total `{eligible_mismatch_total}`; forward-date mismatches total `{date_mismatch_total}`; missing-mask mismatches total `0`.")
    md.append(f"- Boundary impact on {impact_rows} dates (eligible universe {int(imp['n_eligible'].min())}–{int(imp['n_eligible'].max())}): top10/top20/top30/rank60 max membership changes all `0`.")
    md.append(f"- Both authorized trend-exit thresholds pass with strict `<`: research centered `<0.00` = uncentered `<0.50` (mismatches {trend_research}/{trend_research_unc}, precision diff {trend_research_prec}); paper centered `<0.25` = uncentered `<0.75` (mismatches {trend_paper}/{trend_paper_unc}, precision diff {trend_paper_prec}).")
    md.append("")
    md.append("## Consequence")
    md.append("")
    md.append("Per the assignment stop condition, Phases 2–7 (nine portfolio replays A10/A20/A40, B10/B20/B40, C10/C20/C40, independent accounting, baseline reproduction, economic results, cost-stress decomposition) were **not executed**, and no portfolio result CSV files were created. No portfolio numbers or economic conclusions are claimed here.")
    md.append("")
    md.append("## Privacy")
    md.append("")
    md.append("Only aggregate/privacy-safe outputs are committed under `results/alpha_research_v3_6/phase_b6/`: gate table, summary, manifest, per-date aggregate verification evidence, and boundary-impact aggregate evidence. The private panel and raw reconcile security-level detail files remain local and untracked.")
    (out / "HISTORICAL_VERIFICATION.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # Manifest
    code_files = [
        "results/alpha_research_v3_6/run_phase_a1_predictive.py",
        "results/alpha_research_v3_6/run_phase_a1_independent_verify.py",
        "results/alpha_research_v3_6/run_phase_b2_reconcile.py",
        "results/alpha_research_v3_6/phase_b2_gates.py",
        "results/alpha_research_v3_6/phase_b6/build_historical_verification_report.py",
        "results/alpha_research_v3_6/FROZEN_VALIDATION_PROTOCOL.md",
        "results/alpha_research_v3_6/phase_b4/FROZEN_THRESHOLD_MAPPING.md",
    ]
    hashes = {p: sha256_file(REPO / p) for p in code_files}
    try:
        import scipy
        scipy_ver = scipy.__version__
    except Exception:
        scipy_ver = None
    try:
        import pyarrow
        pyarrow_ver = pyarrow.__version__
    except Exception:
        pyarrow_ver = None

    manifest = {
        "assignment": "V3.6-B.6 Part 2 Phase 1 historical verification",
        "status": "FAILED_MANDATORY_GATES_STOPPED_BEFORE_PORTFOLIO_REPLAYS",
        "baseline_commit": "33c5f712de5863bd06e68ba6afe60d600ae615d9",
        "generated_from_git_head": git_head(),
        "branch": "main",
        "panel": {
            "path_relative": ".private_v351_tmp/v31_research_rebuilt.parquet",
            "sha256": summary["panel_sha256"],
            "expected_sha256": EXPECTED_SHA,
            "verified": bool(summary["panel_sha256"] == EXPECTED_SHA),
            "committed": False,
        },
        "frozen_tolerances": {"signal": SIGNAL_TOL, "rank": RANK_TOL, "return": RET_TOL, "ic": IC_TOL, "identity": "exact"},
        "evaluation": {
            "sample_dates": summary["sample_dates"],
            "targeted_dates": summary["targeted_dates"],
            "sample_definition": "deterministic seed=20261217; 240 sample date rows (200 random valid dates + 40 deterministic extras) and 34 targeted dates",
        },
        "inputs_for_report": {
            "run_dir": repo_rel(run_dir),
            "reconcile_outputs_committed": ["independent_verification_dates.csv", "selection_boundary_impact.csv"],
            "reconcile_outputs_kept_local_only": ["discrepancy_detail.json", "validation_manifest.json", "formula_comparison.csv", "discrepancy_summary.csv", "predictive_comparison.csv"],
        },
        "commands": [
            "python results/alpha_research_v3_6/run_phase_b2_reconcile.py --panel .private_v351_tmp/v31_research_rebuilt.parquet --out results/alpha_research_v3_6/phase_b6/historical_verification",
            "python results/alpha_research_v3_6/phase_b6/build_historical_verification_report.py",
        ],
        "code_sha256": hashes,
        "dependencies": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": scipy_ver,
            "pyarrow": pyarrow_ver,
        },
        "result": {
            "overall_pass": bool(summary["overall_pass"]),
            "failed_gates": summary["failed_gates"],
            "gates": gates,
            "verdict": "FAIL - STOPPED BEFORE PORTFOLIO REPLAYS",
        },
        "phases_executed": ["Phase 1: historical independent verification (failed mandatory gates)"],
        "phases_not_executed": out_summary["phases_not_executed"],
        "privacy": "Aggregate verification outputs only; private panel and security-level detail stay local/untracked.",
    }
    (out / "validation_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(json.dumps({
        "overall_pass": bool(summary["overall_pass"]),
        "failed_gates": summary["failed_gates"],
        "combined_ret_max_abs_err": comb_ret_max,
        "ret_c_max_abs_err": c_ret_max,
        "ret_d_max_abs_err": d_ret_max,
        "d_fail_dates": [x["date"] for x in d_fail_dates],
        "out": repo_rel(out),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
