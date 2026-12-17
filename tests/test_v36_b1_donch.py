"""V3.6-B regression test: Independent Donchian reconstruction from source OHLC.

Must not import production signal/indicator functions; must reconstruct
from adj_high/adj_low/adj_close using trailing 252-session window.
"""
from __future__ import annotations

import numpy as np, pandas as pd

import sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / '..' / '..'))
from results.alpha_research_v3_6.run_phase_a1_independent_verify import (
    independent_donch_pos_252,
)


def test_independent_donch_pos_252_matches_source():
    """Independent reconstruction from source prices should produce values
    in [0,1] matching the panel's donch_pos_252 when both use the same
    adj_high/adj_low/adj_close."""
    from pathlib import Path
    panel_path = Path('results/alpha_research_v3_6/.private_v351_tmp/v31_research_rebuilt.parquet')
    panel = pd.read_parquet(panel_path,
        columns=['date', 'symbol', 'adj_high', 'adj_low', 'adj_close',
                 'donch_pos_252'])
    panel['date'] = pd.to_datetime(panel['date'])
    panel = panel.sort_values(['symbol', 'date']).reset_index(drop=True)

    # reconstruct independently
    ind = independent_donch_pos_252(panel)

    # merge back and compare
    merged = panel.merge(ind[['symbol', 'date', 'donch_pos_252_ind']],
        on=['symbol', 'date'], how='left')

    # donch_pos_252 from panel is precomputed; our independent version
    # uses the same formula on the same data
    ok = merged['donch_pos_252'].notna() & merged['donch_pos_252_ind'].notna()
    n = int(ok.sum())
    if n > 0:
        max_err = float(abs(merged.loc[ok, 'donch_pos_252'] - merged.loc[ok, 'donch_pos_252_ind']).max())
        # allow small floating differences from rolling implementation
        assert max_err < 1e-4, f'Independent Donchian max error {max_err} exceeds 1e-4'
    else:
        # if no overlap (unlikely), just verify values are in valid range
        ind_valid = ind['donch_pos_252_ind'][~np.isnan(ind['donch_pos_252_ind'])]
        assert len(ind_valid) > 0, 'Independent Donchian produced no valid values'
        assert all((ind_valid >= 0) & (ind_valid <= 1)), 'Donchian values out of [0,1] range'


def test_independent_donch_pos_252_no_panel_column_usage():
    """The independent function must NOT read donch_pos_252 from the panel;
    it must only use adj_high, adj_low, adj_close."""
    from pathlib import Path
    panel_path = Path('results/alpha_research_v3_6/.private_v351_tmp/v31_research_rebuilt.parquet')
    panel = pd.read_parquet(panel_path,
        columns=['date', 'symbol', 'adj_high', 'adj_low', 'adj_close'])
    panel['date'] = pd.to_datetime(panel['date'])
    panel = panel.sort_values(['symbol', 'date']).reset_index(drop=True)

    # the function should not crash and should produce output even if donch_pos_252
    # is not in the input columns (it only uses adj_high/adj_low/adj_close)
    ind = independent_donch_pos_252(panel)
    assert 'donch_pos_252_ind' in ind.columns
    valid = ind['donch_pos_252_ind'][~np.isnan(ind['donch_pos_252_ind'])]
    assert len(valid) > 0, 'Independent Donchian should produce valid values'

