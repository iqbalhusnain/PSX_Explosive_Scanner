
import numpy as np
import pandas as pd
import pytest

from results.alpha_research_v3_1 import v31_engine as engine


def _market(rows, symbol="AAA"):
    dates = pd.date_range("2024-01-01", periods=len(rows), freq="B")
    recs = []
    for i, row in enumerate(rows):
        o, c = row[0], row[1]
        h = row[2] if len(row) > 2 and row[2] is not None else (max(o, c) if np.isfinite(o) and np.isfinite(c) else (o if np.isfinite(o) else c))
        l = row[3] if len(row) > 3 and row[3] is not None else (min(o, c) if np.isfinite(o) and np.isfinite(c) else (o if np.isfinite(o) else c))
        recs.append({
            "date": dates[i], "symbol": symbol,
            "adj_open": float(o), "adj_close": float(c), "adj_high": float(h), "adj_low": float(l),
            "Raw Open": float(o), "Raw Close": float(c), "Raw High": float(h), "Raw Low": float(l),
            "eligible": True, "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000,
            "vol_20": 0.10, "score": 1.0, "Gap Sessions": 1.0,
        })
    panel = pd.DataFrame(recs)
    M = engine.prepare_matrices(panel)
    M["panel"] = panel
    # ensure score matrix exists for Backtester
    if "score" not in M:
        M["score"] = M["panel"].pivot(index="date", columns="symbol", values="score").reindex(index=M["calendar"], columns=M["symbols"]).astype(float)
    return M


def _market_multi(symbol_rows):
    # symbol_rows: {sym: [(o,c,h,l), ...]}
    syms = list(symbol_rows.keys())
    n = len(next(iter(symbol_rows.values())))
    dates = pd.date_range("2024-01-01", periods=n, freq="B")
    recs = []
    for sym in syms:
        rows = symbol_rows[sym]
        for i, row in enumerate(rows):
            o,c = row[0], row[1]
            h = row[2] if len(row) > 2 else max(o,c)
            l = row[3] if len(row) > 3 else min(o,c)
            recs.append({
                "date": dates[i], "symbol": sym,
                "adj_open": float(o), "adj_close": float(c), "adj_high": float(h), "adj_low": float(l),
                "Raw Open": float(o), "Raw Close": float(c), "Raw High": float(h), "Raw Low": float(l),
                "eligible": True, "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000,
                "vol_20": 0.10, "score": 1.0, "Gap Sessions": 1.0,
            })
    panel = pd.DataFrame(recs)
    M = engine.prepare_matrices(panel)
    M["panel"] = panel
    # ensure score matrix exists for Backtester
    if "score" not in M:
        M["score"] = M["panel"].pivot(index="date", columns="symbol", values="score").reindex(index=M["calendar"], columns=M["symbols"]).astype(float)
    return M


def test_defect1_benchmark_weight_drift_and_turnover():
    # A:100->100->105, B:100->100->100, then A opens 110.25
    M = _market_multi({
        "A": [(100,100),(100,105),(110.25,110.25)],
        "B": [(100,100),(100,100),(100,100)],
    })
    bm = engine.build_benchmarks(M, half_spread_bps=0.0, min_price=0.0, min_adv_m=0.0, min_bars=0, costs_enabled=False)
    ew = bm["ew"]
    # session 2 (index 0 in returns) is entry day: buy at open 100/100, close 105/100 => NAV 1.025
    np.testing.assert_allclose(ew["gross"].iloc[0], 0.025, atol=1e-12)
    # session 3: overnight drift then rebalance to equal weight at open
    # opening NAV = 0.5*(110.25/100?) no: values after session2 close are A=0.5*1.05=0.525, B=0.5*1.0=0.5 NAV=1.025
    # open session3: A 110.25 vs prev close 105 => +5%, B 100 vs 100 => 0%
    # open values: A=0.525*1.05=0.55125, B=0.5*1.0=0.5, nav_open=1.05125
    np.testing.assert_allclose(ew["gross"].iloc[1], (1.05125/1.025 - 1.0), atol=1e-12)
    # turnover at session3 open: from drifted weights (0.55125/1.05125,0.5/1.05125) to (0.5,0.5)
    expected_turn = abs(0.5 - 0.55125/1.05125) + abs(0.5 - 0.5/1.05125)
    np.testing.assert_allclose(ew["turnover"].iloc[1], expected_turn, atol=1e-10)
    assert ew["turnover"].iloc[1] > 0.048  # ~4.875%
    # ending NAV should remain 1.05125 (rebalance, no costs, no intraday move)
    nav = (1.0 + ew["gross"]).cumprod()
    np.testing.assert_allclose(nav.iloc[-1], 1.05125, atol=1e-12)


