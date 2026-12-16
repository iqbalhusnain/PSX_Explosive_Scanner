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
from tests.reference_shares_cash import run_reference_strategy, run_reference_long_only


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
                score_col=str(c.get('score_col', 'donch_pos_252')))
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


ATOL = 1e-10
RTOL = 1e-9
EQ_COLS = ['equity', 'ret', 'cash', 'n_positions', 'exposure', 'stale_positions',
           'turnover', 'cost', 'tax', 'after_tax_ret', 'after_tax_equity', 'turnover_cum']
TRADE_ID_COLS = ['entry_date', 'exit_date', 'signal_date', 'symbol', 'reason']
REJECT_ID_COLS = ['date', 'signal_date', 'symbol', 'side', 'reason']
POS_ID_COLS = ['date', 'symbol']
TRADE_NUM_COLS = ['price', 'shares', 'qty', 'notional', 'fee', 'cost', 'tax', 'cash_after', 'nav_after']
POS_NUM_COLS = ['shares', 'market_value', 'weight', 'price', 'close']


def _is_num(x):
    return isinstance(x, (int, float, np.integer, np.floating)) and not isinstance(x, bool)


def _num_equal(a, b):
    # missing-vs-finite is mismatch
    a_miss = a is None or (isinstance(a, float) and np.isnan(a))
    b_miss = b is None or (isinstance(b, float) and np.isnan(b))
    if a_miss or b_miss:
        return a_miss and b_miss
    a = float(a); b = float(b)
    if not np.isfinite(a) or not np.isfinite(b):
        return np.isfinite(a) == np.isfinite(b) and a == b
    return abs(a - b) <= ATOL + RTOL * abs(b)


def _num_diff(a, b):
    try:
        af = float(a); bf = float(b)
    except Exception:
        return float('inf')
    if np.isnan(af) and np.isnan(bf):
        return 0.0
    if not np.isfinite(af) or not np.isfinite(bf):
        return 0.0 if af == bf else float('inf')
    return abs(af - bf)


def _record_key(row: dict, cols: list[str]):
    return tuple(str(row.get(c, '<MISSING>')) for c in cols)


def _ensure_cols(df: pd.DataFrame, cols: list[str], name: str, out: dict):
    missing = [c for c in cols if c not in df.columns]
    if missing and out['first_mismatch'] is None:
        out['first_mismatch'] = {'table': name, 'field': 'columns', 'reason': 'missing_required_columns', 'missing': missing}
    return missing


