"""Automated checks for the V2 alpha-research artefacts.

These tests validate *integrity and invariants* of the generated outputs. They do
NOT re-run the heavy research jobs and they do NOT fabricate performance claims.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


def read_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(ROOT / name)


def read_json(name: str) -> dict:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


REQUIRED_REPORTS = [
    "PREVIOUS_RESEARCH_AUDIT.md",
    "DATA_AVAILABILITY.md",
    "DAILY_ALPHA_REPORT.md",
    "WEEKLY_ALPHA_REPORT.md",
    "INTRADAY_ALPHA_REPORT.md",
    "MULTI_TIMEFRAME_ALPHA_REPORT.md",
    "MOMENTUM_RESEARCH.md",
    "REVERSAL_RESEARCH.md",
    "RELATIVE_STRENGTH_RESEARCH.md",
    "VOLATILITY_RESEARCH.md",
    "MARKET_REGIME_RESEARCH.md",
    "MODEL_COMPARISON.md",
    "PORTFOLIO_RESEARCH.md",
    "TRANSACTION_COST_ANALYSIS.md",
    "WALK_FORWARD_REPORT.md",
    "FINAL_ALPHA_REPORT_V2.md",
]


def test_required_reports_exist_and_nonempty():
    missing = [r for r in REQUIRED_REPORTS if not (ROOT / r).exists()]
    assert not missing, f"missing reports: {missing}"
    tiny = [r for r in REQUIRED_REPORTS if (ROOT / r).stat().st_size < 500]
    assert not tiny, f"reports too small (likely stub): {tiny}"


def test_final_report_has_comparison_table_and_verdict():
    txt = (ROOT / "FINAL_ALPHA_REPORT_V2.md").read_text(encoding="utf-8")
    for token in [
        "Per-timeframe comparison",
        "best directional IC",
        "best volatility IC",
        "best gross expectancy",
        "best net expectancy",
        "break-even cost",
        "No deployable net alpha",
        "t = 0.60",
    ]:
        assert token.lower() in txt.lower(), f"missing token in final report: {token}"


def test_experiment_registry_present():
    reg = read_csv("experiment_registry.csv")
    assert len(reg) >= 15
    for col in ["stage", "script", "inputs", "outputs", "key_result"]:
        assert col in reg.columns
    # sanity: registry contains many stages, including the key honesty/final rows
    assert not reg["stage"].isin(["daily_walkforward", "final_report"]).all()
    assert "daily_walkforward" in set(reg["stage"])
    assert "final_report" in set(reg["stage"])


def test_walkforward_summary_is_honest_and_consistent():
    wf = read_json("wf_summary.json")
    # the key honesty assertion: pooled OOS excess is NOT statistically strong
    assert wf["folds"] == 5
    assert wf["folds_traded"] == 3
    assert abs(wf["oos_mean_excess_advw_t"]) < 2.0
    assert wf["oos_mean_excess_advw_t"] == pytest.approx(0.5982234462348389, rel=1e-6)
    assert wf["all_cells_mean_test_excess_advw_bps"] < 0  # average candidate loses OOS
    sel = read_csv("wf_selection.csv")
    assert len(sel) == 5
    chosen = sel[sel["chosen"] == True]  # noqa: E712
    assert set(chosen["strategy"]) == {"donch"}
    assert set(chosen["horizon"]) == {60}


def test_weekly_walkforward_not_significant():
    wk = read_json("weekly_wf.json")
    assert abs(wk["oos_ex_t"]) < 1.0
    assert wk["oos_mean_ex_advw_bps"] < 0


def test_portfolio_horizon_monotonicity_net_of_cost():
    p = read_csv("port_results.csv")
    full = p[(p["fold"] == "full") & (p["top_n"] == 10)]
    # all h=1 and h=5 net negative
    assert (full[full["horizon"] == 1]["net_bps"] < 0).all()
    assert (full[full["horizon"] == 5]["net_bps"] < 0).all()
    # h=60 has many net-positive
    assert (full[full["horizon"] == 60]["net_bps"] > 0).sum() >= 10
    # best h=60 excess much larger than best h=1 excess
    assert full[full["horizon"] == 60]["excess_advw_bps"].max() > 100
    assert full[full["horizon"] == 1]["excess_advw_bps"].max() < 0


def test_daily_ic_artifact_integrity():
    ic = read_csv("daily_ic.csv")
    meta = read_json("daily_ic_meta.json")
    assert len(ic) == meta["cells"] == 684
    assert ic["feature"].nunique() == meta["features"] == 76
    assert set(ic["horizon"]) == {1, 2, 3, 5, 10, 15, 20, 40, 60}
    # BH q-values in [0,1] where present
    q = ic["q_bh"].dropna()
    assert ((q >= 0) & (q <= 1)).all()
    # volatility family is negative on average
    vol = ic[ic["family"] == "volatility"]
    assert vol["ic_mean"].mean() < 0


def test_monthly_books_underpowered_h12():
    mb = read_csv("monthly_books.csv")
    h12 = mb[(mb["horizon"] == 12) & (mb["top_n"] == 10)]
    assert not h12.empty
    # only ~9 non-overlapping cohorts -> cannot be decisive
    assert h12["cohorts"].max() <= 10
    # excess t should not be presented as strong
    best = h12.sort_values("excess_advw_bps", ascending=False).iloc[0]
    assert abs(best["excess_advw_t"]) < 2.0


def test_model_comparison_no_ml_advantage():
    s = read_csv("model_summary.csv")
    h20 = s[s["horizon"] == 20].set_index("model")
    # donch is the best or tied-best by excess among compared models
    assert h20.loc["donch", "ex_bps"] >= h20.loc["lgbm", "ex_bps"]
    assert h20.loc["donch", "ex_bps"] >= h20.loc["ridge", "ex_bps"]
    assert h20.loc["donch", "ex_bps"] >= h20.loc["xgb", "ex_bps"]
    # no model has strong positive excess t
    assert (h20["ex_t_mean"].abs() < 2.0).all()
    h5 = s[s["horizon"] == 5]
    assert (h5["ex_bps"] < 0).all()


def test_intraday_cost_reality():
    meta = read_json("intraday_meta.json")
    assert meta["sessions"] == 278
    assert meta["round_trip_cost_bps_at_median_price"] == 57.5
    # best signal magnitude is far below round-trip cost (bps-scale move)
    best = meta["best_symbol_day_ic"][0]
    assert abs(best["ic"]) < 0.2  # rank-ic, small
    # entry realism shows negative mean close-to-close capture in bps (not a free lunch)
    entries = pd.DataFrame(meta["entry_realism"])
    same_day = entries[entries["window"].str.contains("same-day")]
    assert (same_day["mean_bps"] < 0).all()


def test_benchmark_exists_and_positive():
    b = read_json("benchmark_summary.json")
    assert b["ew_ann_pct"] > 0
    assert b["advw_ann_pct"] > 0
    eq = read_csv("benchmark_equity.csv")
    assert len(eq) > 2000


def test_mtf_agreement_shows_same_concept():
    ag = read_csv("mtf_agreement.csv")
    m = ag.set_index("concept")["xs_rank_corr"]
    # same concepts align across daily/weekly
    assert m["momentum"] > 0.8
    assert m["trend"] > 0.8
    # gap does not transfer (microstructure)
    assert abs(m["gap"]) < 0.2
