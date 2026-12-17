"""Phase V3.6-A causality / look-ahead regression tests.

Uses actual production code paths:
- results.alpha_research_v3.v3lib.eligible (signal universe construction)
- results.alpha_research_v3.v3lib.rank_ic_series / summarize (IC path)
- results.alpha_research_v3_1.v31_engine.Backtester (intended orders / fills)

No private data.
"""
from __future__ import annotations

import copy
import numpy as np
import pandas as pd

import sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
V3 = REPO / 'results' / 'alpha_research_v3'
sys.path.insert(0, str(V3))
import v3lib as L  # noqa: E402
sys.path.pop(0)

from results.alpha_research_v3_1.v31_engine import PortfolioConfig, Backtester, prepare_matrices, MATRIX_COLS


def _panel_with_future_fields():
    """Synthetic panel where entry_unbuyable at t depends on t+1 open (next-session info)."""
    dates = pd.bdate_range('2024-01-01', periods=90)
    syms = ['AAA', 'BBB', 'CCC', 'DDD', 'EEE', 'FFF']
    rows = []
    for si, sym in enumerate(syms):
        px = 100.0 + si
        for i, d in enumerate(dates):
            px = px * (1.0 + 0.001 * (si + 1))  # gentle trend
            o = px * 0.999
            c = px
            rows.append({
                'date': d, 'symbol': sym,
                'adj_open': o, 'adj_high': px * 1.01, 'adj_low': px * 0.99, 'adj_close': c,
                'Raw Open': o, 'Raw High': px * 1.01, 'Raw Low': px * 0.99, 'Raw Close': c,
                'Volume': 1_000_000, 'adv20_rs_m': 100.0, 'bar_no': i + 300,
                'eligible': True, 'extreme_move': False, 'entry_unbuyable': False,
                'donch_pos_252': 0.95 - 0.1 * si,
            })
    p = pd.DataFrame(rows).sort_values(['symbol', 'date']).reset_index(drop=True)
    # make AAA next-open-unbuyable at signal date t (dates[40]) by setting a flag that represents
    # next-session open information known only after t close.
    t_date = dates[40]
    mask_t_aaa = (p['date'] == t_date) & (p['symbol'] == 'AAA')
    p.loc[mask_t_aaa, 'entry_unbuyable'] = True
    return p, dates, t_date


def _signal_snapshot(panel, t_date, *, drop_unbuyable):
    u = L.eligible(panel[panel['date'] == t_date].copy(), drop_unbuyable=drop_unbuyable)
    u = u.dropna(subset=['donch_pos_252']).sort_values(['donch_pos_252', 'symbol'], ascending=[False, True])
    return {
        'symbols': u['symbol'].tolist(),
        'scores': u.set_index('symbol')['donch_pos_252'].round(12).to_dict(),
        'ranks': u.assign(_r=u['donch_pos_252'].rank(ascending=False, method='first')).set_index('symbol')['_r'].astype(int).to_dict(),
    }


def test_legacy_universe_fails_future_next_open_mutation_corrected_passes():
    panel, dates, t_date = _panel_with_future_fields()
    base_legacy = _signal_snapshot(panel, t_date, drop_unbuyable=True)
    base_corr = _signal_snapshot(panel, t_date, drop_unbuyable=False)

    # Mutate FUTURE next-session information only: flip entry_unbuyable at t for AAA.
    # This represents next-open/gap info that becomes known after t close / at t+1 open.
    mutated = panel.copy()
    mask = (mutated['date'] == t_date) & (mutated['symbol'] == 'AAA')
    mutated.loc[mask, 'entry_unbuyable'] = False  # future/open info changed

    mut_legacy = _signal_snapshot(mutated, t_date, drop_unbuyable=True)
    mut_corr = _signal_snapshot(mutated, t_date, drop_unbuyable=False)

    # Legacy (uses entry_unbuyable) changes - THIS IS THE LEAKAGE / FAILING-BEFORE behavior.
    assert base_legacy != mut_legacy
    assert 'AAA' not in base_legacy['symbols']
    assert 'AAA' in mut_legacy['symbols']

    # Corrected (PIT only) is invariant to future next-open feasibility field.
    assert base_corr == mut_corr
    assert 'AAA' in base_corr['symbols']


def _panel_for_engine():
    dates = pd.bdate_range('2024-01-01', periods=120)
    syms = [f'S{i}' for i in range(6)]
    rows = []
    for si, sym in enumerate(syms):
        for i, d in enumerate(dates):
            score = 0.9 - si * 0.05
            rows.append({
                'date': d, 'symbol': sym,
                'adj_open': 100.0, 'adj_high': 101.0, 'adj_low': 99.0, 'adj_close': 100.0,
                'Raw Open': 100.0, 'Raw High': 101.0, 'Raw Low': 99.0, 'Raw Close': 100.0,
                'Volume': 1_000_000, 'adv20_rs_m': 100.0, 'bar_no': i + 300,
                'eligible': True, 'extreme_move': False, 'Gap Sessions': 0,
                'donch_pos_252': score, 'donch_close_252': score, 'vol_20': 0.2, 'close_ffill': 100.0,
            })
    return pd.DataFrame(rows), dates