def _compare_frame(name: str, prod: pd.DataFrame, ref: pd.DataFrame, id_cols: list[str], num_cols: list[str], out: dict):
    ap = prod.reset_index(drop=True).copy()
    ar = ref.reset_index(drop=True).copy()
    out[f'{name}_count_prod'] = int(len(ap))
    out[f'{name}_count_ref'] = int(len(ar))
    # required columns must exist when there are rows; for empty frames, allow empty-but-compatible
    if len(ap) > 0:
        _ensure_cols(ap, id_cols, f'{name}.prod', out)
    if len(ar) > 0:
        _ensure_cols(ar, id_cols, f'{name}.ref', out)
    if len(ap) == 0 and len(ar) == 0:
        out[f'max_abs_{name}_numeric'] = 0.0
        # if one side has columns and other doesn't, that's fine when empty; but prefer identical columns
        if list(ap.columns) != list(ar.columns) and (len(ap.columns) or len(ar.columns)):
            # not fatal; record only if both non-empty schema differs meaningfully
            pass
        return out
    # if one side empty and other not, mismatch
    if len(ap) != len(ar) and out['first_mismatch'] is None:
        # report as missing/extra by count; also try to identify first missing key
        pass
    # compare all shared columns plus required ids
    all_cols = list(dict.fromkeys([*id_cols, *[c for c in ap.columns], *[c for c in ar.columns]]))
    # detect missing/extra/duplicate by identity key
    def keys(df):
        if any(c not in df.columns for c in id_cols):
            # fall back to available cols
            avail = [c for c in id_cols if c in df.columns]
            if not avail:
                return [('<ROW>', i) for i in range(len(df))]
            return [_record_key(df.iloc[i].to_dict(), avail) for i in range(len(df))]
        return [_record_key(df.iloc[i].to_dict(), id_cols) for i in range(len(df))]
    kp, kr = keys(ap), keys(ar)
    if kp:
        seen=set(); dup=[]
        for k in kp:
            if k in seen: dup.append(k)
            seen.add(k)
        if dup and out['first_mismatch'] is None:
            out['first_mismatch'] = {'table': name, 'field': 'identity', 'reason': 'duplicate_records_prod', 'key': dup[0]}
    if kr:
        seen=set(); dup=[]
        for k in kr:
            if k in seen: dup.append(k)
            seen.add(k)
        if dup and out['first_mismatch'] is None:
            out['first_mismatch'] = {'table': name, 'field': 'identity', 'reason': 'duplicate_records_ref', 'key': dup[0]}
    sp, sr = set(kp), set(kr)
    missing_in_ref = sorted(sp - sr)
    extra_in_ref = sorted(sr - sp)
    if missing_in_ref and out['first_mismatch'] is None:
        k = missing_in_ref[0]
        out['first_mismatch'] = {'table': name, 'field': 'record', 'reason': 'missing_in_ref', 'key': {c:v for c,v in zip(id_cols,k)}}
    if extra_in_ref and out['first_mismatch'] is None:
        k = extra_in_ref[0]
        out['first_mismatch'] = {'table': name, 'field': 'record', 'reason': 'extra_in_ref', 'key': {c:v for c,v in zip(id_cols,k)}}
    # row-order/count check by identity
    if kp != kr and out['first_mismatch'] is None:
        out['first_mismatch'] = {'table': name, 'field': 'identity_order', 'reason': 'identity_order_mismatch', 'prod_first': kp[0] if kp else None, 'ref_first': kr[0] if kr else None}
    # compare numeric/value fields on aligned rows by position (after identity equality check)
    n = min(len(ap), len(ar))
    max_abs = 0.0
    for i in range(n):
        pr = ap.iloc[i].to_dict(); rr = ar.iloc[i].to_dict()
        key = {c: pr.get(c) for c in id_cols if c in pr}
        for c in all_cols:
            pv = pr.get(c, '<MISSING>'); rv = rr.get(c, '<MISSING>')
            if c in num_cols or (_is_num(pv) or _is_num(rv)):
                # missing vs finite
                p_miss = pv is None or pv == '<MISSING>' or (isinstance(pv,float) and np.isnan(pv))
                r_miss = rv is None or rv == '<MISSING>' or (isinstance(rv,float) and np.isnan(rv))
                if p_miss != r_miss:
                    if out['first_mismatch'] is None:
                        out['first_mismatch'] = {'table': name, 'date': str(pr.get('date', pr.get('exit_date',''))), 'symbol': pr.get('symbol'), 'event_key': key, 'field': c, 'reason': 'missing_vs_finite', 'prod': pv, 'ref': rv}
                elif not p_miss:
                    d = _num_diff(pv, rv)
                    if np.isfinite(d):
                        max_abs = max(max_abs, d)
                    if not _num_equal(pv, rv) and out['first_mismatch'] is None:
                        out['first_mismatch'] = {'table': name, 'date': str(pr.get('date', pr.get('exit_date',''))), 'symbol': pr.get('symbol'), 'event_key': key, 'field': c, 'prod': float(pv), 'ref': float(rv), 'abs_diff': d}
            else:
                if str(pv) != str(rv) and out['first_mismatch'] is None:
                    out['first_mismatch'] = {'table': name, 'date': str(pr.get('date', pr.get('exit_date',''))), 'symbol': pr.get('symbol'), 'event_key': key, 'field': c, 'prod': pv, 'ref': rv}
    out[f'max_abs_{name}_numeric'] = max_abs
    return out


def _consider(out, cand):
    # Keep earliest chronological mismatch; fall back to first seen when dates missing.
    if cand is None:
        return
    cur = out.get('first_mismatch')
    if cur is None:
        out['first_mismatch'] = cand
        return
    def key(x):
        d = x.get('date') or x.get('event_key',{}).get('date') or x.get('event_key',{}).get('entry_date') or ''
        return (str(d), str(x.get('table','')), str(x.get('field','')))
    if key(cand) < key(cur):
        out['first_mismatch'] = cand