def test_defect2_suspension_reopening_return_not_lost():
    # day1 buy/hold, day2 suspend (NaN), day3 reopen +5%
    M = _market([(100,100),(100,100),(np.nan,np.nan),(105,105)])
    bm = engine.build_benchmarks(M, half_spread_bps=0.0, min_price=0.0, min_adv_m=0.0, min_bars=0, costs_enabled=False)
    gross = bm["ew"]["gross"]
    cum = float((1.0 + gross).prod() - 1.0)
    np.testing.assert_allclose(cum, 0.05, atol=1e-10)


def test_defect3_fixed_mode_rollover_no_unintended_cash_gap():
    # one continuously eligible stock, hold 2 sessions, 8 sessions total
    rows = [(100,100) for _ in range(8)]
    M = _market(rows, symbol="AAA")
    cfg_kwargs = dict(
        id="t", mode="fixed", entry_n=1, max_positions=1, holding_period=2,
        rebalance="daily", price_floor=0.0, min_adv_m=0.0, min_bars=0,
        half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, cgt_rate=0.0,
        score_col="score",
    )
    # V3.4: replacement mode should prevent unintended cash gap on rollover.
    # Baseline lacks rollover_mode and has the bug.
    if "rollover_mode" in engine.PortfolioConfig.__dataclass_fields__:
        cfg_kwargs["rollover_mode"] = "replacement"
    cfg = engine.PortfolioConfig(**cfg_kwargs)
    res = engine.Backtester(M, cfg, start=M["calendar"][0]).run()
    eq = res["equity"]
    # after first entry, should remain invested on rollover dates (no 0,0,1,1,0,0 gap pattern)
    assert (eq["n_positions"].iloc[2:] >= 1).all(), eq["n_positions"].tolist()


def test_defect3_netted_mode_keeps_continuous_exposure():
    rows = [(100,100) for _ in range(8)]
    M = _market(rows, symbol="AAA")
    if "rollover_mode" not in engine.PortfolioConfig.__dataclass_fields__:
        return
    cfg = engine.PortfolioConfig(
        id="t", mode="fixed", entry_n=1, max_positions=1, holding_period=2,
        rebalance="daily", price_floor=0.0, min_adv_m=0.0, min_bars=0,
        half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, cgt_rate=0.0,
        score_col="score", rollover_mode="netted",
    )
    res = engine.Backtester(M, cfg, start=M["calendar"][0]).run()
    eq = res["equity"]
    assert (eq["n_positions"].iloc[2:] >= 1).all(), eq["n_positions"].tolist()


def test_suspension_multiday_reopen_captured():
    # multi-day suspension then reopen
    M = _market([(100,100),(100,100),(np.nan,np.nan),(np.nan,np.nan),(110,110)])
    bm = engine.build_benchmarks(M, half_spread_bps=0.0, min_price=0.0, min_adv_m=0.0, min_bars=0, costs_enabled=False)
    cum = float((1.0 + bm["ew"]["gross"]).prod() - 1.0)
    np.testing.assert_allclose(cum, 0.10, atol=1e-10)


def test_suspension_reopen_with_costs_no_phantom_turnover():
    M = _market([(100,100),(100,100),(np.nan,np.nan),(105,105)])
    bm = engine.build_benchmarks(M, half_spread_bps=10.0, min_price=0.0, min_adv_m=0.0, min_bars=0, costs_enabled=True)
    # only initial buy should create turnover; suspension/reopen should not create fake turnover
    assert bm["ew"]["turnover"].iloc[0] > 0
    # middle day no tradable turnover
    assert bm["ew"]["turnover"].iloc[1] == 0.0
    # reopen day: no forced trade if already holding
    assert bm["ew"]["turnover"].iloc[2] == 0.0


# ---- V3.4 A-I case matrix: suspensions / missing reopens -------------------
def _ew(M):
    return pd.DataFrame(1.0 / len(M["symbols"]), index=M["calendar"], columns=M["symbols"])


