"""V3.6-B regression test: Independent Donchian reconstruction from source OHLC.

Must not import production signal/indicator functions; must reconstruct
from adj_high/adj_low/adj_close using trailing 252-session window.
"""
from __future__ import annotations

import numpy as np, pandas as pd

import sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
# panel is at repo root .private_v351_tmp/v31_research_rebuilt.parquet
PANEL_PATH = REPO / '.private_v351_tmp' / 'v31_research_rebuilt.parquet'

sys.path.insert(0, str(REPO / '..' / '..'))
from results.alpha_research_v3_6.run_phase_a1_independent_verify import (
    independent_donch_pos_252,
)


def _load_panel():
    panel = pd.read_parquet(str(PANEL_PATH),
        columns=['date', 'symbol', 'adj_high', 'adj_low', 'adj_close',
                 'donch_pos_252'])
    panel['date'] = pd.to_datetime(panel['date'])
    return panel.sort_values(['symbol', 'date']).reset_index(drop=True)


def test_independent_donch_pos_252_produces_valid():
    """Independent Donchian from source prices should produce values in [0,1],
    with NaN for symbols/dates having fewer than 252 prior observations."""
    panel = _load_panel()

    # reconstruct independently (does NOT use donch_pos_252 column)
    ind = independent_donch_pos_252(panel)

    # verify output column exists
    assert 'donch_pos_252_ind' in ind.columns

    # values should be in [0,1] when not NaN
    valid = ind['donch_pos_252_ind'][~np.isnan(ind['donch_pos_252_ind'])]
    assert len(valid) > 0, 'Independent Donchian should produce some valid values'
    assert all((valid >= 0) & (valid <= 1)), 'Donchian values out of [0,1] range'

    # NaN should occur for rows with fewer than 252 prior obs (expected)
    nan_count = np.isnan(ind['donch_pos_252_ind']).sum()
    assert nan_count > 0, 'Independent Donchian should produce NaN for insufficient window'


def test_independent_donch_pos_252_no_panel_column_usage():
    """The independent function must NOT read donch_pos_252 from the panel;
    it must only use adj_high, adj_low, adj_close."""
    panel = _load_panel()

    # create a panel without donch_pos_252 column
    panel_no_donch = panel[['date', 'symbol', 'adj_high', 'adj_low', 'adj_close']].copy()
    ind = independent_donch_pos_252(panel_no_donch)
    assert 'donch_pos_252_ind' in ind.columns
    valid = ind['donch_pos_252_ind'][~np.isnan(ind['donch_pos_252_ind'])]
    assert len(valid) > 0, 'Independent Donchian produced no valid values'
    assert all((valid >= 0) & (valid <= 1)), 'Donchian values out of [0,1] range'
