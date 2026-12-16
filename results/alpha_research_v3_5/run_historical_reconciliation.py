"""V3.5 historical reconciliation runner (NOT RUN in this workspace: no private PSX data).

Loads actual local PSX panel/factors parquet (private), runs frozen V3.1/V4 candidate
configs through production v31_engine, and reconciles every session against the
independent shares+cash reference. Emits machine-readable evidence.

No data fetching. No private data embedded.
"""
from __future__ import annotations

import argparse, json, hashlib
from pathlib import Path
import numpy as np
import pandas as pd

from results.alpha_research_v3_1 import v31_engine as E
from tests.reference_shares_cash import run_reference_strategy


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def fingerprint(panel_path: Path, factors_path: Path | None) -> dict:
    cols = ['date', 'symbol', 'Raw Close', 'adj_close', 'adj_open', 'Volume', 'eligible']
    avail = pd.read_parquet(panel_path, columns=None)
    use = [c for c in cols if c in avail.columns]
    p = pd.read_parquet(panel_path, columns=use)
    p['date'] = pd.to_datetime(p['date'])
    out = {
        'panel_path': str(panel_path),
        'panel_sha256': sha256(panel_path),
        'rows': int(len(p)),
        'symbols': int(p['symbol'].nunique()),
        'date_min': str(p['date'].min().date()),
        'date_max': str(p['date'].max().date()),
        'duplicate_symbol_date_keys': int(p.duplicated(['date', 'symbol']).sum()),
        'raw_close_non_null': int(p['Raw Close'].notna().sum()) if 'Raw Close' in p else None,
        'adj_close_non_null': int(p['adj_close'].notna().sum()) if 'adj_close' in p else None,
        'adj_open_non_null': int(p['adj_open'].notna().sum()) if 'adj_open' in p else None,
        'volume_non_null': int(p['Volume'].notna().sum()) if 'Volume' in p else None,
    }
    if factors_path and factors_path.exists():
        f = pd.read_parquet(factors_path)
        out.update({
            'factors_path': str(factors_path),
            'factors_sha256': sha256(factors_path),
            'factor_rows': int(len(f)),
            'factor_cols': list(map(str, f.columns[:30])),
        })
    return out


def load_panel(path: Path) -> pd.DataFrame:
    panel = pd.read_parquet(path)
    panel['date'] = pd.to_datetime(panel['date'])
    return panel.sort_values(['date', 'symbol']).reset_index(drop=True)


def cfg_for_candidate(c: dict, rollover_mode: str | None = None) -> dict:
    t = c['type']
    base = dict(price_floor=20.0, min_adv_m=25.0, min_bars=250,
                half_spread_bps=10.0, impact_bps=0.0, costs_enabled=True, cgt_rate=0.15,
                score_col='donch_pos_252')
    if t == 'fixed_cohort':
        base.update(dict(
            id=c['id'], mode='fixed', entry_n=int(c['n']), max_positions=int(c['n']),
            holding_period=int(c['h']), rebalance='daily',
            rollover_mode=rollover_mode or c.get('rollover_mode', 'replacement'),
        ))
        return base
    base.update(dict(
        id=c['id'], mode='continuous', entry_n=int(c['entry_n']), exit_rank=int(c['exit_rank']),
        rebalance=c['rebalance'], min_hold=int(c['min_hold']), max_hold=int(c['max_hold']),
        buffer_days=int(c['buffer_days']), partial_rebalance=float(c['partial_rebalance']),
        weighting='invvol' if c.get('vol_sizing') else 'equal',
        trend_exit=float(c.get('trend_exit_donch', -1.0)),
        max_positions=int(c.get('max_positions', c['entry_n'])),
    ))
    return base