def compare(prod: dict, ref: dict) -> dict:
    eqp, eqr = prod['equity'].copy(), ref['equity'].copy()
    out = {'sessions_compared': 0, 'first_mismatch': None, 'pass': False}
    # exact session index
    try:
        pd.testing.assert_index_equal(eqp.index, eqr.index, check_names=False)
    except AssertionError:
        out['first_mismatch'] = {'table': 'equity', 'field': 'index', 'reason': 'index_mismatch', 'prod_first': str(eqp.index[0]) if len(eqp) else None, 'ref_first': str(eqr.index[0]) if len(eqr) else None, 'prod_len': int(len(eqp)), 'ref_len': int(len(eqr)), 'prod': int(len(eqp)), 'ref': int(len(eqr))}
        return out
    out['sessions_compared'] = int(len(eqp))
    missing_cols = [c for c in EQ_COLS if c not in eqp.columns or c not in eqr.columns]
    if missing_cols:
        out['first_mismatch'] = {'table': 'equity', 'field': 'columns', 'reason': 'missing_required_columns', 'missing': missing_cols, 'prod': missing_cols, 'ref': missing_cols}
        return out
    # find earliest equity mismatch across all equity columns/rows
    for col in EQ_COLS:
        a = eqp[col].to_numpy(float); b = eqr[col].to_numpy(float)
        for i in range(len(a)):
            am = np.isnan(a[i]); bm = np.isnan(b[i])
            if am != bm:
                _consider(out, {'table':'equity','date':str(eqp.index[i]),'field':col,'reason':'missing_vs_finite','prod':(None if am else float(a[i])),'ref':(None if bm else float(b[i]))})
            if (not np.isfinite(a[i]) or not np.isfinite(b[i])) and not (am and bm):
                if a[i] != b[i]:
                    _consider(out, {'table':'equity','date':str(eqp.index[i]),'field':col,'reason':'unexpected_nonfinite','prod':float(a[i]),'ref':float(b[i])})
        d = np.abs(a-b)
        m = float(np.nanmax(d)) if len(d) else 0.0
        out[f'max_abs_{col}'] = m
        bad = np.where(~np.isclose(a, b, atol=ATOL, rtol=RTOL, equal_nan=True))[0]
        if len(bad):
            i = int(bad[0])
            _consider(out, {'table':'equity','date':str(eqp.index[i]),'field':col,'prod':float(a[i]),'ref':float(b[i]),'abs_diff':float(abs(a[i]-b[i]))})
    # tables (they set first_mismatch internally; preserve earliest overall)
    for name, prod_df, ref_df, id_cols, num_cols in [
        ('trades', prod.get('trades', pd.DataFrame()), ref.get('trades', pd.DataFrame()), TRADE_ID_COLS, TRADE_NUM_COLS),
        ('rejected', prod.get('rejected', pd.DataFrame()), ref.get('rejected', pd.DataFrame()), REJECT_ID_COLS, TRADE_NUM_COLS),
        ('positions', prod.get('positions', pd.DataFrame()), ref.get('positions', pd.DataFrame()), POS_ID_COLS, POS_NUM_COLS),
    ]:
        tmp = {'first_mismatch': None}
        _compare_frame(name, prod_df, ref_df, id_cols, num_cols, tmp)
        # copy counts/maxes
        for k,v in tmp.items():
            if k != 'first_mismatch':
                out[k] = v
        _consider(out, tmp.get('first_mismatch'))
    out['pass'] = out['first_mismatch'] is None
    return out


def _max_errs(row: dict) -> dict:
    row['max_abs_err_strategy'] = max([v for k,v in row.items() if k.startswith('max_abs_') and isinstance(v,(int,float)) and not k.startswith('max_abs_benchmark')], default=0.0)
    row['max_abs_err_benchmark'] = max([v for k,v in row.items() if k.startswith('max_abs_benchmark') and isinstance(v,(int,float))], default=0.0)
    return row


