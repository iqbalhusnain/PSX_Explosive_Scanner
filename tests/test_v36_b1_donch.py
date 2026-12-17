"""V3.6-B regression tests: Donchian signal reconstruction and verification.

Portable synthetic fixtures only. No private panel dependency.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from results.alpha_research_v3_6.run_phase_a1_independent_verify import (
    independent_donch_close_252,
    independent_donch_hl_252,
    independent_donch_pos_252,
    verify_signal_frame,
)


def _make_ohlc_fixture(n: int = 320, symbols=("AAA", "BBB", "CCC"), seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for sym_i, sym in enumerate(symbols):
        dates = pd.bdate_range("2020-01-01", periods=n)
        base = 100.0 + sym_i * 20.0
        steps = rng.normal(0.0, 1.0, size=len(dates))
        close = np.maximum(base + np.cumsum(steps), 5.0)
        high = close + rng.uniform(0.1, 2.0, size=len(dates))
        low = np.maximum(close - rng.uniform(0.1, 2.0, size=len(dates)), 1.0)
        for d, c, h, l in zip(dates, close, high, low):
            rows.append({"date": d, "symbol": sym, "adj_high": float(h), "adj_low": float(l), "adj_close": float(c)})
    return pd.DataFrame(rows).sort_values(["symbol", "date"]).reset_index(drop=True)


def test_hand_calculated_hl_and_close_formulas():
    """Explicit hand-calculated example where both formulas produce different results."""
    n = 252
    dates = pd.bdate_range("2020-01-01", periods=n)
    close = np.full(n, 100.0)
    high = np.full(n, 110.0)
    low = np.full(n, 90.0)
    # set close extrema
    close[10] = 80.0   # min close
    close[20] = 120.0  # max close
    close[-1] = 110.0  # current
    # set high/low extrema (must be consistent with OHLC)
    high[30] = 150.0   # max high
    low[40] = 50.0     # min low
    high = np.maximum(high, close)
    low = np.minimum(low, close)
    assert high.max() == 150.0
    assert low.min() == 50.0
    assert close.max() == 120.0
    assert close.min() == 80.0
    assert close[-1] == 110.0

    panel = pd.DataFrame({"date": dates, "symbol": ["TEST"] * n, "adj_high": high, "adj_low": low, "adj_close": close})

    hl = independent_donch_hl_252(panel)
    cc = independent_donch_close_252(panel)
    hl_val = float(hl.loc[hl["symbol"] == "TEST", "donch_hl_252_ind"].iloc[-1])
    cc_val = float(cc.loc[cc["symbol"] == "TEST", "donch_close_252_ind"].iloc[-1])

    assert np.isclose(hl_val, 0.60, atol=1e-12), hl_val
    assert np.isclose(cc_val, 0.75, atol=1e-12), cc_val
    assert abs(hl_val - cc_val) > 0.1


def test_first_valid_window_insufficient_history_constant_zero_range():
    panel = _make_ohlc_fixture(n=320, symbols=("AAA",))
    cc = independent_donch_close_252(panel)
    vals = cc["donch_close_252_ind"].to_numpy()
    assert np.isnan(vals[:251]).all()
    assert np.isfinite(vals[251])

    hl = independent_donch_hl_252(panel)
    vals_hl = hl["donch_hl_252_ind"].to_numpy()
    assert np.isnan(vals_hl[:251]).all()
    assert np.isfinite(vals_hl[251])

    # constant prices -> zero denominator -> NaN
    dates = pd.bdate_range("2020-01-01", periods=260)
    const = pd.DataFrame({"date": dates, "symbol": ["FLAT"] * len(dates), "adj_high": 100.0, "adj_low": 100.0, "adj_close": 100.0})
    cc_const = independent_donch_close_252(const)
    assert np.isnan(cc_const["donch_close_252_ind"].to_numpy()[251:]).all()
    hl_const = independent_donch_hl_252(const)
    assert np.isnan(hl_const["donch_hl_252_ind"].to_numpy()[251:]).all()

    # near-zero denominator (tiny float noise) should not produce inf
    near = const.copy()
    near.loc[near.index[-1], "adj_close"] = 100.0 + 1e-15
    near.loc[near.index[-1], "adj_high"] = 100.0 + 1e-15
    cc_near = independent_donch_close_252(near)
    v = cc_near["donch_close_252_ind"].to_numpy()[-1]
    assert np.isnan(v) or (0.0 <= v <= 1.0)


def test_multiple_symbols_unsorted_and_missing_sessions():
    panel = _make_ohlc_fixture(n=320, symbols=("AAA", "BBB", "CCC"))
    shuffled = panel.sample(frac=1.0, random_state=7).reset_index(drop=True)
    out_sorted = independent_donch_close_252(panel)
    out_shuffled = independent_donch_close_252(shuffled)
    m = out_sorted.merge(out_shuffled, on=["symbol", "date"], suffixes=("_a", "_b"))
    a = m["donch_close_252_ind_a"].to_numpy(dtype=float)
    b = m["donch_close_252_ind_b"].to_numpy(dtype=float)
    both = np.isfinite(a) & np.isfinite(b)
    assert np.allclose(a[both], b[both], atol=1e-12)
    assert np.array_equal(np.isnan(a), np.isnan(b))

    # missing trading sessions (gaps in dates) - should not crash; deterministic
    gapped = panel[~panel["date"].isin(panel["date"].drop_duplicates().sort_values().iloc[50:60])].copy()
    out_gapped = independent_donch_close_252(gapped)
    assert "donch_close_252_ind" in out_gapped.columns
    assert len(out_gapped) == len(gapped)


def test_donch_pos_252_legacy_centered_matches_close_minus_half():
    panel = _make_ohlc_fixture(n=320, symbols=("AAA", "BBB"))
    cc = independent_donch_close_252(panel)
    pos = independent_donch_pos_252(panel)
    m = cc.merge(pos, on=["symbol", "date"])
    cc_v = m["donch_close_252_ind"].to_numpy(dtype=float)
    pos_v = m["donch_pos_252_ind"].to_numpy(dtype=float)
    mask = np.isfinite(cc_v) & np.isfinite(pos_v)
    assert np.allclose(pos_v[mask], cc_v[mask] - 0.5, atol=1e-12)
    assert np.array_equal(np.isnan(cc_v), np.isnan(pos_v))


def test_future_price_mutation_does_not_change_past():
    panel = _make_ohlc_fixture(n=320, symbols=("AAA",))
    base = independent_donch_close_252(panel)
    mutated = panel.copy()
    tail = mutated.index[-10:]
    mutated.loc[tail, "adj_close"] = mutated.loc[tail, "adj_close"] * 10
    mutated.loc[tail, "adj_high"] = mutated.loc[tail, "adj_high"] * 10
    mutated.loc[tail, "adj_low"] = mutated.loc[tail, "adj_low"] * 0.1
    out = independent_donch_close_252(mutated)
    a = base["donch_close_252_ind"].iloc[:-10].to_numpy(dtype=float)
    b = out["donch_close_252_ind"].iloc[:-10].to_numpy(dtype=float)
    mask = np.isfinite(a) & np.isfinite(b)
    assert np.allclose(a[mask], b[mask], atol=1e-12)
    assert np.array_equal(np.isnan(a), np.isnan(b))


def test_tied_ranks_reconciled_by_documented_convention():
    df = pd.DataFrame({
        "date": pd.to_datetime(["2024-01-01"] * 4),
        "symbol": ["A", "B", "C", "D"],
        "signal_ref": [0.5, 0.5, 0.2, 0.9],
        "signal_prod": [0.5, 0.5, 0.2, 0.9],
    })
    res = verify_signal_frame(df, ref_col="signal_ref", prod_col="signal_prod", rank_method="average")
    assert res["overall_pass"] is True
    assert res["signal_rank_max_abs_err"] == 0.0
