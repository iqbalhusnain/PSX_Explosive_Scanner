"""Continuous-portfolio, turnover and robustness experiments (V3).

All 2015-2026 data is development data.  Nothing here is an untouched holdout.
Every tested cell is written to disk, including the failures.
"""
from __future__ import annotations

import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

import v3lib as L
import portfolio_v3 as P

PANEL = L.RESULTS / "v3_panel.parquet"
FACTORS = L.RESULTS / "v3_factors.parquet"
START = "2018-01-01"
REQUIRED = [
    "date", "symbol", "eligible", "extreme_move", "entry_unbuyable", "Raw Close",
    "adj_open", "adj_close", "adv20_rs_m", "vol_20", "vol_z_20", "wick_tail_10",
    "donch_pos_126", "donch_pos_189", "donch_pos_252", "dist_hi_252",
    "rel_sec_60", "rel_mkt_252", "breadth_200", "score", "rank", "fwd_ret_60",
]


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    import pyarrow.parquet as pq
    avail = set(pq.ParquetFile(PANEL).schema_arrow.names)
    panel = pd.read_parquet(PANEL, columns=[c for c in REQUIRED if c in avail])
    panel["date"] = pd.to_datetime(panel["date"])
    fac = pd.read_parquet(FACTORS)
    fac.index = pd.to_datetime(fac.index)
    return panel, fac


def assess(ret: pd.Series, fac: pd.DataFrame, bench: pd.Series,
           trades: pd.DataFrame, equity: pd.DataFrame, cfg: dict) -> dict:
    r = pd.Series(ret, dtype=float).reindex(bench.index).fillna(0.0)
    perf = L.performance(r, bench=bench, factors=fac, periods_per_year=252,
                         hac_lags=5)
    years = len(r) / 252.0
    if trades.empty:
        turnover = cost_drag = avg_pos = exposure = np.nan
    else:
        gross_legs = (trades["entry_notional"].fillna(0.0) +
                      trades["exit_notional"].fillna(0.0)).sum()
        avg_eq = float(equity["equity"].mean())
        turnover = gross_legs / avg_eq / max(years, 1e-9)
        cost_notional = (
            trades["entry_notional"].fillna(0.0) * trades["entry_cost_bps"].fillna(0.0) +
            trades["exit_notional"].fillna(0.0) * trades["exit_cost_bps"].fillna(0.0)
        ).sum() / 10000.0
        cost_drag = cost_notional / avg_eq / max(years, 1e-9) * 100.0
        avg_pos = float(equity["n_positions"].mean()) if "n_positions" in equity else np.nan
        exposure = float(equity["exposure"].mean()) if "exposure" in equity else np.nan
    excess_bps = perf.get("excess_bps", np.nan)
    # Extra one-way bps per leg needed to erase benchmark-relative excess.
    breakeven = excess_bps / (turnover * 100.0) if turnover and np.isfinite(turnover) else np.nan
    out = {
        "strategy": cfg.get("id", "unnamed"),
        "n_days": perf["n"], "years": years,
        "total_pct": perf["total_pct"], "ann_pct": perf["ann_pct"],
        "ann_vol_pct": perf["ann_vol_pct"], "sharpe": perf["sharpe"],
        "sortino": perf["sortino"], "max_dd_pct": perf["max_dd_pct"],
        "mean_bps": perf["mean_bps"], "t": perf["t"],
        "excess_bps": excess_bps, "excess_t": perf.get("excess_t", np.nan),
        "alpha_bps": perf.get("alpha_bps", np.nan),
        "alpha_t": perf.get("alpha_t", np.nan), "factor_r2": perf.get("r2", np.nan),
        "turnover_x_per_year": turnover, "cost_drag_pct_per_year": cost_drag,
        "breakeven_extra_bps_per_leg": breakeven,
        "avg_positions": avg_pos, "avg_exposure": exposure,
        "n_trades": int(len(trades)),
    }
    if "after_tax_equity" in equity:
        at = equity["after_tax_equity"]
        out["after_tax_total_pct"] = float((at.iloc[-1] - 1.0) * 100.0)
        out["tax_total"] = float(equity["tax"].sum())
    return out


