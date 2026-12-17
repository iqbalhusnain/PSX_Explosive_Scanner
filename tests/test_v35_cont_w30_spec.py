"""Deterministic tests for CONT_W30_X60_MONTHLY research-config vs paper-protocol spec mapping.

These tests prove the two frozen specs produce different intended order decisions on the
same inputs, and pin the engine semantics that were ambiguous in text.

No private PSX data. Uses synthetic panel/matrices only.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from results.alpha_research_v3_1.v31_engine import PortfolioConfig, Backtester, prepare_matrices
from results.alpha_research_v3_5.run_historical_reconciliation import cfg_for_candidate
from tests.reference_shares_cash import run_reference_strategy


ROOT = Path(__file__).resolve().parents[1]


def _load_cont_w30():
    cand = json.loads((ROOT / 'results/alpha_research_v3/configs/frozen_candidates.json').read_text())
    c = [x for x in cand['candidates'] if x['id'] == 'CONT_W30_X60_MONTHLY'][0]
    return c


def test_frozen_json_vs_paper_protocol_mapping_is_explicit():
    c = _load_cont_w30()
    research = cfg_for_candidate(c)
    rc = PortfolioConfig.from_dict(research)
    # Research config as frozen/mapped by reconciler (v31 field names).
    assert rc.partial_rebalance == 1.0
    assert rc.trend_exit == 0.0          # frozen trend_exit_donch=0.0 => disabled (<0 impossible on 0..1 score)
    assert rc.entry_n == 30 and rc.exit_rank == 60
    assert rc.rebalance == 'monthly'
    assert rc.min_hold == 20 and rc.max_hold == 999 and rc.buffer_days == 3
    assert rc.score_col == 'donch_pos_252'

    # Paper protocol text states: "max half book replaced per review" and
    # "trend_exit: donch_pos_252 < 0.25" (paper_trading.json / PAPER_TRADING_PROTOCOL.md).
    paper = dict(research)
    paper['partial_rebalance'] = 0.5
    paper['trend_exit'] = 0.25
    paper['id'] = 'CONT_W30_X60_MONTHLY__PAPER_PROTOCOL'
    pc = PortfolioConfig.from_dict(paper)
    assert pc.partial_rebalance == 0.5
    assert pc.trend_exit == 0.25
    # All other frozen fields remain identical.
    for k in ['entry_n', 'exit_rank', 'rebalance', 'min_hold', 'max_hold', 'buffer_days', 'score_col', 'weighting', 'mode']:
        assert getattr(rc, k) == getattr(pc, k)


def _panel_for_spec_diff():
    # Construct a case where monthly review has more than half-book new names eligible.
    # 8 symbols, target holds top 4. Initial ranking favors S0-S3; after warmup S4-S7 rise.
    # S1 drops below 0.25 mid-hold (but stays above 0.0) so trend_exit differs.
    dates = pd.bdate_range('2024-01-01', periods=140)
    syms = [f'S{i}' for i in range(8)]
    rows = []
    for si, sym in enumerate(syms):
        px = 100.0
        for i, d in enumerate(dates):
            # keep prices flat to isolate selection/exit logic
            score = 0.90 - si * 0.02  # S0 highest initially
            if i >= 70:               # flip ranking so S4-S7 become top names
                score = 0.90 - ((si + 4) % 8) * 0.02
            # S1 is initially held (rank 2). Force trend exit only under paper threshold.
            if sym == 'S1' and 40 <= i < 55:
                score = 0.10
            rows.append({
                'date': d, 'symbol': sym,
                'adj_open': 100.0, 'adj_high': 101.0, 'adj_low': 99.0, 'adj_close': 100.0,
                'Raw Open': 100.0, 'Raw High': 101.0, 'Raw Low': 99.0, 'Raw Close': 100.0,
                'Volume': 1_000_000, 'adv20_rs_m': 100.0, 'bar_no': i + 300,
                'eligible': True, 'extreme_move': False, 'Gap Sessions': 0,
                'donch_pos_252': score, 'donch_close_252': score, 'vol_20': 0.2, 'close_ffill': 100.0,
            })
    return pd.DataFrame(rows)


def test_specs_produce_different_intended_orders_and_fills():
    panel = _panel_for_spec_diff()
    M = prepare_matrices(panel, cols=list(dict.fromkeys(list(__import__('results.alpha_research_v3_1.v31_engine',fromlist=['MATRIX_COLS']).MATRIX_COLS)+['donch_pos_252','donch_close_252','vol_20','close_ffill'])))
    # Use small entry_n so partial_rebalance is observable: entry_n=4 => cap 2 under 0.5.
    common = dict(mode='continuous', entry_n=4, exit_rank=6, rebalance='monthly', min_hold=1,
                  max_hold=999, buffer_days=1, score_col='donch_pos_252', price_floor=0,
                  min_adv_m=0, min_bars=0, execution_delay=1)
    research = PortfolioConfig.from_dict({**common, 'id': 'R', 'partial_rebalance': 1.0, 'trend_exit': 0.0})
    paper = PortfolioConfig.from_dict({**common, 'id': 'P', 'partial_rebalance': 0.5, 'trend_exit': 0.25})

    rr = Backtester(M, research, start=M['calendar'][10]).run()
    pr = Backtester(M, paper, start=M['calendar'][10]).run()

    # Different decisions must surface as different trade/turnover outcomes.
    r_tr = rr['trades'].copy()
    p_tr = pr['trades'].copy()
    assert len(r_tr) != len(p_tr) or not r_tr[['entry_date', 'exit_date', 'symbol', 'reason']].reset_index(drop=True).equals(
        p_tr[['entry_date', 'exit_date', 'symbol', 'reason']].reset_index(drop=True))
    # Paper trend exit (<0.25) must force S0 exit while research (0.0) does not.
    assert ((p_tr['symbol'] == 'S1') & (p_tr['reason'] == 'trend')).any()
    assert not ((r_tr['symbol'] == 'S1') & (r_tr['reason'] == 'trend')).any()
    # Turnover differs because half-book cap limits replacements.
    assert float(rr['equity']['turnover'].sum()) != float(pr['equity']['turnover'].sum())


def test_partial_rebalance_caps_new_entries_not_mandatory_exits():
    # Ranking flips so held names become worse than new candidates.
    # half-book cap (0.5 of entry_n=4 => 2) should replace fewer names per review than full rebalance.
    panel = _panel_for_spec_diff()
    M = prepare_matrices(panel, cols=list(dict.fromkeys(list(__import__('results.alpha_research_v3_1.v31_engine',fromlist=['MATRIX_COLS']).MATRIX_COLS)+['donch_pos_252','donch_close_252','vol_20','close_ffill'])))
    common = dict(mode='continuous', entry_n=4, exit_rank=4, rebalance='monthly', min_hold=1,
                  max_hold=999, buffer_days=1, score_col='donch_pos_252', price_floor=0,
                  min_adv_m=0, min_bars=0, execution_delay=1, trend_exit=-1.0)
    paper = PortfolioConfig.from_dict({**common, 'id': 'P', 'partial_rebalance': 0.5})
    full = PortfolioConfig.from_dict({**common, 'id': 'R', 'partial_rebalance': 1.0})
    res = Backtester(M, paper, start=M['calendar'][10]).run()
    full_res = Backtester(M, full, start=M['calendar'][10]).run()
    # Cap limits new entries per review -> lower total turnover than full replacement.
    assert float(res['equity']['turnover'].sum()) < float(full_res['equity']['turnover'].sum())
    # Position count still bounded by entry_n.
    pos = res['positions']
    counts = pos.groupby('date')['symbol'].nunique()
    assert counts.max() <= 4


def test_reference_matches_production_for_both_specs():
    panel = _panel_for_spec_diff()
    M = prepare_matrices(panel, cols=list(dict.fromkeys(list(__import__('results.alpha_research_v3_1.v31_engine',fromlist=['MATRIX_COLS']).MATRIX_COLS)+['donch_pos_252','donch_close_252','vol_20','close_ffill'])))
    common = dict(mode='continuous', entry_n=4, exit_rank=6, rebalance='monthly', min_hold=1,
                  max_hold=999, buffer_days=1, score_col='donch_pos_252', price_floor=0,
                  min_adv_m=0, min_bars=0, execution_delay=1, costs_enabled=True, half_spread_bps=10.0,
                  impact_bps=0.0, cgt_rate=0.15, max_adv_participation=0.02, weighting='equal',
                  max_weight=1.0, allow_substitution=False)
    specs = {
        'research': {**common, 'id': 'R', 'partial_rebalance': 1.0, 'trend_exit': 0.0},
        'paper': {**common, 'id': 'P', 'partial_rebalance': 0.5, 'trend_exit': 0.25},
    }
    for name, cfg in specs.items():
        prod = Backtester(M, PortfolioConfig.from_dict(cfg), start=M['calendar'][10]).run()
        ref = run_reference_strategy(M, cfg, start_ts=M['calendar'][10])
        # equity curve must match
        pe = prod['equity'][['equity', 'ret', 'cash', 'n_positions', 'turnover', 'cost', 'tax']].copy()
        re = ref['equity'][['equity', 'ret', 'cash', 'n_positions', 'turnover', 'cost', 'tax']].copy()
        common_idx = pe.index.intersection(re.index)
        assert len(common_idx) > 0
        for col in ['equity', 'ret', 'cash', 'turnover', 'cost', 'tax']:
            diff = (pe.loc[common_idx, col] - re.loc[common_idx, col]).abs().max()
            assert diff <= 1e-10, (name, col, float(diff))
        assert (pe.loc[common_idx, 'n_positions'] == re.loc[common_idx, 'n_positions']).all()