def _susp_A():
    M = _market([(100, 100), (100, 100), (np.nan, np.nan), (105, 105)])
    b = engine.build_benchmarks(M, half_spread_bps=0.0, min_price=0.0,
                                min_adv_m=0.0, min_bars=0, costs_enabled=False)["ew"]
    np.testing.assert_allclose((1.0 + b["gross"]).prod() - 1.0, 0.05, atol=1e-10)


def _susp_B():
    M = _market([(100, 100), (100, 100), (np.nan, np.nan),
                 (np.nan, np.nan), (110, 110)])
    b = engine.build_benchmarks(M, half_spread_bps=0.0, min_price=0.0,
                                min_adv_m=0.0, min_bars=0, costs_enabled=False)["ew"]
    np.testing.assert_allclose((1.0 + b["gross"]).prod() - 1.0, 0.10, atol=1e-10)


def _susp_C():
    M = _market([(100, 100), (100, 100), (np.nan, np.nan), (105, 105)])
    b = engine.build_benchmarks(M, half_spread_bps=10.0, min_price=0.0,
                                min_adv_m=0.0, min_bars=0, costs_enabled=True)["ew"]
    assert np.allclose(b["turnover"].iloc[1:].to_numpy(float), 0.0, atol=1e-12)
    assert np.allclose(b["cost"].iloc[1:].to_numpy(float), 0.0, atol=1e-12)


def _susp_D():
    M = _market([(100, 100), (np.nan, 101), (102, 102)])
    b = engine.build_benchmarks(M, half_spread_bps=0.0, min_price=0.0,
                                min_adv_m=0.0, min_bars=0, costs_enabled=False)["ew"]
    # Missing open blocks entry; the following valid open is a new entry opportunity.
    assert b["turnover"].iloc[0] == 0.0
    assert b["turnover"].iloc[1] > 0.0


def _susp_E():
    M = _market([(100, 100), (100, 100), (np.nan, np.nan), (80, 80)])
    b = engine.build_benchmarks(M, half_spread_bps=0.0, min_price=0.0,
                                min_adv_m=0.0, min_bars=0, costs_enabled=False)["ew"]
    np.testing.assert_allclose((1.0 + b["gross"]).prod() - 1.0, -0.20, atol=1e-10)


def _susp_F():
    M = _market([(100, 100), (100, 100), (100, 100), (110, 110)])
    M["Gap Sessions"].iloc[2] = 99.0
    M["panel"].loc[M["calendar"][2], "Gap Sessions"] = 99.0
    b = engine.build_benchmarks(M, half_spread_bps=0.0, min_price=0.0,
                                min_adv_m=0.0, min_bars=0, costs_enabled=False)["ew"]
    assert b["turnover"].iloc[1] == 0.0


def _susp_G():
    M = _market_multi({"A": [(100, 100)] * 4, "B": [(100, 100), (100, 100),
                                                     (np.nan, np.nan), (105, 105)]})
    W = pd.DataFrame([[0.5, 0.5], [0.5, 0.5], [1.0, 0.0], [1.0, 0.0]],
                     index=M["calendar"], columns=M["symbols"])
    b = engine.simulate_weighted_book(M, W, costs_enabled=False)
    # B stays locked; A is the only tradable target and absorbs the free budget.
    assert b["turnover"].iloc[2] > 0.0


def _susp_H():
    M = _market([(np.nan, np.nan), (np.nan, np.nan), (100, 100), (105, 105)])
    b = engine.build_benchmarks(M, half_spread_bps=0.0, min_price=0.0,
                                min_adv_m=0.0, min_bars=0, costs_enabled=False)["ew"]
    assert np.allclose(b["turnover"].iloc[:2].to_numpy(float), 0.0, atol=1e-12)


def _susp_I():
    M = _market_multi({"A": [(100, 100), (100, 100), (np.nan, np.nan), (105, 105)],
                       "B": [(100, 100)] * 4})
    W = pd.DataFrame([[0.5, 0.5], [0.5, 0.5], [1.0, 0.0], [1.0, 0.0]],
                     index=M["calendar"], columns=M["symbols"])
    b = engine.simulate_weighted_book(M, W, half_spread_bps=10.0, costs_enabled=True)
    assert b["turnover"].iloc[2] <= b["turnover"].iloc[0]


SUSPENSION_CASES = {
    "A": _susp_A, "B": _susp_B, "C": _susp_C, "D": _susp_D, "E": _susp_E,
    "F": _susp_F, "G": _susp_G, "H": _susp_H, "I": _susp_I,
}