def compare_benchmark(name: str, prod_df, ref_df) -> dict:
    # Align to same calendar/index; both must be identical.
    p = _bench_to_df(prod_df).copy(); r = _bench_to_df(ref_df).copy()
    out = {'benchmark': name, 'sessions_compared': 0, 'first_mismatch': None, 'pass': False}
    # normalize index
    if not isinstance(p.index, pd.DatetimeIndex):
        p.index = pd.to_datetime(p.index)
    if not isinstance(r.index, pd.DatetimeIndex):
        r.index = pd.to_datetime(r.index)
    try:
        pd.testing.assert_index_equal(p.index, r.index, check_names=False)
    except AssertionError:
        out['first_mismatch'] = {'table': f'benchmark.{name}', 'field': 'index', 'reason': 'index_mismatch', 'prod_len': int(len(p)), 'ref_len': int(len(r))}
        return out
    out['sessions_compared'] = int(len(p))
    cols = ['gross', 'net', 'turnover', 'cost']
    missing = [c for c in cols if c not in p.columns or c not in r.columns]
    if missing:
        out['first_mismatch'] = {'table': f'benchmark.{name}', 'field': 'columns', 'reason': 'missing_required_columns', 'missing': missing}
        return out
    # cumulative NAV
    p = p.copy(); r = r.copy()
    p['cum_nav_net'] = (1.0 + p['net'].astype(float)).cumprod()
    r['cum_nav_net'] = (1.0 + r['net'].astype(float)).cumprod()
    cols2 = cols + ['cum_nav_net']
    for col in cols2:
        a = p[col].to_numpy(float); b = r[col].to_numpy(float)
        d = np.abs(a-b)
        m = float(np.nanmax(d)) if len(d) else 0.0
        out[f'max_abs_benchmark_{name}_{col}'] = m
    # earliest mismatch by date then column
    for i in range(len(p.index)):
        for col in cols2:
            a = float(p[col].iloc[i]); b = float(r[col].iloc[i])
            am = np.isnan(a); bm = np.isnan(b)
            if am != bm:
                _consider(out, {'table': f'benchmark.{name}', 'date': str(p.index[i]), 'field': col, 'reason': 'missing_vs_finite', 'prod': (None if am else a), 'ref': (None if bm else b)})
                continue
            if (not np.isfinite(a) or not np.isfinite(b)) and a != b:
                _consider(out, {'table': f'benchmark.{name}', 'date': str(p.index[i]), 'field': col, 'reason': 'unexpected_nonfinite', 'prod': a, 'ref': b})
                continue
            if not np.isclose(a,b,atol=ATOL,rtol=RTOL,equal_nan=True):
                _consider(out, {'table': f'benchmark.{name}', 'date': str(p.index[i]), 'field': col, 'prod': a, 'ref': b, 'abs_diff': abs(a-b)})
    out['pass'] = out['first_mismatch'] is None
    return out


def _bench_to_df(bmk_obj) -> pd.DataFrame:
    # Accept either production dict {gross,net,turnover,cost,...} or reference DataFrame.
    if isinstance(bmk_obj, pd.DataFrame):
        df = bmk_obj.copy()
    elif isinstance(bmk_obj, dict):
        # production shape: series-like per key
        cols = {}
        idx = None
        for k in ['gross','net','turnover','cost']:
            v = bmk_obj.get(k)
            if v is None:
                continue
            if isinstance(v, pd.Series):
                idx = v.index if idx is None else idx
                cols[k] = v
            elif isinstance(v, pd.DataFrame):
                # sometimes diagnostics df; skip
                pass
        df = pd.DataFrame(cols)
        if idx is not None:
            df = df.reindex(idx)
    else:
        raise TypeError(f'unsupported benchmark type: {type(bmk_obj)}')
    if not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index)
    return df


