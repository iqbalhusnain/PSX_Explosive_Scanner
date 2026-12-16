"""V3.5.1 regression tests for historical reconciliation runner.

Covers the confirmed false-pass case (trade symbol mismatch + missing position row),
independent detection of each discrepancy, CLI clean/failure paths, and benchmark reconciliation.
"""
from __future__ import annotations

import json, os, subprocess, sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from results.alpha_research_v3_5.run_historical_reconciliation import compare, compare_benchmark, build_reference_benchmarks, _bench_to_df
from results.alpha_research_v3_1 import v31_engine as E


def _base_prod_ref():
    prod = {
        'equity': pd.DataFrame({'equity':[1,1.01],'ret':[0,0.01],'cash':[1,0.5],'n_positions':[0,1],'exposure':[0,0.5],'stale_positions':[0,0],'turnover':[0,0.5],'cost':[0,0.0],'tax':[0,0.0],'after_tax_ret':[0,0.01],'after_tax_equity':[1,1.01],'turnover_cum':[0,0.5]}, index=pd.to_datetime(['2024-01-01','2024-01-02'])),
        'trades': pd.DataFrame([{'entry_date':pd.Timestamp('2024-01-02'),'exit_date':pd.Timestamp('2024-01-03'),'signal_date':pd.Timestamp('2024-01-01'),'symbol':'A','side':'EXIT','reason':'horizon','shares':1.0,'entry_px':100.0,'exit_px':101.0,'pnl_before_tax':1.0,'tax':0.0,'pnl_after_tax':1.0}]),
        'rejected': pd.DataFrame(columns=['date','signal_date','symbol','side','reason','price']),
        'positions': pd.DataFrame([{'date':pd.Timestamp('2024-01-02'),'symbol':'A','shares':1.0,'market_value':100.0},{'date':pd.Timestamp('2024-01-02'),'symbol':'B','shares':2.0,'market_value':200.0}]),
    }
    ref = {k: (v.copy() if isinstance(v, pd.DataFrame) else v) for k,v in prod.items()}
    return prod, ref


def test_confirmed_false_pass_trade_symbol_and_missing_position():
    prod, ref = _base_prod_ref()
    ref['trades'] = pd.DataFrame([{'entry_date':pd.Timestamp('2024-01-02'),'exit_date':pd.Timestamp('2024-01-03'),'signal_date':pd.Timestamp('2024-01-01'),'symbol':'B','side':'EXIT','reason':'horizon','shares':1.0,'entry_px':100.0,'exit_px':101.0,'pnl_before_tax':1.0,'tax':0.0,'pnl_after_tax':1.0}])
    ref['positions'] = pd.DataFrame([{'date':pd.Timestamp('2024-01-02'),'symbol':'A','shares':1.0,'market_value':100.0}])
    out = compare(prod, ref)
    assert out['pass'] is False
    assert out['first_mismatch'] is not None
    assert out['first_mismatch']['table'] in ('trades', 'positions')


def test_trade_symbol_mismatch_detected_independently():
    prod, ref = _base_prod_ref()
    ref['trades'].loc[0, 'symbol'] = 'B'
    out = compare(prod, ref)
    assert out['pass'] is False
    assert out['first_mismatch']['table'] == 'trades'


def test_missing_position_row_detected_independently():
    prod, ref = _base_prod_ref()
    ref['positions'] = prod['positions'].iloc[[0]].copy()
    out = compare(prod, ref)
    assert out['pass'] is False
    fm = out['first_mismatch']
    assert fm['table'] == 'positions'
    assert fm.get('reason') in ('missing_in_ref','identity_order_mismatch')


def test_earliest_mismatch_is_chronological():
    prod, ref = _base_prod_ref()
    ref['equity'].loc[pd.Timestamp('2024-01-01'), 'equity'] = 1.0 + 1e-8  # small early
    ref['equity'].loc[pd.Timestamp('2024-01-02'), 'equity'] = 2.0          # larger later
    out = compare(prod, ref)
    assert out['pass'] is False
    fm = out['first_mismatch']
    assert str(pd.Timestamp(fm['date']).date()) == '2024-01-01'
    assert fm['field'] == 'equity'


def test_missing_vs_finite_detected():
    prod, ref = _base_prod_ref()
    ref['equity'].loc[pd.Timestamp('2024-01-02'), 'cash'] = np.nan
    out = compare(prod, ref)
    assert out['pass'] is False
    assert out['first_mismatch']['field'] == 'cash'
    assert out['first_mismatch']['reason'] == 'missing_vs_finite'


