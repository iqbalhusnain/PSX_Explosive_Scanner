"""Synthetic V3.2 accounting checks for PSX_Explosive_Scanner.

Place in tests/ at the repository root and run
    python -m pytest -q tests/test_v32_accounting.py
The benchmark starts flat and trades at the next open. The tax checks use
the engine's annual net-gain assumption, with settlement by year end.
No historical files, network, or market data are needed.
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ENGINE_DIR = Path(__file__).resolve().parents[1] / "results" / "alpha_research_v3_1"
sys.path.insert(0, str(ENGINE_DIR))
import v31_engine as engine  # noqa: E402


def _market(bars):
    dates = pd.bdate_range("2024-01-02", periods=len(bars))
    rows = []
    for date, (op, close) in zip(dates, bars):
        rows.append({
            "date": date, "symbol": "AAA", "sector": "TEST",
            "adj_open": op, "adj_close": close, "adj_high": max(op, close),
            "adj_low": min(op, close), "Raw Open": op, "Raw Close": close,
            "bar_no": 500, "Volume": 1_000_000, "adv20_rs_m": 100.0,
            "vol_20": 0.1, "Gap Sessions": 0, "eligible": True,
            "extreme_move": False, "entry_unbuyable": False,
            "donch_close_252": 0.8,
        })
    return engine.prepare_matrices(pd.DataFrame(rows))


def _config(**updates):
    fields = dict(entry_n=1, max_positions=1, exit_rank=1, rebalance="daily",
                  half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, cgt_rate=0.0)
    fields.update(updates)
    return engine.PortfolioConfig(**fields)


def _check_window(offset):
    market = _market([(100+i, 100+i) for i in range(8)])
    start = market["calendar"][offset]
    result = engine.Backtester(market, _config(), start=start).run()
    eq = result["equity"]
    assert not result["positions"].empty
    assert eq.index.equals(market["calendar"][offset + 1:])
    # The initial capital is one and only the selected window is tradable.
    np.testing.assert_allclose((1 + eq["ret"]).cumprod(), eq["equity"],
                               atol=1e-12, rtol=0)


def test_start_one_session_late_preserves_nav_identity():
    _check_window(1)


def test_start_two_sessions_late_stays_in_bounds():
    _check_window(2)


def test_after_tax_nav_reconciles_to_realized_cash():
    market = _market([(100, 100), (100, 100), (105, 105)])
    cfg = _config(mode="fixed", holding_period=1, cgt_rate=0.15)
    result = engine.Backtester(market, cfg).run()
    eq = result["equity"]
    assert len(result["trades"]) == 1
    assert eq["n_positions"].iloc[-1] == 0
    np.testing.assert_allclose(eq["tax"].sum(), 0.0075, atol=1e-12)
    np.testing.assert_allclose(eq["after_tax_equity"].iloc[-1], 1.0425, atol=1e-12)
    np.testing.assert_allclose((1 + eq["after_tax_ret"]).cumprod(),
                               eq["after_tax_equity"], atol=1e-12)


def test_annual_net_gain_tax_is_independent_of_order():
    market = _market([(100, 100)] * 3)
    bt = engine.Backtester(market, _config(cgt_rate=0.15))
    totals = []
    for outcomes in [(100, -100), (-100, 100)]:
        state = dict(year=2024, net=0.0, paid=0.0)
        paid = sum(bt._tax_step(pnl, 2024, state) for pnl in outcomes)
        # Trigger the year boundary so any net settlement can be recognized.
        paid += bt._tax_step(0.0, 2025, state)
        totals.append(paid)
    np.testing.assert_allclose(totals, [0.0, 0.0], atol=1e-12)


def test_first_benchmark_purchase_excludes_pre_entry_gap():
    market = _market([(100, 100), (105, 110.25), (110.25, 110.25)])
    book = engine.build_benchmarks(market, half_spread_bps=10.0)["ew"]
    # The first possible purchase is at 105, after the overnight gap.
    np.testing.assert_allclose(book["gross"].iloc[0], 0.05, atol=1e-12)
    assert book["turnover"].iloc[0] > 0
    assert book["cost"].iloc[0] > 0


def test_existing_benchmark_holding_includes_overnight_return():
    market = _market([(100, 100), (100, 100), (105, 110.25)])
    book = engine.build_benchmarks(market, half_spread_bps=10.0)["ew"]
    # The purchase was filled on day two, before the gap on day three.
    np.testing.assert_allclose(book["gross"].iloc[1], 0.1025, atol=1e-12)


def test_locked_benchmark_order_does_not_create_a_holding():
    market = _market([(100, 100), (100, 100), (110, 110), (115.5, 115.5)])
    targets = pd.DataFrame({"AAA": [0.0, 1.0, 1.0, 1.0]}, index=market["calendar"])
    book = engine.simulate_weighted_book(market, targets, half_spread_bps=10.0)
    # The 10% opening gap blocks day three's buy. The eventual day-four
    # purchase earns zero intraday and cannot earn the earlier 5% gap.
    np.testing.assert_allclose(book["gross"], [0.0, 0.0, 0.0], atol=1e-12)
    assert book["turnover"].iloc[1] == 0
    assert book["turnover"].iloc[2] > 0
    assert book["cost"].iloc[2] > 0