def build_reference_benchmarks(M: dict, *, half_spread_bps: float, min_price: float, min_adv_m: float, min_bars: int, costs_enabled: bool) -> dict:
    # Independent reference benchmark: same point-in-time eligibility rules as
    # v31_engine.pit_from_matrices / build_benchmarks, but computed via the
    # reference weighted-book path (no production benchmark function call).
    cal = M['calendar']; syms = M['symbols']
    RP = M['Raw Close'].reindex(index=cal, columns=syms)
    ADV = M['adv20_rs_m'].reindex(index=cal, columns=syms)
    bars = M['bar_no'].reindex(index=cal, columns=syms)
    gap = M['Gap Sessions'].reindex(index=cal, columns=syms)
    eligible = M['eligible'].reindex(index=cal, columns=syms).fillna(False).astype(bool)
    extreme = M['extreme_move'].reindex(index=cal, columns=syms).fillna(False).astype(bool)
    volume = M['Volume'].reindex(index=cal, columns=syms).fillna(0.0) > 0.0
    px_valid = np.isfinite(M['adj_close'].reindex(index=cal, columns=syms).to_numpy(float))
    px_valid = pd.DataFrame(px_valid, index=cal, columns=syms)
    valid = (RP.notna() & (RP >= float(min_price)) & (ADV >= float(min_adv_m)) &
             (bars >= float(min_bars)) & (gap.fillna(99) <= E.STALE_GAP) &
             eligible & ~extreme & volume & px_valid)
    valid = valid.fillna(False)
    ew = valid.astype(float)
    ew = ew.div(ew.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    # Production _normalised promotes to float64 before dividing; match that
    # explicitly so float32 panel inputs do not create tolerance-breaking drift.
    adv = ADV.where(valid).astype(float)
    advw = adv.div(adv.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    out = {}
    for name, W in [('ew', ew), ('advw', advw)]:
        ref = run_reference_long_only(M, W, half_spread_bps=half_spread_bps, impact_bps=0.0, costs_enabled=costs_enabled, start=1)
        out[name] = ref
    out['universe'] = valid
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--panel', required=True, help='Path to private daily research/panel parquet')
    ap.add_argument('--factors', default=None, help='Optional factors parquet path')
    ap.add_argument('--candidates', default='results/alpha_research_v3/configs/frozen_candidates.json')
    ap.add_argument('--out', default='results/alpha_research_v3_5/historical_reconciliation')
    ap.add_argument('--start-index', type=int, default=250, help='Calendar start index (default 250, matches V3.1 warmup)')
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    summary = {'status': 'FAIL', 'rows': [], 'benchmark_rows': [], 'first_mismatch': None}
    exit_code = 2
    try:
        panel_path = Path(args.panel)
        factors_path = Path(args.factors) if args.factors else None
        for req in [panel_path] + ([factors_path] if factors_path else []):
            if req is None or not Path(req).exists():
                raise FileNotFoundError(f'missing required input: {req}')
        cand_path = Path(args.candidates)
        if not cand_path.exists():
            raise FileNotFoundError(f'missing required input: {cand_path}')

        fp = fingerprint(panel_path, factors_path)
        (out / 'dataset_fingerprint.json').write_text(json.dumps(fp, indent=2), encoding='utf-8')

        panel = load_panel(panel_path)
        # include score columns needed by frozen candidates
        cand_doc = json.loads(Path(args.candidates).read_text(encoding='utf-8'))
        score_cols = sorted({c.get('score_col','donch_pos_252') for c in cand_doc.get('candidates',[])})
        extra = [c for c in score_cols if c in panel.columns and c not in E.MATRIX_COLS]
        M = E.prepare_matrices(panel, cols=list(E.MATRIX_COLS) + extra)
        if args.start_index < 1 or args.start_index >= len(M['calendar']):
            raise ValueError(f'start-index {args.start_index} out of range for calendar length {len(M["calendar"])}')
        start_ts = M['calendar'][args.start_index]
        bmk_prod = E.build_benchmarks(M, half_spread_bps=10.0, min_price=20.0, min_adv_m=25.0, min_bars=250, costs_enabled=True)
        bmk_ref = build_reference_benchmarks(M, half_spread_bps=10.0, min_price=20.0, min_adv_m=25.0, min_bars=250, costs_enabled=True)

        # Benchmark reconciliation on the actual evaluated window (start_ts onward, same as strategy equity window).
        bmk_rows = []
        for name in ['ew', 'advw']:
            prod_df = _bench_to_df(bmk_prod[name])
            ref_df = _bench_to_df(bmk_ref[name])
            prod_df = prod_df.loc[prod_df.index >= start_ts].copy()
            ref_df = ref_df.loc[ref_df.index >= start_ts].copy()
            brow = compare_benchmark(name, prod_df, ref_df)
            bmk_rows.append(brow)
        summary['benchmark_rows'] = bmk_rows
        (out / 'benchmark_reconciliation.json').write_text(json.dumps(bmk_rows, indent=2, default=str), encoding='utf-8')

        # cand_doc already loaded above
        rows = []
        for c in cand_doc['candidates']:
            modes = [None]
            if c['type'] == 'fixed_cohort':
                modes = ['replacement', 'netted']  # ambiguous intent: report both
            for rm in modes:
                cfg = cfg_for_candidate(c, rollover_mode=rm)
                prod = E.Backtester(M, E.PortfolioConfig(**cfg), start=start_ts).run()
                ref = run_reference_strategy(M, cfg, start_ts=start_ts, full_calendar=M['calendar'])
                # identical output calendars required
                row = {'candidate': c['id'], 'candidate_type': c['type'], 'rollover_mode': cfg.get('rollover_mode', ''),
                       'start_index': int(args.start_index), 'start_date': str(pd.Timestamp(start_ts).date()),
                       **compare(prod, ref)}
                row = _max_errs(row)
                rows.append(row)
                tag = f"{c['id']}__{cfg.get('rollover_mode','na')}"
                prod['equity'].reset_index().to_csv(out / f'{tag}__prod_equity.csv', index=False)
                ref['equity'].reset_index().to_csv(out / f'{tag}__ref_equity.csv', index=False)
                prod['trades'].to_csv(out / f'{tag}__prod_trades.csv', index=False)
                ref['trades'].to_csv(out / f'{tag}__ref_trades.csv', index=False)
        summary['rows'] = rows
        pd.DataFrame(rows).to_csv(out / 'historical_reconciliation_summary.csv', index=False)

        # empty evaluation window / no actual trades guard
        empty = [r['candidate'] for r in rows if int(r.get('sessions_compared', 0)) <= 0]
        no_trades = [r['candidate'] for r in rows if int(r.get('trades_count_prod', 0)) <= 0 and int(r.get('trades_count_ref', 0)) <= 0]
        mismatches = [r for r in rows if not r.get('pass')]
        bmk_mismatches = [r for r in bmk_rows if not r.get('pass')]
        if empty:
            summary['status'] = 'FAIL'
            summary['first_mismatch'] = {'reason': 'empty_evaluation_window', 'candidates': empty}
            exit_code = 3
        elif mismatches:
            summary['status'] = 'MISMATCH'
            summary['first_mismatch'] = mismatches[0].get('first_mismatch')
            exit_code = 4
        elif bmk_mismatches:
            summary['status'] = 'MISMATCH'
            summary['first_mismatch'] = bmk_mismatches[0].get('first_mismatch')
            exit_code = 4
        else:
            summary['status'] = 'PASS'
            summary['first_mismatch'] = None
            summary['candidates_with_no_trades'] = no_trades
            exit_code = 0
        (out / 'benchmark_meta.json').write_text(json.dumps({'benchmarks': list(bmk_prod.keys()), 'start_index': int(args.start_index), 'start_date': str(pd.Timestamp(start_ts).date())}, indent=2), encoding='utf-8')
    except Exception as e:
        summary['status'] = 'ERROR'
        summary['error'] = str(e)
        summary['first_mismatch'] = summary.get('first_mismatch') or {'reason': 'exception', 'error': str(e)}
        exit_code = 2
    finally:
        (out / 'reconciliation_summary.json').write_text(json.dumps(summary, indent=2, default=str), encoding='utf-8')
        print(json.dumps({'status': summary['status'], 'out': str(out), 'first_mismatch': summary.get('first_mismatch')}, default=str))
    raise SystemExit(exit_code)


if __name__ == '__main__':
    main()