@pytest.mark.parametrize("case", list(SUSPENSION_CASES))
def test_suspension_case_matrix_A_to_I(case):
    SUSPENSION_CASES[case]()


# ---- V3.4 A-I case matrix: fixed-mode rollover -----------------------------
def _fixed(rows_by_sym, scores=None, **overrides):
    M = _market_multi(rows_by_sym)
    if scores:
        for sym, values in scores.items():
            seq = values if isinstance(values, (list, tuple, np.ndarray)) else [values] * len(M["calendar"])
            M["score"][sym] = seq
            M["panel"].loc[M["panel"]["symbol"] == sym, "score"] = list(seq)
    cfg = dict(id="roll", mode="fixed", entry_n=1, max_positions=1,
               holding_period=2, rebalance="daily", price_floor=0.0,
               min_adv_m=0.0, min_bars=0, half_spread_bps=0.0,
               impact_bps=0.0, costs_enabled=False, cgt_rate=0.0,
               score_col="score", rollover_mode="replacement")
    cfg.update(overrides)
    return engine.Backtester(M, engine.PortfolioConfig(**cfg),
                             start=M["calendar"][0]).run()


def _roll_A():
    e = _fixed({"A": [(100, 100)] * 8}, rollover_mode="legacy")["equity"]
    assert (e["n_positions"].iloc[2:] == 0).any()  # original fixed-cohort gap preserved


def _roll_B():
    e = _fixed({"A": [(100, 100)] * 8})["equity"]
    assert (e["n_positions"].iloc[1:] >= 1).all()


def _roll_C():
    e = _fixed({"A": [(100, 100)] * 8}, rollover_mode="netted")["equity"]
    assert (e["n_positions"].iloc[1:] >= 1).all()


def _roll_D():
    e = _fixed({"A": [(100, 100)] * 8, "B": [(50, 50)] * 8},
               scores={"A": 100.0, "B": 90.0})["equity"]
    assert (e["n_positions"].iloc[1:] == 1).all()


def _roll_E():
    e = _fixed({"A": [(100, 100)] * 8}, holding_period=3)["equity"]
    first = e.index[e["n_positions"] > 0][0]
    assert (e.loc[first:, "n_positions"] >= 1).all()


def _roll_F():
    M = _market_multi({"A": [(100, 100)] * 6})
    M["Gap Sessions"].iloc[3] = 99.0
    M["panel"].loc[M["calendar"][3], "Gap Sessions"] = 99.0
    cfg = engine.PortfolioConfig(id="roll", mode="fixed", entry_n=1,
                                 max_positions=1, holding_period=2,
                                 rebalance="daily", price_floor=0.0,
                                 min_adv_m=0.0, min_bars=0, half_spread_bps=0.0,
                                 costs_enabled=False, cgt_rate=0.0,
                                 score_col="score", rollover_mode="replacement")
    e = engine.Backtester(M, cfg, start=M["calendar"][0]).run()["equity"]
    assert e["n_positions"].iloc[2] >= 1  # locked holding is carried, not exited


def _roll_G():
    e = _fixed({"A": [(100, 100), (100, 101), (101, 102), (102, 103)],
                "B": [(50, 50), (51, 50), (50, 49), (49, 48)]},
               scores={"A": [100, 1, 1, 1], "B": [90, 100, 100, 100]},
               holding_period=1)["equity"]
    assert (e["n_positions"].iloc[1:] >= 1).all()


def _roll_H():
    e = _fixed({"A": [(100, 100)] * 8}, half_spread_bps=10.0,
               costs_enabled=True, cgt_rate=0.15)["equity"]
    assert (e["n_positions"].iloc[1:] >= 1).all()
    assert np.isfinite(e["cash"]).all()


def _roll_I():
    e = _fixed({"A": [(100, 100)] * 8})["equity"]
    np.testing.assert_allclose(e["exposure"].iloc[1:].to_numpy(float), 1.0, atol=1e-10)


ROLLOVER_CASES = {
    "A": _roll_A, "B": _roll_B, "C": _roll_C, "D": _roll_D, "E": _roll_E,
    "F": _roll_F, "G": _roll_G, "H": _roll_H, "I": _roll_I,
}


@pytest.mark.parametrize("case", list(ROLLOVER_CASES))
def test_rollover_case_matrix_A_to_I(case):
    ROLLOVER_CASES[case]()