def compare(prod: dict, ref: dict) -> dict:
    eqp, eqr = prod['equity'], ref['equity']
    pd.testing.assert_index_equal(eqp.index, eqr.index, check_names=False)
    out = {'sessions_compared': int(len(eqp)), 'first_mismatch': None}
    for col in ['equity', 'ret', 'cash', 'n_positions', 'exposure', 'stale_positions',
                'turnover', 'cost', 'tax', 'after_tax_ret', 'after_tax_equity', 'turnover_cum']:
        a = eqp[col].to_numpy(float)
        b = eqr[col].to_numpy(float)
        d = np.abs(a - b)
        m = float(np.nanmax(d)) if len(d) else 0.0
        out[f'max_abs_{col}'] = m
        if out['first_mismatch'] is None and m > 1e-9:
            i = int(np.nanargmax(d))
            out['first_mismatch'] = {'date': str(eqp.index[i]), 'field': col, 'prod': float(a[i]), 'ref': float(b[i]), 'abs_diff': m}
    for name in ['trades', 'rejected']:
        ap, ar = prod[name].reset_index(drop=True), ref[name].reset_index(drop=True)
        out[f'{name}_count_prod'] = int(len(ap))
        out[f'{name}_count_ref'] = int(len(ar))
        if out['first_mismatch'] is None and (len(ap) != len(ar) or list(ap.columns) != list(ar.columns)):
            out['first_mismatch'] = {'field': name, 'reason': 'shape/columns', 'prod': len(ap), 'ref': len(ar)}
    # position snapshot check (date,symbol,shares)
    pp = prod['positions'].reset_index(drop=True)
    rp = ref['positions'].reset_index(drop=True)
    out['positions_rows_prod'] = int(len(pp))
    out['positions_rows_ref'] = int(len(rp))
    if out['first_mismatch'] is None and len(pp) == len(rp) and len(pp) > 0:
        for col in ['date', 'symbol']:
            if col in pp.columns and col in rp.columns:
                if pp[col].astype(str).tolist() != rp[col].astype(str).tolist():
                    out['first_mismatch'] = {'field': f'positions.{col}', 'reason': 'identity mismatch'}
                    break
        if out['first_mismatch'] is None:
            for col in ['shares', 'market_value']:
                if col in pp.columns and col in rp.columns:
                    d = np.abs(pp[col].to_numpy(float) - rp[col].to_numpy(float))
                    m = float(np.nanmax(d)) if len(d) else 0.0
                    out[f'max_abs_pos_{col}'] = m
                    if m > 1e-9:
                        i = int(np.nanargmax(d))
                        out['first_mismatch'] = {'date': str(pp.loc[i,'date']), 'symbol': str(pp.loc[i,'symbol']), 'field': f'positions.{col}', 'abs_diff': m}
                        break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--panel', required=True, help='Path to private daily research/panel parquet')
    ap.add_argument('--factors', default=None, help='Optional factors parquet path')
    ap.add_argument('--candidates', default='results/alpha_research_v3/configs/frozen_candidates.json')
    ap.add_argument('--out', default='results/alpha_research_v3_5/historical_reconciliation')
    ap.add_argument('--start-index', type=int, default=250, help='Calendar start index (default 250, matches V3.1 warmup)')
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    panel_path = Path(args.panel)
    factors_path = Path(args.factors) if args.factors else None

    fp = fingerprint(panel_path, factors_path)
    (out / 'dataset_fingerprint.json').write_text(json.dumps(fp, indent=2), encoding='utf-8')

    panel = load_panel(panel_path)
    M = E.prepare_matrices(panel)
    bmk = E.build_benchmarks(M, half_spread_bps=10.0, min_price=20.0, min_adv_m=25.0, min_bars=250, costs_enabled=True)

    cand_doc = json.loads(Path(args.candidates).read_text(encoding='utf-8'))
    rows = []
    for c in cand_doc['candidates']:
        modes = [None]
        if c['type'] == 'fixed_cohort':
            # Ambiguous published intent: report both; do not choose on performance.
            modes = ['replacement', 'netted']
        for rm in modes:
            cfg = cfg_for_candidate(c, rollover_mode=rm)
            prod = E.Backtester(M, E.PortfolioConfig(**cfg), start=M['calendar'][args.start_index]).run()
            ref = run_reference_strategy(M, cfg)
            row = {'candidate': c['id'], 'candidate_type': c['type'], 'rollover_mode': cfg.get('rollover_mode', ''), **compare(prod, ref)}
            rows.append(row)
            tag = f"{c['id']}__{cfg.get('rollover_mode','na')}"
            prod['equity'].reset_index().to_csv(out / f'{tag}__prod_equity.csv', index=False)
            ref['equity'].reset_index().to_csv(out / f'{tag}__ref_equity.csv', index=False)
            prod['trades'].to_csv(out / f'{tag}__prod_trades.csv', index=False)
            ref['trades'].to_csv(out / f'{tag}__ref_trades.csv', index=False)
    pd.DataFrame(rows).to_csv(out / 'historical_reconciliation_summary.csv', index=False)
    (out / 'benchmark_meta.json').write_text(json.dumps({'benchmarks': list(bmk.keys())}, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'OK', 'rows': len(rows), 'out': str(out)}, indent=2))


if __name__ == '__main__':
    main()