def test_duplicate_record_detected():
    prod, ref = _base_prod_ref()
    ref['positions'] = pd.concat([ref['positions'], ref['positions'].iloc[[0]]], ignore_index=True)
    out = compare(prod, ref)
    assert out['pass'] is False
    assert 'duplicate' in str(out['first_mismatch'].get('reason',''))


def _make_synthetic_panel(n_days=340, n_syms=6):
    rng = np.random.default_rng(42)
    dates = pd.bdate_range('2022-01-03', periods=n_days)
    syms = [f'S{i:02d}' for i in range(n_syms)]
    rows = []
    for s_i, sym in enumerate(syms):
        px = 100.0 + s_i * 10
        for t, d in enumerate(dates):
            px = px * (1.0 + rng.normal(0.0005, 0.01))
            o = px * (1.0 + rng.normal(0, 0.002))
            c = px
            h = max(o,c) * 1.002
            l = min(o,c) * 0.998
            vol = 1_000_000 + s_i * 100_000
            gap = 0
            raw_c = c
            raw_o = o
            if sym == 'S01' and 120 <= t <= 125:
                raw_c = np.nan; raw_o=np.nan; o=np.nan; c=np.nan; h=np.nan; l=np.nan; vol=0; gap=t-119
            rows.append({
                'date': d, 'symbol': sym,
                'adj_open': o, 'adj_high': h, 'adj_low': l, 'adj_close': c,
                'Raw Open': raw_o, 'Raw High': h, 'Raw Low': l, 'Raw Close': raw_c,
                'Volume': vol, 'adv20_rs_m': 50.0 + s_i*5, 'bar_no': t+1,
                'eligible': True, 'extreme_move': False, 'Gap Sessions': gap,
                'score': 100 - s_i + ((t // 10) % 5) * (1 if s_i % 2 == 0 else -1),
                'donch_pos_252': min(1.0, max(0.0, 0.4 + s_i*0.06 + ((t//10)%5)*0.05)),
                'donch_close_252': min(1.0, max(0.0, 0.4 + s_i*0.06 + ((t//10)%5)*0.05)),
                'close_ffill': c,
            })
    return pd.DataFrame(rows)


def _write_panel(tmp_path: Path):
    panel = _make_synthetic_panel()
    p = tmp_path / 'panel.parquet'
    panel.to_parquet(p, index=False)
    return p, panel


def _write_small_candidates(tmp_path: Path):
    # Small candidates that will trade on synthetic panel; uses same config keys as frozen schema.
    doc = {
        "frozen_at_utc": "test",
        "candidates": [
            {"id":"FIXED_N2_H10","type":"fixed_cohort","n":2,"h":10,"score_col":"score"},
            {"id":"CONT_N2_X3","type":"continuous","entry_n":2,"exit_rank":3,"rebalance":"weekly","min_hold":1,"max_hold":40,"buffer_days":1,"partial_rebalance":1.0,"trend_exit_donch":-1.0,"max_positions":2,"score_col":"score","vol_sizing":False}
        ]
    }
    p = tmp_path / 'candidates.json'
    p.write_text(json.dumps(doc), encoding='utf-8')
    return p


def _run_cli(panel_path, out_dir, extra_args=None, candidates=None):
    cand = candidates or 'results/alpha_research_v3/configs/frozen_candidates.json'
    cmd = [sys.executable, 'results/alpha_research_v3_5/run_historical_reconciliation.py',
           '--panel', str(panel_path), '--out', str(out_dir),
           '--candidates', str(cand)]
    if extra_args:
        cmd += extra_args
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ROOT) + os.pathsep + env.get('PYTHONPATH','')
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, env=env)


def test_cli_clean_pass_nonempty_trades_and_benchmarks(tmp_path):
    panel_path, _ = _write_panel(tmp_path)
    cand = _write_small_candidates(tmp_path)
    out = tmp_path / 'out'
    r = _run_cli(panel_path, out, candidates=cand)
    assert r.returncode == 0, r.stdout + '\n' + r.stderr
    summary = json.loads((out / 'reconciliation_summary.json').read_text())
    assert summary['status'] == 'PASS'
    assert summary['first_mismatch'] is None
    assert all(row['sessions_compared'] > 0 for row in summary['rows'])
    assert any(row['trades_count_prod'] > 0 for row in summary['rows'])
    names = {b['benchmark'] for b in summary['benchmark_rows']}
    assert names == {'ew', 'advw'}
    assert all(b['pass'] for b in summary['benchmark_rows'])
    assert all(b['sessions_compared'] > 0 for b in summary['benchmark_rows'])
    assert all(row['start_index'] == 250 for row in summary['rows'])


def test_cli_corrupted_trade_symbol_nonzero_and_report(tmp_path):
    panel_path, _ = _write_panel(tmp_path)
    cand = _write_small_candidates(tmp_path)
    harness = tmp_path / 'harness.py'
    harness.write_text(f"""
import json, sys
from pathlib import Path
sys.path.insert(0, {str(ROOT)!r})
import results.alpha_research_v3_5.run_historical_reconciliation as rr
orig = rr.compare
def bad(prod, ref):
    ref = {{k:(v.copy() if hasattr(v,'copy') else v) for k,v in ref.items()}}
    tr = ref.get('trades')
    if tr is not None and len(tr) > 0:
        tr = tr.copy()
        col = 'symbol' if 'symbol' in tr.columns else tr.columns[0]
        tr.iloc[0, tr.columns.get_loc(col)] = 'ZZZZ'
        ref['trades'] = tr
    else:
        # force a visible mismatch if no trades
        eq = ref['equity'].copy(); eq.iloc[0, eq.columns.get_loc('equity')] = float(eq.iloc[0]['equity']) + 1.0; ref['equity']=eq
    return orig(prod, ref)
rr.compare = bad
rr.main(['--panel', {str(panel_path)!r}, '--out', {str(tmp_path/'out_bad_trade')!r}, '--candidates', {str(cand)!r}])
""", encoding='utf-8')
    r2 = subprocess.run([sys.executable, str(harness)], cwd=str(ROOT), capture_output=True, text=True, env={**os.environ,'PYTHONPATH':str(ROOT)+os.pathsep+os.environ.get('PYTHONPATH','')})
    assert r2.returncode != 0, r2.stdout + r2.stderr
    report = json.loads((tmp_path / 'out_bad_trade' / 'reconciliation_summary.json').read_text())
    assert report['status'] in ('MISMATCH','ERROR')
    assert report['first_mismatch'] is not None


def test_cli_corrupted_missing_position_nonzero_and_report(tmp_path):
    panel_path, _ = _write_panel(tmp_path)
    cand = _write_small_candidates(tmp_path)
    harness = tmp_path / 'harness2.py'
    harness.write_text(f"""
import json, sys
from pathlib import Path
sys.path.insert(0, {str(ROOT)!r})
import results.alpha_research_v3_5.run_historical_reconciliation as rr
orig = rr.compare
def bad(prod, ref):
    ref = {{k:(v.copy() if hasattr(v,'copy') else v) for k,v in ref.items()}}
    pos = ref.get('positions')
    if pos is not None and len(pos) > 0:
        ref['positions'] = pos.iloc[:-1].copy()
    else:
        # inject an extra position row to force mismatch
        ref['positions'] = __import__('pandas').DataFrame([{{'date': ref['equity'].index[0], 'symbol':'ZZZ', 'shares':1.0, 'market_value':1.0}}])
    return orig(prod, ref)
rr.compare = bad
rr.main(['--panel', {str(panel_path)!r}, '--out', {str(tmp_path/'out_bad_pos')!r}, '--candidates', {str(cand)!r}])
""", encoding='utf-8')
    r2 = subprocess.run([sys.executable, str(harness)], cwd=str(ROOT), capture_output=True, text=True, env={**os.environ,'PYTHONPATH':str(ROOT)+os.pathsep+os.environ.get('PYTHONPATH','')})
    assert r2.returncode != 0, r2.stdout + r2.stderr
    report = json.loads((tmp_path / 'out_bad_pos' / 'reconciliation_summary.json').read_text())
    assert report['status'] in ('MISMATCH','ERROR')
    assert report['first_mismatch'] is not None
    assert report['first_mismatch']['table'] in ('positions','equity','trades','rejected')


def test_cli_corrupted_benchmark_return_nonzero_and_report(tmp_path):
    panel_path, _ = _write_panel(tmp_path)
    cand = _write_small_candidates(tmp_path)
    harness = tmp_path / 'harness3.py'
    harness.write_text(f"""
import json, sys
from pathlib import Path
sys.path.insert(0, {str(ROOT)!r})
import results.alpha_research_v3_5.run_historical_reconciliation as rr
orig = rr.compare_benchmark
def bad(name, prod_df, ref_df):
    ref_df = rr._bench_to_df(ref_df).copy()
    if len(ref_df) > 5 and 'net' in ref_df.columns:
        ref_df.iloc[5, ref_df.columns.get_loc('net')] = float(ref_df.iloc[5]['net']) + 0.01
    return orig(name, prod_df, ref_df)
rr.compare_benchmark = bad
rr.main(['--panel', {str(panel_path)!r}, '--out', {str(tmp_path/'out_bad_bmk')!r}, '--candidates', {str(cand)!r}])
""", encoding='utf-8')
    r2 = subprocess.run([sys.executable, str(harness)], cwd=str(ROOT), capture_output=True, text=True, env={**os.environ,'PYTHONPATH':str(ROOT)+os.pathsep+os.environ.get('PYTHONPATH','')})
    assert r2.returncode != 0, r2.stdout + r2.stderr
    report = json.loads((tmp_path / 'out_bad_bmk' / 'reconciliation_summary.json').read_text())
    assert report['status'] in ('MISMATCH','ERROR')
    assert report['first_mismatch'] is not None
    assert str(report['first_mismatch'].get('table','')).startswith('benchmark.')


def test_benchmark_reconciliation_synthetic_distinguishable():
    panel = _make_synthetic_panel(n_days=60, n_syms=4)
    M = E.prepare_matrices(panel)
    bmk_prod = E.build_benchmarks(M, half_spread_bps=10.0, min_price=20.0, min_adv_m=25.0, min_bars=1, costs_enabled=True)
    bmk_ref = build_reference_benchmarks(M, half_spread_bps=10.0, min_price=20.0, min_adv_m=25.0, min_bars=1, costs_enabled=True)
    ew = _bench_to_df(bmk_prod['ew'])['net'].to_numpy(float)
    advw = _bench_to_df(bmk_prod['advw'])['net'].to_numpy(float)
    assert np.max(np.abs(ew - advw)) > 1e-9
    for name in ['ew','advw']:
        out = compare_benchmark(name, bmk_prod[name], bmk_ref[name])
        assert out['pass'] is True, out['first_mismatch']
        assert out['sessions_compared'] > 0


def test_reference_benchmarks_match_production_pit_universe():
    panel = _make_synthetic_panel(n_days=60, n_syms=4)
    M = E.prepare_matrices(panel)
    # These filters are part of production PIT universe but were omitted from the
    # independent benchmark universe in the first real-data run.
    M['eligible'].iloc[10, 1] = False
    M['extreme_move'].iloc[11, 2] = True
    M['Volume'].iloc[12, 3] = 0.0
    prod_valid = E.pit_from_matrices(M, min_price=20.0, min_adv_m=25.0, min_bars=1)
    ref = build_reference_benchmarks(M, half_spread_bps=10.0, min_price=20.0,
                                     min_adv_m=25.0, min_bars=1, costs_enabled=True)
    pd.testing.assert_frame_equal(ref['universe'], prod_valid)
    for name in ['ew', 'advw']:
        out = compare_benchmark(name, E.build_benchmarks(
            M, half_spread_bps=10.0, min_price=20.0, min_adv_m=25.0,
            min_bars=1, costs_enabled=True)[name], ref[name])
        assert out['pass'] is True, out['first_mismatch']


def test_cli_missing_input_nonzero_writes_summary(tmp_path):
    out = tmp_path / 'out'
    cmd = [sys.executable, 'results/alpha_research_v3_5/run_historical_reconciliation.py',
           '--panel', str(tmp_path/'missing.parquet'), '--out', str(out),
           '--candidates', 'results/alpha_research_v3/configs/frozen_candidates.json']
    env = os.environ.copy(); env['PYTHONPATH'] = str(ROOT) + os.pathsep + env.get('PYTHONPATH','')
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, env=env)
    assert r.returncode != 0
    summary = json.loads((out / 'reconciliation_summary.json').read_text())
    assert summary['status'] == 'ERROR'
    assert 'missing required input' in str(summary.get('error',''))


def test_signal_t1_executes_at_tplus1_open():
    from tests.test_v34_reconciliation import _mk, _cfg
    # 6 bars so review at i%hold==0 triggers; signal at t executes at t+1 open.
    M = _mk({'A': [(100,100),(101,101),(102,102),(103,103),(104,104),(105,105)]}, scores={'A':[100,100,100,100,100,100]})
    cfg = _cfg(M, entry_n=1, hold=1, rollover='replacement')
    prod = E.Backtester(M, E.PortfolioConfig(**cfg), start=M['calendar'][0]).run()
    tr = prod['trades']
    assert len(tr) >= 1
    # execution delay=1: first review is i=1 (1%1==0), signal taken at calendar[0], fills at calendar[1] open.
    # trade.signal_date is the exit-review signal date for this exit record; entry_date proves execution session.
    assert pd.Timestamp(tr.iloc[0]['entry_date']) == pd.Timestamp(M['calendar'][1])
    assert pd.Timestamp(tr.iloc[0]['entry_date']) > pd.Timestamp(M['calendar'][0])
