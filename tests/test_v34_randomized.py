"""Deterministic randomized V3.4 reconciliation and property validation.

Master seed: 20261215. The suite runs 500 synthetic scenarios with no private
Parquet input, then applies the documented invariant/metamorphic checks A-F.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from results.alpha_research_v3_1 import v31_engine as engine
from tests.reference_shares_cash import run_reference_long_only
from tests.test_v34_reconciliation import (
    ATOL, RTOL, _cfg, _compare_strategy, _mk,
)

MASTER_SEED = 20261215
N_SCENARIOS = 500


def _scenario(seed):
    rng = np.random.default_rng(MASTER_SEED + seed)
    nsym = int(rng.integers(1, 6))
    nT = int(rng.integers(4, 20))
    syms = [f"S{i}" for i in range(nsym)]
    dates = pd.date_range("2024-01-01", periods=nT, freq="B")
    recs = []
    # Exogenous price factor + idiosyncratic shocks; never fitted/filtered.
    f = np.cumsum(rng.normal(0.0, 0.01, nT))
    for j, sym in enumerate(syms):
        px = 50.0 + 20.0 * j + rng.uniform(-5, 5)
        for i, d in enumerate(dates):
            susp = i > 0 and i < nT - 1 and rng.random() < 0.05
            if susp:
                o = c = np.nan
                gap = 99.0
            else:
                ret = 0.01 * f[i] + rng.normal(0.0, 0.015)
                o = max(1.0, px * (1.0 + ret * 0.3))
                c = max(1.0, px * (1.0 + ret))
                gap = 1.0
                px = c
            hi = o if np.isfinite(o) and np.isfinite(c) else (o if np.isfinite(o) else c)
            lo = c if np.isfinite(o) and np.isfinite(c) else (c if np.isfinite(c) else o)
            hi, lo = max(o, c) if np.isfinite(o) and np.isfinite(c) else hi, min(o, c) if np.isfinite(o) and np.isfinite(c) else lo
            recs.append({
                "date": d, "symbol": sym, "adj_open": o, "adj_close": c,
                "adj_high": hi, "adj_low": lo, "Raw Open": o, "Raw Close": c,
                "Raw High": hi, "Raw Low": lo, "eligible": True, "bar_no": 999,
                "adv20_rs_m": 100.0, "Volume": 1_000_000, "vol_20": 0.1,
                "score": float(j + 1), "Gap Sessions": gap,
            })
    panel = pd.DataFrame(recs)
    M = engine.prepare_matrices(panel)
    M["panel"] = panel
    M["score"] = (panel.pivot(index="date", columns="symbol", values="score")
                  .reindex(index=M["calendar"], columns=M["symbols"]).astype(float))
    w = rng.uniform(0.0, 1.0, (nT, nsym))
    for j in range(nsym):
        for i in range(nT):
            if not np.isfinite(M["adj_close"].iloc[i, j]):
                w[i, j] = 0.0
    w[0, :] = w[1, :]
    denom = w.sum(axis=1, keepdims=True)
    denom[denom == 0] = 1.0
    w = w / denom
    W = pd.DataFrame(w, index=M["calendar"], columns=M["symbols"])
    costs_enabled = bool(rng.integers(0, 2))
    half_spread = float(rng.choice([0.0, 5.0, 10.0, 20.0]))
    cgt_rate = float(rng.choice([0.0, 0.15]))
    cfg = _cfg(M, entry_n=min(2, nsym), hold=2, costs=costs_enabled,
               tax=cgt_rate, spread=half_spread)
    return M, W, cfg, costs_enabled, half_spread, cgt_rate


def _signature(seed):
    M, W, cfg, costs, spread, tax = _scenario(seed)
    return (M["adj_open"].to_numpy(float).tobytes(),
            M["adj_close"].to_numpy(float).tobytes(),
            W.to_numpy(float).tobytes(), costs, spread, tax)


def _check_scenario(seed):
    M, W, cfg, costs, spread, tax = _scenario(seed)
    prod = engine.simulate_weighted_book(
        M, W, half_spread_bps=spread, normalise=True, start=1,
        costs_enabled=costs)
    ref = run_reference_long_only(
        M, W, half_spread_bps=spread, costs_enabled=costs, start=1)
    pd.testing.assert_index_equal(prod["gross"].index, ref.index, check_names=False)
    idx = ref.index
    for f in ("gross", "net", "turnover"):
        np.testing.assert_allclose(prod[f].loc[idx].to_numpy(float),
                                   ref[f].loc[idx].to_numpy(float),
                                   atol=ATOL, rtol=RTOL, err_msg=f"seed {seed} {f}")
    pnav = (1.0 + prod["net"].loc[idx]).cumprod().to_numpy(float)
    rnav = (1.0 + ref["net"].loc[idx]).cumprod().to_numpy(float)
    np.testing.assert_allclose(pnav, rnav, atol=ATOL, rtol=RTOL,
                               err_msg=f"seed {seed} nav")
    strategy = _compare_strategy(M, cfg)
    # include benchmark-style max errors for V3.5 reporting
    strategy["max_abs_benchmark_net"] = strategy.get("max_abs_eq_ret")
    strategy["max_abs_benchmark_nav"] = strategy.get("max_abs_eq_equity")
    strategy["max_abs_weighted_nav"] = float(np.max(np.abs(pnav-rnav))) if len(pnav) else 0.0
    return strategy


def run_randomized(limit=N_SCENARIOS):
    """Execute deterministic scenarios and return a machine-readable summary."""
    rows = []
    for seed in range(int(limit)):
        try:
            metrics = _check_scenario(seed)
            strategy_keys = [k for k in metrics if k.startswith("max_abs_eq_") or k.startswith("max_abs_summary_") or k.startswith("max_abs_trades_") or k.startswith("max_abs_rejected_") or k.startswith("max_abs_positions_")]
            bench_keys = [k for k in metrics if k.startswith("max_abs_benchmark_") or k.startswith("max_abs_weighted_")]
            max_diff = max([float(v) for k, v in metrics.items() if k.startswith("max_abs_")], default=0.0)
            max_strategy = max([float(metrics[k]) for k in strategy_keys], default=0.0)
            max_benchmark = max([float(metrics[k]) for k in bench_keys], default=0.0)
            rows.append({
                "seed": seed, "master_seed": MASTER_SEED, "status": "PASS",
                "max_abs_diff": max_diff,
                "max_strategy_abs_diff": max_strategy,
                "max_benchmark_abs_diff": max_benchmark,
                "failure": "",
            })
        except Exception as exc:  # collect every failing seed deterministically
            rows.append({
                "seed": seed, "master_seed": MASTER_SEED, "status": "FAIL",
                "max_abs_diff": np.nan,
                "max_strategy_abs_diff": np.nan,
                "max_benchmark_abs_diff": np.nan,
                "failure": str(exc)[:300],
            })
    return rows


def test_randomized_500_scenarios_pass():
    rows = run_randomized(N_SCENARIOS)
    failures = [(r["seed"], r["failure"]) for r in rows if r["status"] != "PASS"]
    assert len(rows) == N_SCENARIOS
    assert not failures, f"failing seeds: {failures}"


def test_master_seed_is_fixed():
    assert _signature(17) == _signature(17)
    assert _signature(499) == _signature(499)


# ---- Invariants / metamorphic checks A-F ----------------------------------
def test_invariant_A_zero_target_has_no_turnover_or_cost():
    M = _mk({"A": [(100, 100), (101, 101)], "B": [(50, 50), (50, 50)]})
    W = pd.DataFrame(0.0, index=M["calendar"], columns=M["symbols"])
    b = engine.simulate_weighted_book(M, W, costs_enabled=True)
    assert np.allclose(b["turnover"].to_numpy(float), 0.0, atol=ATOL)
    assert np.allclose(b["cost"].to_numpy(float), 0.0, atol=ATOL)
    assert np.allclose(b["net"].to_numpy(float), 0.0, atol=ATOL)


def test_metamorphic_B_uniform_price_scale_preserves_zero_cost_returns():
    rows = [(100, 102), (101, 103), (103, 101)]
    M1 = _mk({"A": rows, "B": [(50, 51), (51, 52), (52, 50)]})
    M2 = _mk({"A": [(o * 4.0, c * 4.0) for o, c in rows],
              "B": [(o * 4.0, c * 4.0) for o, c in [(50, 51), (51, 52), (52, 50)]]})
    W1 = pd.DataFrame([[0.5, 0.5]] * len(M1["calendar"]),
                      index=M1["calendar"], columns=M1["symbols"])
    W2 = W1.copy()
    W2.index = M2["calendar"]
    a = engine.simulate_weighted_book(M1, W1, costs_enabled=False)
    b = engine.simulate_weighted_book(M2, W2, costs_enabled=False)
    np.testing.assert_allclose(a["gross"].to_numpy(float), b["gross"].to_numpy(float),
                               atol=ATOL, rtol=RTOL)


def test_invariant_C_flat_prices_give_zero_return_without_costs():
    M = _mk({"A": [(100, 100)] * 4, "B": [(50, 50)] * 4})
    W = pd.DataFrame([[0.5, 0.5]] * 4, index=M["calendar"], columns=M["symbols"])
    b = engine.simulate_weighted_book(M, W, costs_enabled=False)
    np.testing.assert_allclose(b["gross"].to_numpy(float), 0.0, atol=ATOL)
    np.testing.assert_allclose(b["net"].to_numpy(float), 0.0, atol=ATOL)


def test_invariant_D_costs_enabled_flag_is_a_master_switch():
    M = _mk({"A": [(100, 100), (101, 102)], "B": [(50, 50), (51, 49)]})
    W = pd.DataFrame([[0.5, 0.5]] * 2, index=M["calendar"], columns=M["symbols"])
    off = engine.simulate_weighted_book(M, W, half_spread_bps=25.0, costs_enabled=False)
    off_zero = engine.simulate_weighted_book(M, W, half_spread_bps=0.0, costs_enabled=False)
    for f in ("gross", "net", "turnover", "cost"):
        np.testing.assert_allclose(off[f].to_numpy(float), off_zero[f].to_numpy(float),
                                   atol=ATOL, rtol=RTOL)


def test_metamorphic_E_suspended_day_has_no_trade_and_full_reopen_move():
    M = _mk({"A": [(100, 100), (100, 100), (np.nan, np.nan), (105, 105)],
             "B": [(100, 100)] * 4})
    W = pd.DataFrame([[0.5, 0.5]] * 4, index=M["calendar"], columns=M["symbols"])
    b = engine.simulate_weighted_book(M, W, costs_enabled=False)
    assert b["turnover"].iloc[1] == 0.0
    np.testing.assert_allclose((1.0 + b["gross"]).prod() - 1.0, 0.025, atol=ATOL)


def test_invariant_F_rollover_modes_keep_exposure_when_requested():
    cfg_kwargs = dict(
        id="inv-f", mode="fixed", entry_n=1, max_positions=1, holding_period=2,
        rebalance="daily", price_floor=0.0, min_adv_m=0.0, min_bars=0,
        half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, cgt_rate=0.0,
        score_col="score",
    )
    M = _mk({"A": [(100, 100)] * 8})
    for mode in ("replacement", "netted"):
        res = engine.Backtester(M, engine.PortfolioConfig(
            **cfg_kwargs, rollover_mode=mode), start=M["calendar"][0]).run()
        assert (res["equity"]["n_positions"].iloc[1:] >= 1).all(), mode
