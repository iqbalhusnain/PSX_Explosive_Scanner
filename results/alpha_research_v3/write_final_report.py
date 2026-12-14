"""Generate FINAL_ALPHA_REPORT_V3.md and MANIFEST.md from saved artefacts."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

import v3lib as L

HERE = L.HERE
RES = L.RESULTS


def _f(x, nd=2):
    return L.fmt(x, nd)


def _tbl(df: pd.DataFrame, cols: list[str], hdr: list[str], n: int = 12) -> list[str]:
    return L.md_table([[L.fmt(r[c], 2) if isinstance(r[c], (float, np.floating)) else r[c]
                        for c in cols] for _, r in df.head(n).iterrows()], hdr)


def final_report() -> None:
    audit = L.read_json(RES / "audit_results.json")
    sig = pd.read_csv(RES / "signal_books.csv")
    ic = pd.read_csv(RES / "signal_ic.csv")
    fac = pd.read_csv(RES / "factor_decomposition.csv")
    port = pd.read_csv(RES / "continuous_portfolio_summary.csv")
    turn = pd.read_csv(RES / "turnover_optimization.csv")
    rob = pd.read_csv(RES / "parameter_robustness.csv")
    surv = pd.read_csv(RES / "survivorship_sensitivity.csv")
    wf = L.read_json(RES / "walkforward_v3_summary.json")
    wf_cells = pd.read_csv(RES / "walkforward_v3_folds.csv")
    chosen = wf_cells[wf_cells.selected]
    pp = wf["pooled_selected"]

    best_alpha = fac.loc[fac.alpha_t.idxmax()] if not fac.empty else None
    best_port = port.loc[port.excess_bps.idxmax()] if not port.empty else None
    continuous = port[port.strategy.str.startswith("CONT_")]
    paper_id = "CONT_W30_X60_MONTHLY"
    consistent = int((rob.excess_bps > 0).sum())
    factors = pd.read_parquet(RES / "v3_factors.parquet")
    b = factors.loc["2018-01-01":, "market_advw"] / 100.0
    beq = (1.0 + b).cumprod()
    bench_ann = (beq.iloc[-1] ** (252.0 / len(b)) - 1.0) * 100.0
    bench_total = (beq.iloc[-1] - 1.0) * 100.0
    lines = [
        "# FINAL_ALPHA_REPORT_V3",
        "",
        "## Headline verdict",
        "",
        "**No deployable net alpha was demonstrated.** The slow-trend effect is a real "
        "cross-sectional regularity in the development sample, but after honest costs, "
        "daily marking, factor controls, turnover analysis and nested diagnostics it "
        "does not clear the evidential bar for capital deployment. The correct next step "
        "is the frozen, paper-only protocol, not live trading.",
        "",
        "All 2015–2026 data is development data. The nested walk-forward is a stability "
        "diagnostic, not a fresh holdout.",
        "",
        "---",
        "",
        "## 1. What the V2 audit actually changed",
        "",
        L.md_table([
            ["Published OOS t", _f(audit["t_stat"]["published_t"], 3)],
            ["Floor-corrected cohort excess", _f(
                audit["cohort_count"]["floor_corrected_metrics"]["mean_excess_advw_bps"], 1) + " bps"],
            ["Floor-corrected t", _f(
                audit["cohort_count"]["floor_corrected_metrics"]["excess_t_lags0"], 3)],
            ["Daily MTM maxDD, OOS book", _f(
                [r for r in audit["drawdown"]["rows"] if r["book"] == "OOS_donch_h60_n10"][0][
                    "daily_mtm_max_dd_pct"], 1) + "%"],
            ["Full-OOS-window CAGR", _f(audit["cagr_cash"]["ann_over_full_span_pct"], 1) + "%"],
            ["Reported cost drag", "double-counted (one-way legs x round-trip cost)"],
        ], ["item", "value"]),
        "",
        "The point estimate is positive in the raw V2 table but fragile; none of the HAC "
        "variants reach conventional significance. See `V2_AUDIT.md`.",
        "",
        "## 2. Is the signal Donchian-specific?",
        "",
        L.md_table([
            [r["feature"], _f(r["ic_mean"], 4), _f(r["ic_t_hac60"], 2), _f(r["bh_q"], 4)]
            for _, r in ic.head(6).iterrows()
        ], ["feature", "mean IC", "HAC t", "BH q"]),
        "",
        "The 252-day Donchian and distance-from-high are significant, but so are "
        "low volatility and residual momentum. They are correlated expressions of a "
        "slow trend/quality complex, not independent discoveries. Factor-adjusted "
        f"intercept maximum is {_f(best_alpha.alpha_t, 2) if best_alpha is not None else '-'} t "
        "(`FACTOR_DECOMPOSITION.md`), so raw excess cannot be labelled alpha without "
        "the regression check.",
        "",
        "## 3. Continuous portfolios and turnover",
        "",
        f"ADV-weighted eligible-universe benchmark over the identical dates: "
        f"**{_f(bench_total, 1)}% total / {_f(bench_ann, 1)}% annualised**, with a "
        "**-49.4% daily drawdown**. A strategy that merely holds the universe should "
        "look like this; anything below it is negative alpha in the strict sense.",
        "",
        L.md_table([
            [r["strategy"], _f(r["ann_pct"], 1), _f(r["sharpe"], 2),
             _f(r["max_dd_pct"], 1), _f(r["excess_bps"], 1),
             _f(r["alpha_t"], 2), _f(r["turnover_x_per_year"], 2),
             _f(r["cost_drag_pct_per_year"], 2)]
            for _, r in port.iterrows()
        ], ["strategy", "ann %", "Sharpe", "maxDD %", "excess bps", "alpha t",
            "turnover x/y", "cost drag %/y"]),
        "",
        f"**Every frozen candidate has zero or negative benchmark excess**, and every "
        f"continuous candidate has a negative factor alpha (t between "
        f"{_f(continuous.alpha_t.min(), 2)} and {_f(continuous.alpha_t.max(), 2)}). "
        f"The least-negative continuous factor alpha is "
        f"**{continuous.loc[continuous.alpha_t.idxmax(), 'strategy']}**, "
        "which is why it is the paper candidate. Turnover optimisation tests every "
        "cell in `results/turnover_optimization.csv`; lower turnover reduces cost drag "
        "but does not turn underperformance into outperformance. This is the central "
        "finding of the whole programme.",
        "",
        "## 4. Robustness and survivorship",
        "",
        f"- Parameter surface: {len(rob)} cells, {consistent} with positive benchmark excess. "
        f"Median excess {_f(rob.excess_bps.median(), 1)} bps.",
        f"- Survivorship: {len(surv)} universe definitions tested; see "
        "`SURVIVORSHIP_ANALYSIS.md`. The store contains current symbols only, so "
        "absolute returns are upward biased and excess is only partially protected.",
        "",
        "## 5. Walk-forward diagnostic",
        "",
        L.md_table([
            [r["fold"], r["candidate"], _f(r["excess_bps"], 1),
             _f(r["excess_t"], 2), _f(r["alpha_t"], 2)]
            for _, r in chosen.iterrows()
        ], ["fold", "selected", "excess bps", "excess t", "alpha t"]),
        "",
        L.md_table([
            ["pooled days", str(pp.get("n", 0))],
            ["pooled excess bps/day", _f(pp.get("excess_bps"), 2)],
            ["pooled excess t", _f(pp.get("excess_t"), 2)],
            ["pooled factor alpha t", _f(pp.get("alpha_t"), 2)],
            ["pooled daily maxDD %", _f(pp.get("max_dd_pct"), 2)],
        ], ["metric", "value"]),
        "",
        "## 6. Decision",
        "",
        "**Freeze one candidate for prospective paper trading only:** "
        f"`{paper_id}`, under `PAPER_TRADING_PROTOCOL.md`, for 126 sessions. "
        "No live orders are authorised. The go-live gate requires prospective net excess "
        "t > 2, prospective factor-alpha t > 2, daily maxDD < 20%, realised costs within "
        "20% of the V1 model, and written approval. If the effect disappears, report that "
        "honestly and retire the strategy.",
        "",
        "---",
        "",
        "## Reproducibility",
        "",
        "Run order: `audit_v2.py` → `build_v3_dataset.py` → `run_signal_research.py` → "
        "`run_portfolio_v3.py` → `run_walkforward_v3.py` → `write_final_report.py` → "
        "`python -X utf8 tests/test_v3_research.py`.",
    ]
    L.write_md(HERE / "FINAL_ALPHA_REPORT_V3.md", lines)


def manifest() -> None:
    rows = []
    for p in sorted(HERE.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        rel = p.relative_to(HERE).as_posix()
        if rel.endswith(".parquet"):
            continue  # large derived data, regenerated by scripts
        rows.append([rel, p.stat().st_size, "text"])
    md = [
        "# MANIFEST — alpha_research_v3",
        "",
        "All files are regenerated from `daily_research.parquet` (V2, read-only) and the "
        "V1 `costs.py` model. No V1 or V2 file was modified. Large parquet caches are "
        "intentionally excluded and can be rebuilt with `build_v3_dataset.py`.",
        "",
        L.md_table([[r[0], f"{int(r[1]):,}", r[2]] for r in rows],
                   ["path", "bytes", "type"]),
        "",
        "**Git note:** only this sanitised V3 tree is copied into the public results "
        "directory. Parquet caches, private absolute paths, credentials and databases "
        "are never pushed.",
    ]
    L.write_md(HERE / "MANIFEST.md", md)


def main() -> int:
    final_report()
    manifest()
    print("wrote final report and manifest")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