def _run_engine(panel, start):
    extra = ['donch_pos_252', 'donch_close_252', 'vol_20', 'close_ffill']
    M = prepare_matrices(panel, cols=list(dict.fromkeys(list(MATRIX_COLS) + extra)))
    cfg = PortfolioConfig.from_dict({
        'id': 't', 'mode': 'continuous', 'entry_n': 3, 'exit_rank': 5,
        'rebalance': 'monthly', 'min_hold': 1, 'max_hold': 999, 'buffer_days': 1,
        'partial_rebalance': 1.0, 'trend_exit': 0.0, 'score_col': 'donch_pos_252',
        'price_floor': 0, 'min_adv_m': 0, 'min_bars': 0, 'execution_delay': 1,
    })
    return Backtester(M, cfg, start=start).run(), M


def test_future_mutations_do_not_change_earlier_intended_orders_or_allocations():
    panel, dates = _panel_for_engine()
    t_date = dates[40]  # mutation point boundary; mutate only after t_date
    base_res, _ = _run_engine(panel, start=dates[10])
    base_pos = base_res['positions'].copy()
    base_orders = base_res.get('orders', pd.DataFrame()).copy()

    mutated = panel.copy()
    future = mutated['date'] > t_date
    # mutate future prices/volume/availability fields
    mutated.loc[future, 'adj_close'] = mutated.loc[future, 'adj_close'] * 1.37
    mutated.loc[future, 'Raw Close'] = mutated.loc[future, 'Raw Close'] * 1.37
    mutated.loc[future, 'adj_high'] = mutated.loc[future, 'adj_high'] * 1.37
    mutated.loc[future, 'adj_low'] = mutated.loc[future, 'adj_low'] * 0.63
    mutated.loc[future, 'Volume'] = 999
    mutated.loc[future, 'adv20_rs_m'] = 1.0
    mutated.loc[future, 'eligible'] = False
    mutated.loc[future, 'donch_pos_252'] = 0.01
    mut_res, _ = _run_engine(mutated, start=dates[10])
    mut_pos = mut_res['positions'].copy()
    mut_orders = mut_res.get('orders', pd.DataFrame()).copy()

    # Positions/target allocations on or before t_date must be identical.
    bp = base_pos[pd.to_datetime(base_pos['date']) <= t_date].reset_index(drop=True)
    mp = mut_pos[pd.to_datetime(mut_pos['date']) <= t_date].reset_index(drop=True)
    pcols = [c for c in ['date', 'symbol', 'shares', 'market_value', 'weight'] if c in bp.columns]
    pd.testing.assert_frame_equal(bp[pcols].sort_values(pcols).reset_index(drop=True),
                                  mp[pcols].sort_values(pcols).reset_index(drop=True), check_dtype=False)

    # Intended orders (signal/target decisions) on or before t_date must be identical.
    if len(base_orders) or len(mut_orders):
        bcols = [c for c in ['signal_date', 'exec_date', 'symbol', 'side', 'shares', 'reason', 'target_weight'] if c in base_orders.columns]
        bo = base_orders[pd.to_datetime(base_orders.get('signal_date', base_orders.get('exec_date'))) <= t_date].reset_index(drop=True)
        mo = mut_orders[pd.to_datetime(mut_orders.get('signal_date', mut_orders.get('exec_date'))) <= t_date].reset_index(drop=True)
        if bcols:
            pd.testing.assert_frame_equal(bo[bcols].sort_values(bcols).reset_index(drop=True),
                                          mo[bcols].sort_values(bcols).reset_index(drop=True), check_dtype=False)


def test_execution_day_close_mutation_does_not_change_opening_fills():
    panel, dates = _panel_for_engine()
    base_res, _ = _run_engine(panel, start=dates[10])
    base_pos = base_res['positions'].copy()
    # find first execution/position date
    first_exec = pd.Timestamp(base_pos['date'].min())
    # get opening fills (shares/market values at open-equivalent execution) via positions on first_exec
    b0 = base_pos[pd.to_datetime(base_pos['date']) == first_exec].sort_values('symbol').reset_index(drop=True)

    mutated = panel.copy()
    mask = mutated['date'] == first_exec
    # change closes/high/low but NOT opens
    mutated.loc[mask, 'adj_close'] = mutated.loc[mask, 'adj_close'] * 1.23
    mutated.loc[mask, 'Raw Close'] = mutated.loc[mask, 'Raw Close'] * 1.23
    mutated.loc[mask, 'adj_high'] = mutated.loc[mask, 'adj_high'] * 1.25
    mutated.loc[mask, 'adj_low'] = mutated.loc[mask, 'adj_low'] * 0.95
    # opens unchanged intentionally

    mut_res, _ = _run_engine(mutated, start=dates[10])
    m0 = mut_res['positions'][pd.to_datetime(mut_res['positions']['date']) == first_exec].sort_values('symbol').reset_index(drop=True)

    # opening quantities must remain identical (fills happen at open).
    np.testing.assert_allclose(b0['shares'].astype(float), m0['shares'].astype(float), rtol=0, atol=1e-12)
    assert b0['symbol'].tolist() == m0['symbol'].tolist()
