"""V3.4 deterministic production-vs-independent-reference reconciliation.

The independent reference lives in ``tests/reference_shares_cash.py`` and does
not import production accounting, benchmark, rebalance, return, tax, sizing or
execution-feasibility functions. All inputs are deterministic synthetic data;
no private Parquet file is read.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from results.alpha_research_v3_1 import v31_engine as engine
from tests.reference_shares_cash import run_reference_long_only, run_reference_strategy

ATOL = 1e-10
RTOL = 1e-9
COST_ATOL = 1e-10
COST_RTOL = 1e-9


def _mk(rows_by_sym, scores=None):
    dates = pd.date_range("2024-01-01", periods=len(next(iter(rows_by_sym.values()))), freq="B")
    scores = scores or {}
    recs = []
    for order, (sym, rows) in enumerate(rows_by_sym.items()):
        sc = scores.get(sym, float(100.0 - order))
        for i, row in enumerate(rows):
            o, c = row[0], row[1]
            h = row[2] if len(row) > 2 and row[2] is not None else (
                max(o, c) if np.isfinite(o) and np.isfinite(c) else (o if np.isfinite(o) else c))
            l = row[3] if len(row) > 3 and row[3] is not None else (
                min(o, c) if np.isfinite(o) and np.isfinite(c) else (o if np.isfinite(o) else c))
            score = sc[i] if isinstance(sc, (list, tuple, np.ndarray)) else sc
            recs.append({
                "date": dates[i], "symbol": sym,
                "adj_open": float(o), "adj_close": float(c),
                "adj_high": float(h), "adj_low": float(l),
                "Raw Open": float(o), "Raw Close": float(c),
                "Raw High": float(h), "Raw Low": float(l),
                "eligible": True, "bar_no": 999, "adv20_rs_m": 100.0,
                "Volume": 1_000_000, "vol_20": 0.1, "score": float(score),
                "Gap Sessions": 1.0,
            })
    panel = pd.DataFrame(recs)
    M = engine.prepare_matrices(panel)
    M["panel"] = panel
    M["score"] = (panel.pivot(index="date", columns="symbol", values="score")
                  .reindex(index=M["calendar"], columns=M["symbols"]).astype(float))
    return M


def _eq_w(M):
    return pd.DataFrame(1.0 / len(M["symbols"]), index=M["calendar"], columns=M["symbols"])


def _cfg(M, *, entry_n=1, hold=2, costs=False, tax=0.0, spread=0.0,
         rollover="replacement", weighting="equal"):
    return {
        "id": "reconciliation", "mode": "fixed", "entry_n": entry_n,
        "max_positions": entry_n, "holding_period": hold,
        "rebalance": "daily", "price_floor": 0.0, "min_adv_m": 0.0,
        "min_bars": 0, "half_spread_bps": spread, "impact_bps": 0.0,
        "costs_enabled": bool(costs), "cgt_rate": float(tax),
        "score_col": "score", "weighting": weighting, "max_weight": 1.0,
        "max_adv_participation": 1.0, "allow_substitution": False,
        "execution_delay": 1, "rollover_mode": rollover,
    }


def _max_abs(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.size == 0:
        return 0.0
    diff = np.abs(a - b)
    if np.all(np.isnan(diff)):
        return 0.0
    return float(np.nanmax(diff))


def _compare_weighted(M, W, spread, costs):
    prod = engine.simulate_weighted_book(
        M, W, half_spread_bps=spread, normalise=True, start=1,
        costs_enabled=costs)
    ref = run_reference_long_only(
        M, W, half_spread_bps=spread, impact_bps=0.0,
        costs_enabled=costs, start=1)
    idx = prod["gross"].index.intersection(ref.index)
    fields = ("gross", "net", "turnover")
    out = {}
    for f in fields:
        a, b = prod[f].loc[idx].to_numpy(float), ref[f].loc[idx].to_numpy(float)
        np.testing.assert_allclose(a, b, atol=ATOL, rtol=RTOL, err_msg=f"weighted {f}")
        out[f"max_abs_{f}"] = _max_abs(a, b)
    a, b = prod["cost"].loc[idx].to_numpy(float), ref["cost"].loc[idx].to_numpy(float)
    np.testing.assert_allclose(a, b, atol=COST_ATOL, rtol=COST_RTOL, err_msg="weighted cost")
    out["max_abs_cost"] = _max_abs(a, b)
    a = (1.0 + prod["net"].loc[idx]).cumprod().to_numpy(float)
    b = (1.0 + ref["net"].loc[idx]).cumprod().to_numpy(float)
    np.testing.assert_allclose(a, b, atol=ATOL, rtol=RTOL, err_msg="weighted nav")
    out["max_abs_nav"] = _max_abs(a, b)
    out["n_steps"] = int(len(idx))
    return out


def _compare_frames(a: pd.DataFrame, b: pd.DataFrame, label: str):
    if a.empty and b.empty:
        return {}
    a = a.copy()
    b = b.copy()
    if a.empty:
        a = pd.DataFrame(columns=b.columns)
    if b.empty:
        b = pd.DataFrame(columns=a.columns)
    assert list(a.columns) == list(b.columns), f"{label} columns: {list(a.columns)} vs {list(b.columns)}"
    assert len(a) == len(b), f"{label} row count: {len(a)} vs {len(b)}"
    exact = {"date", "symbol", "side", "reason", "signal_date", "entry_date", "exit_date"}
    out = {}
    for c in a.columns:
        if c in exact:
            assert a[c].tolist() == b[c].tolist(), f"{label}.{c} decision mismatch"
            continue
        x, y = a[c].to_numpy(float), b[c].to_numpy(float)
        np.testing.assert_allclose(x, y, atol=ATOL, rtol=RTOL, err_msg=f"{label}.{c}")
        out[f"max_abs_{label}_{c}"] = _max_abs(x, y)
    return out


def _compare_strategy(M, cfg):
    prod = engine.Backtester(M, engine.PortfolioConfig(**cfg),
                             start=M["calendar"][0]).run()
    ref = run_reference_strategy(M, cfg)
    idx = prod["equity"].index.intersection(ref["equity"].index)
    metrics = {}
    for f in ("equity", "ret", "cash", "n_positions", "exposure", "stale_positions",
              "turnover", "cost", "tax", "after_tax_ret", "after_tax_equity",
              "turnover_cum"):
        x = prod["equity"].loc[idx, f].to_numpy(float)
        y = ref["equity"].loc[idx, f].to_numpy(float)
        np.testing.assert_allclose(x, y, atol=ATOL, rtol=RTOL, err_msg=f"strategy {f}")
        metrics[f"max_abs_eq_{f}"] = _max_abs(x, y)
    metrics.update(_compare_frames(prod["trades"], ref["trades"], "trades"))
    metrics.update(_compare_frames(prod["rejected"], ref["rejected"], "rejected"))
    metrics.update(_compare_frames(prod["positions"], ref["positions"], "positions"))
    assert prod["summary"]["n_trades"] == ref["summary"]["n_trades"]
    assert prod["summary"]["n_rejected"] == ref["summary"]["n_rejected"]
    assert prod["summary"]["max_positions_used"] == ref["summary"]["max_positions_used"]
    assert prod["summary"]["open_positions"] == ref["summary"]["open_positions"]
    for f in ("turnover_one_way_cum", "cost_total", "tax_total", "avg_positions",
              "avg_exposure", "unrealised_exit_turnover", "unrealised_exit_cost"):
        np.testing.assert_allclose(prod["summary"][f], ref["summary"][f],
                                   atol=ATOL, rtol=RTOL, err_msg=f"summary.{f}")
        metrics[f"max_abs_summary_{f}"] = abs(float(prod["summary"][f]) - float(ref["summary"][f]))
    metrics["n_strategy_steps"] = int(len(idx))
    return metrics


# ---- 25 named deterministic scenarios -------------------------------------
def _s01():
    M = _mk({"A": [(100, 100)] * 5, "B": [(50, 50)] * 5})
    return M, _eq_w(M), dict(entry_n=2)

def _s02():
    A = [(100 + i, 101 + i) for i in range(10)]
    M = _mk({"A": A, "B": [(50, 50)] * 10})
    return M, _eq_w(M), dict(entry_n=1)

def _s03():
    M = _mk({"A": [(100, 100), (100, 100), (110, 110), (110, 110)],
             "B": [(100, 100), (100, 100), (100, 100), (100, 100)]})
    return M, _eq_w(M), dict(entry_n=2)

def _s04():
    M = _mk({"A": [(100, 100), (100, 100), (np.nan, np.nan), (105, 105)],
             "B": [(100, 100), (100, 100), (100, 100), (100, 100)]})
    return M, _eq_w(M), dict(entry_n=2)

def _s05():
    M = _mk({"A": [(100, 100), (100, 100), (np.nan, np.nan), (np.nan, np.nan), (120, 120)],
             "B": [(100, 100)] * 5})
    return M, _eq_w(M), dict(entry_n=1)

def _s06():
    M = _mk({"A": [(100, 100), (101, 102), (103, 99), (100, 101)]})
    return M, pd.DataFrame(1.0, index=M["calendar"], columns=M["symbols"]), dict(entry_n=1)

def _s07():
    M = _mk({"A": [(100, 100), (100, 110), (110, 110)],
             "B": [(100, 100), (100, 90), (90, 90)]},
            scores={"A": [100, 100, 1], "B": [90, 1, 100]})
    W = pd.DataFrame([[0.5, 0.5], [1.0, 0.0], [0.0, 1.0]],
                     index=M["calendar"], columns=M["symbols"])
    return M, W, dict(entry_n=2, hold=1)

def _s08():
    M = _mk({"A": [(100, 100), (100, 105), (105, 110)],
             "B": [(100, 100), (100, 95), (95, 95)]})
    return M, _eq_w(M), dict(entry_n=2)

def _s09():
    M = _mk({"A": [(100, 102), (103, 101), (99, 104), (105, 103)],
             "B": [(50, 49), (48, 51), (52, 50), (49, 50)]})
    return M, _eq_w(M), dict(entry_n=2)

def _s10():
    rows = {f"S{i}": [(100 + i, 100 + i + k * 0.1) for k in range(8)] for i in range(10)}
    M = _mk(rows)
    return M, _eq_w(M), dict(entry_n=3)

def _s11():
    M = _mk({"A": [(100, 100), (101, 102), (103, 104), (105, 106)],
             "B": [(100, 100), (99, 98), (97, 96), (95, 94)]},
            scores={"A": [100, 1, 50, 50], "B": [1, 100, 49, 49]})
    W = pd.DataFrame([[0.8, 0.2], [0.2, 0.8], [0.5, 0.5], [0.5, 0.5]],
                     index=M["calendar"], columns=M["symbols"])
    return M, W, dict(entry_n=1, hold=2)

def _s12():
    M = _mk({"A": [(100, 100), (101, 101), (102, 102)],
             "B": [(100, 100), (99, 99), (98, 98)]})
    return M, pd.DataFrame(0.0, index=M["calendar"], columns=M["symbols"]), dict(entry_n=1)

def _s13():
    M = _mk({"A": [(100, 100), (101, 101), (102, 102)],
             "B": [(100, 100), (99, 99), (98, 98)]})
    return M, pd.DataFrame(0.3, index=M["calendar"], columns=M["symbols"]), dict(entry_n=1)

def _s14():
    M = _mk({"A": [(100, 100), (np.nan, 101), (102, 102)],
             "B": [(100, 100), (100, 100), (100, 100)]})
    return M, _eq_w(M), dict(entry_n=1)

def _s15():
    M = _mk({"A": [(100, 100), (100, 100), (np.nan, np.nan),
                   (np.nan, np.nan), (np.nan, np.nan), (90, 90)],
             "B": [(100, 100)] * 6})
    return M, _eq_w(M), dict(entry_n=1)

def _s16():
    M = _mk({"A": [(100, 101), (102, 99), (98, 103), (104, 100)],
             "B": [(50, 51), (49, 52), (53, 48), (47, 54)]})
    return M, _eq_w(M), dict(entry_n=2)

def _s17():
    M = _mk({"A": [(100, 100), (100, 100), (150, 150)],
             "B": [(100, 100), (100, 100), (50, 50)]})
    return M, _eq_w(M), dict(entry_n=1)

def _s18():
    M = _mk({"A": [(100, 100), (101, 101), (102, 102)],
             "B": [(100, 100), (100, 100), (100, 100)],
             "C": [(100, 100), (99, 99), (98, 98)]})
    return M, _eq_w(M), dict(entry_n=2)

def _s19():
    M = _mk({"A": [(100, 100), (101, 102), (103, 104)],
             "B": [(100, 100), (99, 98), (97, 96)]},
            scores={"A": [100, 100, 1], "B": [90, 1, 100]})
    W = pd.DataFrame([[0.5, 0.5], [1.0, 0.0], [0.0, 1.0]],
                     index=M["calendar"], columns=M["symbols"])
    return M, W, dict(entry_n=1, hold=1)

def _s20():
    M = _mk({"A": [(100, 100), (100, 110)], "B": [(100, 100), (100, 90)]})
    return M, _eq_w(M), dict(entry_n=2)

def _s21():
    rows = {"A": [(100 + k * 0.5, 100 + k * 0.5 + 0.2) for k in range(30)],
            "B": [(200 - k * 0.2, 200 - k * 0.2 + 0.1) for k in range(30)]}
    M = _mk(rows)
    return M, _eq_w(M), dict(entry_n=1, hold=5)

def _s22():
    M = _mk({"A": [(10, 10), (10, 10), (np.nan, np.nan), (10, 12), (12, 12)],
             "B": [(10, 10), (10, 10), (10, 10), (10, 10), (10, 10)]})
    return M, _eq_w(M), dict(entry_n=2)

def _s23():
    M = _mk({"A": [(100, 100), (100, 100), (np.nan, np.nan), (80, 80)],
             "B": [(100, 100)] * 4})
    return M, _eq_w(M), dict(entry_n=1)

def _s24():
    M = _mk({"A": [(100, 100), (100, 100), (np.nan, np.nan), (105, 105)],
             "B": [(100, 100), (100, 100), (100, 100), (100, 100)]},
            scores={"A": 100.0, "B": 90.0})
    W = pd.DataFrame([[0.5, 0.5], [0.5, 0.5], [1.0, 0.0], [1.0, 0.0]],
                     index=M["calendar"], columns=M["symbols"])
    return M, W, dict(entry_n=1, hold=2)

def _s25():
    M = _mk({k: [(100, 100), (101, 99), (98, 102), (103, 101)]
             for k in ["A", "B", "C", "D"]},
            scores={"A": 100, "B": 90, "C": 80, "D": 70})
    W = pd.DataFrame([[0.25, 0.25, 0.25, 0.25], [1, 0, 0, 0],
                      [0, 0, 1, 0], [0.25, 0.25, 0.25, 0.25]],
                     index=M["calendar"], columns=M["symbols"])
    return M, W, dict(entry_n=2, hold=2)


SCENARIOS = {
    "case_01_flat": _s01, "case_02_trend": _s02, "case_03_gap_open": _s03,
    "case_04_suspension_reopen": _s04, "case_05_multiday_suspension": _s05,
    "case_06_single_name": _s06, "case_07_rebalance_target_change": _s07,
    "case_08_costs_enabled": _s08, "case_09_intraday_vol": _s09,
    "case_10_many_names": _s10, "case_11_two_rebalances": _s11,
    "case_12_all_cash_target": _s12, "case_13_partial_target_sum": _s13,
    "case_14_nan_open_blocks_trade": _s14, "case_15_delayed_reopen": _s15,
    "case_16_alternating": _s16, "case_17_large_gap": _s17,
    "case_18_three_names": _s18, "case_19_costs_and_rebalance": _s19,
    "case_20_zero_costs_explicit": _s20, "case_21_long_series": _s21,
    "case_22_single_day_suspension_middle": _s22,
    "case_23_reopen_down": _s23, "case_24_weights_change_during_suspension": _s24,
    "case_25_four_names_turnover": _s25,
}

MODES = {
    "nocost_notax": (False, 0.0, 0.0),
    "cost_notax": (True, 0.0, 10.0),
    "nocost_tax": (False, 0.15, 0.0),
    "cost_tax": (True, 0.15, 10.0),
}


def run_reconciliation(case_id, mode_id):
    M, W, cfg_extra = SCENARIOS[case_id]()
    costs, tax, spread = MODES[mode_id]
    cfg = _cfg(M, costs=costs, tax=tax, spread=spread, **cfg_extra)
    metrics = _compare_weighted(M, W, spread, costs)
    metrics.update(_compare_strategy(M, cfg))
    return {
        "scenario": case_id, "mode": mode_id, "costs_enabled": costs,
        "cgt_rate": tax, "half_spread_bps": spread,
        "n_symbols": int(len(M["symbols"])), "n_sessions": int(len(M["calendar"])),
        "status": "PASS", **metrics,
    }


@pytest.mark.parametrize("case_id", list(SCENARIOS))
@pytest.mark.parametrize("mode_id", list(MODES))
def test_named_scenario_reconciles(case_id, mode_id):
    result = run_reconciliation(case_id, mode_id)
    assert result["status"] == "PASS"


def test_all_25_named_scenarios_present():
    assert len(SCENARIOS) == 25
    assert len(MODES) == 4
