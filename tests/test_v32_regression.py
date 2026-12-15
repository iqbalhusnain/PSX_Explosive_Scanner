import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
V31_DIR = ROOT / "results" / "alpha_research_v3_1"
V3_DIR = ROOT / "results" / "alpha_research_v3"
for p in (str(V31_DIR), str(V3_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from v31_engine import (  # noqa: E402
    Backtester, PortfolioConfig, add_features, build_benchmarks, build_factors, prepare_matrices,
)


def make_panel(rows):
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    defaults = {
        "sector": "TEST", "eligible": True, "extreme_move": False, "entry_unbuyable": False,
        "bar_no": 999, "Gap Sessions": 0, "Volume": 1_000_000,
        "Raw Open": None, "Raw High": None, "Raw Low": None, "Raw Close": None,
        "Open": None, "High": None, "Low": None, "Close": None,
        "adj_open": None, "adj_high": None, "adj_low": None, "adj_close": None,
        "value_rs": 1_000_000_000, "adv20_rs_m": 100.0, "log_value": 20.0,
        "vol_10": 0.1, "vol_20": 0.1, "vol_60": 0.1, "wick_tail_10": 0.0, "wick_z_60": 0.0,
        "dist_ma_200": 1.0, "amihud_20": 0.0, "ret1": 0.0, "ret_10": 0.0, "ret_20": 0.0,
        "ret_60": 0.0, "ret_120": 0.0, "ret_252": 0.0, "mom_20": 0.0, "mom_60": 0.0,
        "mom_252": 0.0, "beta_120": 1.0, "resid_mom_20": 0.0, "resid_mom_60": 0.0,
        "rel_sec_60": 0.0, "rel_mkt_252": 0.0, "adv20": 100_000_000, "adj_event": 0,
    }
    for k, v in defaults.items():
        if k not in df.columns:
            df[k] = v
    for raw, adj in [("Raw Open", "adj_open"), ("Raw High", "adj_high"), ("Raw Low", "adj_low"), ("Raw Close", "adj_close")]:
        if df[raw].isna().all() and not df[adj].isna().all():
            df[raw] = df[adj]
        if df[adj].isna().all() and not df[raw].isna().all():
            df[adj] = df[raw]
    for raw, alias in [("Raw Open", "Open"), ("Raw High", "High"), ("Raw Low", "Low"), ("Raw Close", "Close")]:
        if df[alias].isna().all():
            df[alias] = df[raw]
    return df.sort_values(["symbol", "date"]).reset_index(drop=True)


def prep_from_panel(panel, score_col="score"):
    panel = panel.copy()
    if score_col not in panel.columns:
        panel[score_col] = 0.0
    M = prepare_matrices(panel)
    M[score_col] = panel.pivot(index="date", columns="symbol", values=score_col).reindex(index=M["calendar"], columns=M["symbols"])
    for col in ["adv20_rs_m","vol_20","vol_z_20","bar_no","Volume","Gap Sessions","eligible","extreme_move","entry_unbuyable","Raw Close","Raw Open","adj_open","adj_close","adj_high","adj_low","sector"]:
        if col not in M or (hasattr(M[col], "isna") and M[col].isna().all().all()):
            if col in panel.columns:
                M[col] = panel.pivot(index="date", columns="symbol", values=col).reindex(index=M["calendar"], columns=M["symbols"])
    for c in ("eligible", "extreme_move", "entry_unbuyable"):
        if c in M:
            M[c] = M[c].fillna(False).astype(bool)
    M["close_ffill"] = M["adj_close"].ffill()
    M["prev_close"] = M["adj_close"].shift(1)
    M["rawpx_ffill"] = M["Raw Close"].ffill()
    return M, panel


def base_cfg(**kw):
    defaults = dict(
        id="t", mode="continuous", entry_n=1, exit_rank=10, max_positions=1,
        rebalance="daily", weighting="equal", price_floor=0.0, min_adv_m=0.0, min_bars=0,
        half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, score_col="score", cgt_rate=0.15,
        allow_substitution=False, execution_delay=1, max_adv_participation=1.0,
    )
    defaults.update(kw)
    return PortfolioConfig(**defaults)


def test_1_cross_sectional_ranks_within_eligible():
    dates = ["2024-01-01", "2024-01-02", "2024-01-03"]
    rows = []
    for d in dates:
        rows += [
            {"date": d, "symbol": "AAA", "adj_open": 100, "adj_close": 100, "adj_high": 101, "adj_low": 99, "score": 0.8, "eligible": True},
            {"date": d, "symbol": "BBB", "adj_open": 100, "adj_close": 100, "adj_high": 101, "adj_low": 99, "score": 0.2, "eligible": True},
            {"date": d, "symbol": "CCC", "adj_open": 100, "adj_close": 100, "adj_high": 101, "adj_low": 99, "score": 999.0, "eligible": False},
        ]
    M, _ = prep_from_panel(make_panel(rows), score_col="score")
    bt = Backtester(M, base_cfg(entry_n=1, exit_rank=1, max_positions=1))
    day0 = bt.cal[0]
    assert float(bt.rank.loc[day0, "AAA"]) == 1.0
    assert float(bt.rank.loc[day0, "BBB"]) == 2.0
    assert not (bool(bt.select_ok.loc[day0, "CCC"]) and float(bt.rank.loc[day0, "CCC"]) == 1.0)


def test_2_cumulative_return_5pct_with_costs_and_taxes_disabled():
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    rows = []
    closes = [100, 105, 105, 105]
    opens = [100, 100, 105, 105]
    for d, o, c in zip(dates, opens, closes):
        rows.append({"date": d, "symbol": "AAA", "adj_open": o, "adj_close": c, "adj_high": max(o, c), "adj_low": min(o, c),
                     "Raw Open": o, "Raw Close": c, "Raw High": max(o, c), "Raw Low": min(o, c), "score": 1.0, "eligible": True,
                     "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000})
    M, _ = prep_from_panel(make_panel(rows), score_col="score")
    cfg = base_cfg(entry_n=1, exit_rank=99, max_positions=1, half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, cgt_rate=0.0)
    res = Backtester(M, cfg).run()
    eq = res["equity"]
    assert np.isclose(float(eq["equity"].iloc[-1]), 1.05, atol=1e-9)
    assert np.isclose(float(eq["equity"].iloc[-1] / 1.0 - 1.0), 0.05, atol=1e-9)


def test_3_open_10pct_above_prev_close_rejected_by_7_5pct_lock():
    dates = ["2024-01-01", "2024-01-02", "2024-01-03"]
    rows = []
    rows.append({"date": dates[0], "symbol": "AAA", "adj_open": 100, "adj_close": 100, "adj_high": 101, "adj_low": 99,
                 "Raw Open": 100, "Raw Close": 100, "Raw High": 101, "Raw Low": 99, "score": 1.0})
    rows.append({"date": dates[1], "symbol": "AAA", "adj_open": 110, "adj_close": 110, "adj_high": 111, "adj_low": 109,
                 "Raw Open": 110, "Raw Close": 110, "Raw High": 111, "Raw Low": 109, "score": 0.0})
    rows.append({"date": dates[2], "symbol": "AAA", "adj_open": 110, "adj_close": 110, "adj_high": 111, "adj_low": 109,
                 "Raw Open": 110, "Raw Close": 110, "Raw High": 111, "Raw Low": 109, "score": 0.0})
    M, _ = prep_from_panel(make_panel(rows), score_col="score")
    cfg = base_cfg(entry_n=1, exit_rank=99, max_positions=1, half_spread_bps=0.0, costs_enabled=False, cgt_rate=0.0)
    res = Backtester(M, cfg).run()
    trades = res["trades"]
    assert trades.empty or len(trades) == 0
    rej = res["rejected"]
    assert not rej.empty
    assert (rej["reason"] == "locked_or_stale").any()
    locked = rej[(rej["reason"] == "locked_or_stale") & (pd.to_datetime(rej["date"]) == pd.Timestamp("2024-01-02"))]
    assert len(locked) >= 1
    assert np.isclose(float(res["equity"]["equity"].iloc[-1]), 1.0, atol=1e-9)


def test_4_realized_gain_5pct_with_15pct_cgt_zero_costs_gives_4_25pct():
    # Buy at 100, sell at 105 => 5% gross gain. 15% CGT, zero costs => 4.25% net.
    # Use fixed-horizon to force a realized exit deterministically.
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    rows = []
    specs = [("2024-01-01", 100, 100, 1.0), ("2024-01-02", 100, 100, 1.0), ("2024-01-03", 105, 105, 1.0), ("2024-01-04", 105, 105, 1.0)]
    for d, o, c, score in specs:
        rows.append({"date": d, "symbol": "AAA", "adj_open": o, "adj_close": c, "adj_high": max(o, c), "adj_low": min(o, c),
                     "Raw Open": o, "Raw Close": c, "Raw High": max(o, c), "Raw Low": min(o, c), "score": score, "eligible": True,
                     "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000})
    M, _ = prep_from_panel(make_panel(rows), score_col="score")
    cfg = base_cfg(mode="fixed", entry_n=1, max_positions=1, holding_period=1, rebalance="daily",
                   half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, cgt_rate=0.15)
    res = Backtester(M, cfg).run()
    trades = res["trades"]
    assert len(trades) >= 1
    pnl = float(trades.iloc[0]["pnl_before_tax"])
    tax = float(trades.iloc[0]["tax"])
    entry_notional = float(trades.iloc[0]["entry_notional"])
    gross_ret = pnl / entry_notional
    net_ret = (pnl - tax) / entry_notional
    assert np.isclose(gross_ret, 0.05, atol=1e-6)
    assert np.isclose(tax / entry_notional, 0.0075, atol=1e-6)
    assert np.isclose(net_ret, 0.0425, atol=1e-6)


def test_5_two_realized_gains_of_100_total_tax_30():
    # Two realized gains of 100 each in same year => total tax 30 at 15% net-gain model.
    # Use fixed-horizon exits so both positions are realized deterministically.
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    rows = []
    for d, o, c, score in [("2024-01-01", 1.0, 1.0, 1.0), ("2024-01-02", 1.0, 1.0, 1.0), ("2024-01-03", 201.0, 201.0, 1.0), ("2024-01-04", 201.0, 201.0, 1.0)]:
        for sym in ["AAA", "BBB"]:
            rows.append({"date": d, "symbol": sym, "adj_open": o, "adj_close": c, "adj_high": max(o, c), "adj_low": min(o, c),
                         "Raw Open": o, "Raw Close": c, "Raw High": max(o, c), "Raw Low": min(o, c), "score": score, "eligible": True,
                         "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000})
    M, _ = prep_from_panel(make_panel(rows), score_col="score")
    cfg = base_cfg(mode="fixed", entry_n=2, max_positions=2, holding_period=1, rebalance="daily",
                   half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, cgt_rate=0.15)
    res = Backtester(M, cfg).run()
    trades = res["trades"]
    assert len(trades) == 2
    gains = sorted(trades["pnl_before_tax"].astype(float).tolist())
    assert np.isclose(gains[0], 100.0, atol=1e-6)
    assert np.isclose(gains[1], 100.0, atol=1e-6)
    total_tax = float(trades["tax"].astype(float).sum())
    assert np.isclose(total_tax, 30.0, atol=1e-6)


def test_6_position_weights_plus_cash_equal_one_every_session():
    dates = pd.date_range("2024-01-01", periods=10, freq="B")
    syms = ["AAA", "BBB", "CCC", "DDD"]
    rows = []
    for i, d in enumerate(dates):
        for j, sym in enumerate(syms):
            px = 100 + i + j
            rows.append({"date": d.strftime("%Y-%m-%d"), "symbol": sym, "adj_open": px, "adj_close": px, "adj_high": px + 1, "adj_low": px - 1,
                         "Raw Open": px, "Raw Close": px, "Raw High": px + 1, "Raw Low": px - 1, "score": 1.0 - j * 0.1, "eligible": True,
                         "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000, "vol_20": 0.1})
    M, _ = prep_from_panel(make_panel(rows), score_col="score")
    cfg = base_cfg(entry_n=3, exit_rank=5, max_positions=3, half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, cgt_rate=0.0)
    res = Backtester(M, cfg).run()
    pos = res["positions"]
    eq = res["equity"]
    for dt, day_pos in pos.groupby("date"):
        ts = pd.Timestamp(dt)
        if ts not in eq.index:
            continue
        nav = float(eq.loc[ts, "equity"])
        if nav <= 0:
            continue
        w_sum = float(day_pos["weight"].astype(float).sum())
        cash = float(eq.loc[ts, "cash"])
        assert np.isclose(w_sum + cash / nav, 1.0, atol=1e-6), (dt, w_sum, cash / nav, nav)


def test_7_benchmark_overnight_then_intraday_compounds_to_10_25pct():
    # Establish an existing holding before the gap day:
    # day1 close forms target, day2 executes at open (flat) so holding exists,
    # day3 holds existing position through overnight gap (+5%) then intraday (+5%) = 10.25%.
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    rows = [
        {"date": dates[0], "symbol": "AAA", "adj_open": 100.0, "adj_close": 100.0, "adj_high": 101, "adj_low": 99,
         "Raw Open": 100.0, "Raw Close": 100.0, "Raw High": 101, "Raw Low": 99, "eligible": True, "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000, "vol_20": 0.1},
        {"date": dates[1], "symbol": "AAA", "adj_open": 100.0, "adj_close": 100.0, "adj_high": 101, "adj_low": 99,
         "Raw Open": 100.0, "Raw Close": 100.0, "Raw High": 101, "Raw Low": 99, "eligible": True, "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000, "vol_20": 0.1},
        {"date": dates[2], "symbol": "AAA", "adj_open": 105.0, "adj_close": 110.25, "adj_high": 111, "adj_low": 104,
         "Raw Open": 105.0, "Raw Close": 110.25, "Raw High": 111, "Raw Low": 104, "eligible": True, "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000, "vol_20": 0.1},
        {"date": dates[3], "symbol": "AAA", "adj_open": 110.25, "adj_close": 110.25, "adj_high": 111, "adj_low": 109,
         "Raw Open": 110.25, "Raw Close": 110.25, "Raw High": 111, "Raw Low": 109, "eligible": True, "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000, "vol_20": 0.1},
    ]
    panel = make_panel(rows)
    M, _ = prep_from_panel(panel, score_col="score")
    bm = build_benchmarks(M, half_spread_bps=0.0, min_price=0.0, min_adv_m=0.0, min_bars=0, costs_enabled=False)
    day3 = pd.Timestamp("2024-01-03")
    ew_ret = float(bm["ew"]["gross"].loc[day3])
    assert np.isclose(ew_ret, 0.1025, atol=1e-9)


def test_8_build_factors_executes_on_synthetic_panel():
    dates = pd.date_range("2024-01-01", periods=5, freq="B")
    syms = ["AAA", "BBB", "CCC", "DDD"]
    rows = []
    for i, d in enumerate(dates):
        for j, sym in enumerate(syms):
            px = 100 + i * 2 + j
            rows.append({"date": d.strftime("%Y-%m-%d"), "symbol": sym, "sector": "S1" if j < 2 else "S2",
                         "adj_open": px, "adj_close": px + 1, "adj_high": px + 2, "adj_low": px - 1,
                         "Raw Open": px, "Raw Close": px + 1, "Raw High": px + 2, "Raw Low": px - 1,
                         "eligible": True, "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000,
                         "vol_20": 0.1, "log_value": 20.0, "ret_252": 0.1 * (j + 1), "donch_close_252": 0.2 * (j + 1),
                         "dist_hi_close_252": -0.01 * (j + 1), "resid_mom_252": 0.01 * (j + 1), "wick_tail_10": 0.01, "dist_ma_200": 0.05})
    panel = make_panel(rows)
    panel = add_features(panel)
    M, _ = prep_from_panel(panel, score_col="score")
    bm = build_benchmarks(M, half_spread_bps=0.0, min_price=0.0, min_adv_m=0.0, min_bars=0, costs_enabled=False)
    factors = build_factors(M, panel, bm, half_spread_bps=0.0)
    assert isinstance(factors, pd.DataFrame)
    assert len(factors) == len(M["calendar"]) - 1


def test_9_changing_future_prices_and_scores_does_not_change_earlier_decisions():
    dates = pd.date_range("2024-01-01", periods=8, freq="B")
    syms = ["AAA", "BBB"]
    def make_rows(future_bump=0.0, future_score_flip=False):
        rows = []
        for i, d in enumerate(dates):
            for j, sym in enumerate(syms):
                px = 100 + i
                score = 1.0 - j * 0.2
                is_future = i >= 6
                if is_future:
                    px = px + future_bump
                    if future_score_flip:
                        score = 1.0 - (1 - j) * 0.2
                rows.append({"date": d.strftime("%Y-%m-%d"), "symbol": sym, "adj_open": px, "adj_close": px, "adj_high": px + 1, "adj_low": px - 1,
                             "Raw Open": px, "Raw Close": px, "Raw High": px + 1, "Raw Low": px - 1, "score": score, "eligible": True,
                             "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000, "vol_20": 0.1})
        return rows
    M1, _ = prep_from_panel(make_panel(make_rows(0.0, False)), score_col="score")
    M2, _ = prep_from_panel(make_panel(make_rows(500.0, True)), score_col="score")
    cfg = base_cfg(entry_n=1, exit_rank=2, max_positions=1, half_spread_bps=0.0, costs_enabled=False, cgt_rate=0.0)
    res1 = Backtester(M1, cfg).run()
    res2 = Backtester(M2, cfg).run()
    cutoff = pd.Timestamp(dates[5])
    eq1 = res1["equity"].loc[:cutoff]
    eq2 = res2["equity"].loc[:cutoff]
    pd.testing.assert_frame_equal(eq1, eq2, check_exact=False, rtol=0, atol=1e-12)
    tr1 = res1["trades"]
    tr2 = res2["trades"]
    if not tr1.empty:
        tr1 = tr1[pd.to_datetime(tr1["exit_date"]) <= cutoff]
    if not tr2.empty:
        tr2 = tr2[pd.to_datetime(tr2["exit_date"]) <= cutoff]
    pd.testing.assert_frame_equal(tr1.reset_index(drop=True), tr2.reset_index(drop=True), check_exact=False, rtol=0, atol=1e-12)
    pos1 = res1["positions"]
    pos2 = res2["positions"]
    if not pos1.empty:
        pos1 = pos1[pd.to_datetime(pos1["date"]) <= cutoff]
    if not pos2.empty:
        pos2 = pos2[pd.to_datetime(pos2["date"]) <= cutoff]
    pd.testing.assert_frame_equal(pos1.reset_index(drop=True), pos2.reset_index(drop=True), check_exact=False, rtol=0, atol=1e-12)


def test_10_compounded_daily_returns_reconcile_with_ending_nav():
    dates = pd.date_range("2024-01-01", periods=12, freq="B")
    syms = ["AAA", "BBB", "CCC"]
    rows = []
    for i, d in enumerate(dates):
        for j, sym in enumerate(syms):
            px = 100 * (1 + 0.01 * ((i + j) % 3 - 1))
            close = px * (1.002 if (i + j) % 2 == 0 else 0.998)
            rows.append({"date": d.strftime("%Y-%m-%d"), "symbol": sym, "adj_open": px, "adj_close": close,
                         "adj_high": max(px, close) * 1.01, "adj_low": min(px, close) * 0.99,
                         "Raw Open": px, "Raw Close": close, "Raw High": max(px, close) * 1.01, "Raw Low": min(px, close) * 0.99,
                         "score": float((j - i) % 5), "eligible": True, "bar_no": 999, "adv20_rs_m": 100.0, "Volume": 1_000_000, "vol_20": 0.1})
    M, _ = prep_from_panel(make_panel(rows), score_col="score")
    cfg = base_cfg(entry_n=2, exit_rank=3, max_positions=2, half_spread_bps=0.0, impact_bps=0.0, costs_enabled=False, cgt_rate=0.0)
    res = Backtester(M, cfg).run()
    eq = res["equity"]
    assert not eq.empty
    start_nav = 1.0
    end_nav = float(eq["equity"].iloc[-1])
    compounded = float((1.0 + eq["ret"].astype(float)).prod())
    assert np.isclose(compounded * start_nav, end_nav, atol=1e-12)
