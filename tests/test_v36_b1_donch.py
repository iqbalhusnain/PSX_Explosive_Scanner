"""V3.6-B regression test: Independent Donchian reconstruction from source OHLC.

Must not import production signal/indicator functions; must reconstruct
from adj_high/adj_low/adj_close using trailing 252-session window.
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
    independent_donch_pos_252,
)


def _make_synthetic_panel() -> pd.DataFrame:
    """Deterministic synthetic OHLC panel with 300+ rows per symbol.

    Includes donch_pos_252 as a decoy column to prove the independent
    reconstruction does not read it.
    """
    rng = np.random.default_rng(42)
    symbols = ["AAA", "BBB", "CCC"]
    rows = []
    for sym_i, sym in enumerate(symbols):
        dates = pd.bdate_range("2020-01-01", periods=320)
        base = 100.0 + sym_i * 20.0
        steps = rng.normal(0.0, 1.0, size=len(dates))
        close = base + np.cumsum(steps)
        close = np.maximum(close, 5.0)
        high = close + rng.uniform(0.1, 2.0, size=len(dates))
        low = close - rng.uniform(0.1, 2.0, size=len(dates))
        low = np.maximum(low, 1.0)
        for d, c, h, l in zip(dates, close, high, low):
            rows.append(
                {
                    "date": d,
                    "symbol": sym,
                    "adj_high": float(h),
                    "adj_low": float(l),
                    "adj_close": float(c),
                    # decoy: present but must not be used by independent_donch_pos_252
                    "donch_pos_252": np.nan,
                }
            )
    panel = pd.DataFrame(rows)
    panel["date"] = pd.to_datetime(panel["date"])
    return panel.sort_values(["symbol", "date"]).reset_index(drop=True)


def test_independent_donch_pos_252_produces_valid():
    """Independent Donchian from source prices should produce values in [0,1],
    with NaN for symbols/dates having fewer than 252 prior observations."""
    panel = _make_synthetic_panel()

    # reconstruct independently (does NOT use donch_pos_252 column)
    ind = independent_donch_pos_252(panel)

    # verify output column exists
    assert "donch_pos_252_ind" in ind.columns

    # values should be in [0,1] when not NaN
    valid = ind["donch_pos_252_ind"][~np.isnan(ind["donch_pos_252_ind"])]
    assert len(valid) > 0, "Independent Donchian should produce some valid values"
    assert all((valid >= 0) & (valid <= 1)), "Donchian values out of [0,1] range"

    # NaN should occur for rows with fewer than 252 prior obs (expected)
    nan_count = np.isnan(ind["donch_pos_252_ind"]).sum()
    assert nan_count > 0, "Independent Donchian should produce NaN for insufficient window"

    # sanity: with 320 rows/symbol and 252-window, each symbol yields 69 valid rows
    assert len(valid) == 3 * (320 - 251)


def test_independent_donch_pos_252_no_panel_column_usage():
    """The independent function must NOT read donch_pos_252 from the panel;
    it must only use adj_high, adj_low, adj_close."""
    panel = _make_synthetic_panel()

    # create a panel without donch_pos_252 column
    panel_no_donch = panel[["date", "symbol", "adj_high", "adj_low", "adj_close"]].copy()
    ind = independent_donch_pos_252(panel_no_donch)
    assert "donch_pos_252_ind" in ind.columns
    valid = ind["donch_pos_252_ind"][~np.isnan(ind["donch_pos_252_ind"])]
    assert len(valid) > 0, "Independent Donchian produced no valid values"
    assert all((valid >= 0) & (valid <= 1)), "Donchian values out of [0,1] range"

    # result must be identical when the decoy column is absent
    ind_with_decoy = independent_donch_pos_252(panel)
    pd.testing.assert_series_equal(
        ind["donch_pos_252_ind"].reset_index(drop=True),
        ind_with_decoy["donch_pos_252_ind"].reset_index(drop=True),
        check_names=False,
    )