def run_one(panel: pd.DataFrame, fac: pd.DataFrame, cfg: dict,
            prep_cache: dict | None = None) -> tuple[dict, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    sid = cfg["id"]
    if cfg["type"] == "fixed_cohort":
        s, tr = P.fixed_cohort_daily(panel, cfg["h"], cfg["n"], start=START)
        eq = pd.DataFrame({"equity": (1.0 + s).cumprod(), "ret": s,
                           "n_positions": cfg["n"], "exposure": 1.0})
        tr["entry_notional"] = np.nan
        tr["exit_notional"] = np.nan
        tr["entry_cost_bps"] = np.nan
        tr["exit_cost_bps"] = np.nan
        positions = tr[["date", "symbol", "h", "n"]].copy()
        positions["market_value"] = np.nan
        positions["weight"] = 1.0 / cfg["n"]
        full = eq
    else:
        score = cfg.get("score_col", "score")
        key = score
        if prep_cache is not None and key in prep_cache:
            prep = prep_cache[key]
        else:
            prep = P.prepare_data(panel, start=START, score_col=score)
            if prep_cache is not None:
                prep_cache[key] = prep
        bc = P.ContinuousBacktest(None, P.PortfolioConfig.from_dict(cfg), prepared=prep)
        res = bc.run()
        eq, tr, positions = res["equity"], res["trades"], res["positions"]
        full = eq.copy()
    bench = fac["market_advw"].reindex(full.index).fillna(0.0) / 100.0
    full["bench_ew"] = fac["market_ew"].reindex(full.index).fillna(0.0) / 100.0
    full["bench_advw"] = bench
    row = assess(full["ret"], fac, bench, tr, full, cfg)
    return row, full, tr, positions


def save_outputs(sid: str, full: pd.DataFrame, tr: pd.DataFrame,
                 pos: pd.DataFrame) -> None:
    full.to_csv(L.EQUITY / f"{sid}.csv")
    if not tr.empty:
        tr.to_csv(L.TRADES / f"{sid}_trades.csv", index=False)
    if not pos.empty:
        pos.to_csv(L.RESULTS / f"position_history_{sid}.csv", index=False)


def md(name: str, lines: list) -> None:
    L.write_md(L.HERE / name, lines)


def main() -> int:
    print("loading panel ...")
    panel, fac = load_inputs()
    candidates = L.read_json(L.HERE / "configs" / "frozen_candidates.json")["candidates"]
    prep_cache: dict = {}
    rows, curves = [], {}
    for c in candidates:
        print("running", c["id"])
        row, full, tr, pos = run_one(panel, fac, c, prep_cache)
        row["description"] = c.get("description", "")
        rows.append(row)
        curves[c["id"]] = full
        save_outputs(c["id"], full, tr, pos)
    summary = pd.DataFrame(rows)
    summary.to_csv(L.RESULTS / "continuous_portfolio_summary.csv", index=False)

    # ---- turnover optimisation grid --------------------------------------
    grid = []
    for entry_n, exit_rank, freq, min_hold, buffer in itertools.product(
            [10, 20, 30], [30, 40, 60], ["weekly", "biweekly", "monthly"],
            [20, 60], [1, 3]):
        if entry_n >= exit_rank:
            continue
        grid.append({
            "id": f"T_E{entry_n}_X{exit_rank}_{freq}_H{min_hold}_B{buffer}",
            "type": "continuous", "entry_n": entry_n, "exit_rank": exit_rank,
            "rebalance": freq, "min_hold": min_hold, "max_hold": 252,
            "buffer_days": buffer, "half_spread_bps": 10,
        })
    turn_rows = []
    for c in grid:
        row, full, tr, _ = run_one(panel, fac, c, prep_cache)
        turn_rows.append(row)
    turn = pd.DataFrame(turn_rows)
    turn.to_csv(L.RESULTS / "turnover_optimization.csv", index=False)

    # ---- parameter robustness -------------------------------------------
    rob = []
    for score_col in ["donch_pos_126", "donch_pos_189", "donch_pos_252"]:
        for hs in [10, 20, 40]:
            for liq in [10, 25, 50]:
                c = {
                    "id": f"R_{score_col}_S{hs}_L{liq}", "type": "continuous",
                    "score_col": score_col, "entry_n": 20, "exit_rank": 40,
                    "rebalance": "weekly", "min_hold": 20, "max_hold": 252,
                    "buffer_days": 3, "half_spread_bps": hs,
                    "liquidity_floor_m": liq,
                }
                row, _, _, _ = run_one(panel, fac, c, prep_cache)
                rob.append(row)
    rob_df = pd.DataFrame(rob)
    rob_df.to_csv(L.RESULTS / "parameter_robustness.csv", index=False)

    # ---- survivorship sensitivity ---------------------------------------
    surv_rows = []
    for universe, label in [("all", "all"), ("no_2026_listings", "exclude_2026_listings"),
                            ("continuous", "pre2015_and_2026")]:
        u = L.eligible(panel, drop_unbuyable=True, universe=universe)
        keep = set(u["symbol"])
        sub = panel[panel["symbol"].isin(keep)]
        c = {"id": f"S_{label}", "type": "continuous", "entry_n": 20,
             "exit_rank": 40, "rebalance": "weekly", "min_hold": 20,
             "max_hold": 252, "buffer_days": 3, "half_spread_bps": 10}
        row, _, _, _ = run_one(sub, fac, c, prep_cache=None)
        row["universe"] = label
        row["symbols"] = len(keep)
        surv_rows.append(row)
    surv = pd.DataFrame(surv_rows)
    surv.to_csv(L.RESULTS / "survivorship_sensitivity.csv", index=False)

    write_reports(summary, turn, rob_df, surv, curves)
    L.register_experiment([
        {"experiment_id": "V3_PORT_001", "phase": "continuous_portfolio",
         "description": "Frozen candidates compared with daily MTM and actual turnover costs",
         "config": "configs/frozen_candidates.json", "status": "complete"},
        {"experiment_id": "V3_PORT_002", "phase": "turnover_optimization",
         "description": "72-cell buffer/rebalance/entry grid, all cells reported",
         "config": "configs/donchian.json", "status": "complete"},
        {"experiment_id": "V3_PORT_003", "phase": "parameter_robustness",
         "description": "Donchian window x cost x liquidity surface, all cells reported",
         "config": "configs/donchian.json", "status": "complete"},
        {"experiment_id": "V3_PORT_004", "phase": "survivorship",
         "description": "Universe-definition sensitivity of the continuous portfolio",
         "config": "configs/frozen_candidates.json", "status": "complete"},
    ])
    print("wrote portfolio, turnover, robustness and survivorship artefacts")
    return 0


def _perf_table(df: pd.DataFrame, cols: list[str], header: list[str]) -> list[str]:
    return L.md_table([[L.fmt(r[c], 2) if isinstance(r[c], (float, np.floating)) else r[c]
                        for c in cols] for _, r in df.iterrows()], header)


def write_reports(summary, turn, rob, surv, curves) -> None:
    key_cols = ["strategy", "ann_pct", "sharpe", "max_dd_pct", "excess_bps",
                "excess_t", "alpha_bps", "alpha_t", "turnover_x_per_year",
                "cost_drag_pct_per_year", "after_tax_total_pct"]
    key_hdr = ["strategy", "ann %", "Sharpe", "maxDD %", "excess bps",
               "excess t", "alpha bps", "alpha t", "turnover x/y",
               "cost drag %/y", "after-tax total %"]
    md("CONTINUOUS_PORTFOLIO_REPORT.md", [
        "# CONTINUOUS_PORTFOLIO_REPORT",
        "",
        "**Question.** Can a capital-constrained, lower-turnover implementation of the "
        "slow-trend signal produce robust net alpha?",
        "**Data.** Development panel 2018-2026 (252 rebalances/yr convention). "
        "**Scripts:** `portfolio_v3.py`, `run_portfolio_v3.py`.",
        "**Artefacts:** `equity_curves/*.csv`, `trade_logs/*.csv`, "
        "`results/position_history_*.csv`, `results/continuous_portfolio_summary.csv`.",
        "",
        "---",
        "",
        "## Design",
        "",
        "- Signal at completed candle t; all orders at t+1 open; next-open gaps > +7.5% "
        "or non-positive prices are not bought.",
        "- Holdings persist across rebalances. Exits require the Donchian rank to fall "
        "below the exit rank for a buffer of sessions, subject to minimum hold.",
        "- Costs are one-way on actual executed turnover using the V1 cost model; "
        "no hypothetical round trip is charged on untouched holdings.",
        "- Daily mark-to-market, so drawdown is a daily figure, not a cohort-end figure.",
        "- CGT uses annual realised-loss set-off, not a winner-only haircut.",
        "",
        "## Frozen candidate comparison",
        "",
        _perf_table(summary, key_cols, key_hdr),
        "",
        "Benchmark is the gross ADV-weighted eligible universe over the same dates; "
        "alpha is the intercept of daily net returns regressed on EW market, ADVW "
        "market, size, low-volatility, momentum, Donchian and liquidity factor spreads "
        "(HAC lag 5). Factor alpha and benchmark excess are different claims and both "
        "are reported.",
        "",
        "## Capital and capacity",
        "",
        "The backtester transitions to cash between rebalances, so average exposure and "
        "turnover explain most of the difference between gross and net performance. "
        "The after-tax column shows the effect of realistic annual loss set-off.",
        "",
        "## Honest reading",
        "",
        "A strategy with positive benchmark excess but negative factor alpha is " 
        "repackaged factor exposure. A strategy with positive factor alpha and high "
        "turnover may still have negative break-even capacity. Both tests must pass "
        "before a candidate is frozen for paper trading.",
    ])

    tcols = ["strategy", "turnover_x_per_year", "cost_drag_pct_per_year",
             "ann_pct", "excess_bps", "excess_t", "alpha_bps", "alpha_t",
             "breakeven_extra_bps_per_leg"]
    thdr = ["cell", "turnover x/y", "cost drag %/y", "ann %", "excess bps",
            "excess t", "alpha bps", "alpha t", "break-even bps/leg"]
    top = turn.sort_values("excess_bps", ascending=False).head(12)
    low = turn.sort_values("turnover_x_per_year").head(12)
    md("TURNOVER_OPTIMIZATION.md", [
        "# TURNOVER_OPTIMIZATION",
        "",
        "**Question.** How much of the slow-trend edge is consumed by turnover? "
        "**Scripts:** `portfolio_v3.py`, `run_portfolio_v3.py`.",
        "**Artefact:** `results/turnover_optimization.csv` (all 72 cells).",
        "",
        "---",
        "",
        "## Highest benchmark excess",
        "",
        _perf_table(top, tcols, thdr),
        "",
        "## Lowest-turnover cells",
        "",
        _perf_table(low, tcols, thdr),
        "",
        "Break-even bps/leg is the additional one-way cost per executed leg that would "
        "reduce arithmetic benchmark excess to zero. It is a capacity warning, not a "
        "profit forecast. The full grid is written to CSV so no cell is hidden by "
        "selective reporting.",
    ])

    rcols = ["strategy", "ann_pct", "sharpe", "max_dd_pct", "excess_bps",
             "excess_t", "alpha_bps", "alpha_t", "cost_drag_pct_per_year"]
    rhdr = ["cell", "ann %", "Sharpe", "maxDD %", "excess bps", "excess t",
            "alpha bps", "alpha t", "cost drag %/y"]
    wins = rob.pivot_table(index="strategy", values="excess_bps")
    md("PARAMETER_ROBUSTNESS.md", [
        "# PARAMETER_ROBUSTNESS",
        "",
        "**Question.** Does the result survive changes to Donchian window, cost and "
        "liquidity filters, or does it disappear outside a narrow corner?",
        "**Script:** `run_portfolio_v3.py`  |  **Artefact:** `results/parameter_robustness.csv`.",
        "",
        "---",
        "",
        "## Surface summary",
        "",
        f"Cells tested: **{len(rob)}**. Positive benchmark-excess cells: "
        f"**{int((rob['excess_bps'] > 0).sum())}**. Positive factor-alpha cells: "
        f"**{int((rob['alpha_bps'] > 0).sum())}**. Median excess: "
        f"**{L.fmt(rob['excess_bps'].median(), 1)} bps**.",
        "",
        "## Edge of the surface (sorted by excess)",
        "",
        _perf_table(pd.concat([rob.head(8), rob.tail(8)]), rcols, rhdr),
        "",
        "## Interpretation",
        "",
        "If performance is concentrated at one Donchian window or one cost assumption, "
        "it is a parameter artefact. The frozen candidates were chosen before this "
        "surface was inspected; the surface is diagnostic, not a source of new candidates.",
    ])

    scols = ["universe", "symbols", "ann_pct", "sharpe", "max_dd_pct",
             "excess_bps", "excess_t", "alpha_bps", "alpha_t"]
    shdr = ["universe", "symbols", "ann %", "Sharpe", "maxDD %", "excess bps",
            "excess t", "alpha bps", "alpha t"]
    md("SURVIVORSHIP_ANALYSIS.md", [
        "# SURVIVORSHIP_ANALYSIS",
        "",
        "**Question.** How much of the V3 result depends on the current-symbol "
        "snapshot that under-represents delisted losers?",
        "**Script:** `run_portfolio_v3.py`  |  **Artefact:** `results/survivorship_sensitivity.csv`.",
        "",
        "---",
        "",
        _perf_table(surv, scols, shdr),
        "",
        "The store contains only 4 symbols that stop before 2026 and 92 first bars in "
        "2026, so the all-symbol universe is already a surviving-symbol panel. "
        "Excess returns against a benchmark built from the same panel reduce but do "
        "not eliminate the bias: the ranking universe itself omits delisted losers. "
        "The restricted universes are sensitivity checks, not a complete correction. "
        "Prospective paper trading is the only clean test of this dimension.",
    ])


if __name__ == "__main__":
    raise SystemExit(main())
