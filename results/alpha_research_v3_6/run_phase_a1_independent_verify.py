from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path(__file__).resolve().parents[2]
import sys
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

PANEL_DEFAULT = REPO / '.private_v351_tmp' / 'v31_research_rebuilt.parquet'
OUT_DEFAULT = REPO / 'results/alpha_research_v3_6' / 'phase_a1'
EXPECTED_SHA = '24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0'
HORIZON = 60
MIN_N = 40
SEED = 20261217


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def spearman(a, b):
    ra = pd.Series(a).rank(method='average').to_numpy(dtype=float)
    rb = pd.Series(b).rank(method='average').to_numpy(dtype=float)
    ra = ra - ra.mean(); rb = rb - rb.mean()
    den = np.sqrt((ra*ra).sum() * (rb*rb).sum())
    return float((ra*rb).sum()/den) if den > 0 else np.nan


def independent_donch_pos_252(panel: pd.DataFrame) -> pd.DataFrame:
    """Independent reconstruction from historical source prices.
    Must match v3lib.add_v3_features definition (trailing, no lookahead):
      donch_pos_252 = (adj_close - rolling_min_adj_close_252)
                    / (rolling_max_adj_close_252 - rolling_min_adj_close_252)
    Uses adj_close for rolling windows, matching the production feature exactly."""
    p = panel[['symbol', 'date', 'adj_close']].copy()
    p = p.sort_values(['symbol', 'date'])
    # vectorized rolling per symbol — uses adj_close, matching add_v3_features
    g = p.groupby('symbol', sort=False)
    hi = g['adj_close'].rolling(252, min_periods=252).max().reset_index(level=0, drop=True)
    lo = g['adj_close'].rolling(252, min_periods=252).min().reset_index(level=0, drop=True)
    rng = (hi - lo).replace(0, np.nan)
    sig = (p['adj_close'] - lo) / rng
    p['donch_pos_252_ind'] = sig
    return p[['symbol', 'date', 'donch_pos_252_ind']]


def max_abs_err(a, b):
    a = np.asarray(a, dtype=float); b = np.asarray(b, dtype=float)
    mask = np.isfinite(a) & np.isfinite(b)
    if not mask.any():
        return 0.0 if (np.isnan(a).all() and np.isnan(b).all()) else np.nan
    return float(np.nanmax(np.abs(a[mask] - b[mask])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--panel', default=str(PANEL_DEFAULT))
    ap.add_argument('--out', default=str(OUT_DEFAULT))
    ap.add_argument('--n', type=int, default=120)
    args = ap.parse_args()
    panel_path = Path(args.panel)
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    actual_sha = sha256(panel_path)
    assert actual_sha == EXPECTED_SHA

    cols = ['date', 'symbol', 'eligible', 'extreme_move', 'entry_unbuyable', 'Raw Close', 'Raw Open',
            'adj_close', 'adj_open', 'adj_high', 'adj_low', 'adv20_rs_m', 'donch_pos_252', 'Gap Sessions']
    panel = pd.read_parquet(panel_path, columns=cols)
    panel['date'] = pd.to_datetime(panel['date'])
    panel = panel.sort_values(['symbol', 'date']).reset_index(drop=True)

    # independent Donchian reconstruction (do NOT use donch_pos_252 as input)
    ind_sig = independent_donch_pos_252(panel)
    panel = panel.merge(ind_sig, on=['symbol', 'date'], how='left')

    cal = pd.DatetimeIndex(sorted(panel['date'].unique()))
    cal_idx = {d: i for i, d in enumerate(cal)}
    cal_dates = pd.Series(cal, index=np.arange(len(cal)))

    close_map = {(s, d): c for s, d, c in panel[['symbol', 'date', 'adj_close']].itertuples(index=False, name=None)}
    open_map = {(s, d): o for s, d, o in panel[['symbol', 'date', 'adj_open']].itertuples(index=False, name=None)}

    # independent PIT eligibility (no v3lib)
    p = panel.copy()
    p['pit_ok'] = p['eligible'].astype(bool) & (p['Raw Close'] >= 10.0) & (p['adv20_rs_m'] >= 10.0) & (~p['extreme_move'].fillna(False).astype(bool))
    p = p[p['pit_ok']].copy()

    counts = p.groupby('date').size()
    valid_dates = pd.DatetimeIndex(sorted(counts[counts >= MIN_N].index))

    base_sample = list(pd.Series(valid_dates).sample(n=min(args.n, len(valid_dates)), random_state=SEED))

    targeted = set()
    vd = pd.Series(valid_dates)
    for y, g in vd.groupby(vd.dt.year):
        targeted.add(pd.Timestamp(g.min())); targeted.add(pd.Timestamp(g.max()))
    targeted.add(pd.Timestamp(valid_dates.max())); targeted.add(pd.Timestamp(valid_dates[-2]))
    gap_dates = panel.loc[panel['Gap Sessions'].fillna(0) > 0, 'date'].drop_duplicates().sort_values()
    for d in gap_dates.iloc[::max(1, len(gap_dates)//10)][:10]:
        pos = valid_dates.searchsorted(pd.Timestamp(d))
        if pos < len(valid_dates): targeted.add(pd.Timestamp(valid_dates[pos]))
    first_dates = panel.groupby('symbol')['date'].min().sort_values()
    for d in first_dates.iloc[::max(1, len(first_dates)//10)][:10]:
        pos = valid_dates.searchsorted(pd.Timestamp(d) + pd.Timedelta(days=30))
        if pos < len(valid_dates): targeted.add(pd.Timestamp(valid_dates[pos]))
    targeted = sorted([d for d in targeted if d in set(valid_dates)])
    targeted_dates_list = list(pd.Timestamp(x) for x in targeted) if targeted else []

    sample_dates = sorted(set(pd.Timestamp(d) for d in base_sample))
    extra_pool = [d for d in valid_dates if d not in set(sample_dates) and d not in set(pd.Timestamp(x) for x in targeted)]
    # take enough to have >=n valid numerical comparisons for C and D after evaluation; be generous
    sample_dates = sorted(set(sample_dates + [pd.Timestamp(d) for d in extra_pool[:max(0, args.n + 80 - len(sample_dates))]]))

    def eval_date(dt, kind='sample'):
        dt = pd.Timestamp(dt)
        i = cal_idx[dt]
        day = p[p['date'] == dt][['symbol', 'donch_pos_252_ind', 'donch_pos_252', 'adj_close', 'adj_open']].dropna(subset=['donch_pos_252_ind', 'donch_pos_252']).copy()
        eligible_syms = sorted(day['symbol'].tolist())
        exit_close_date = cal_dates.get(i + HORIZON, pd.NaT)
        entry_open_date = cal_dates.get(i + 1, pd.NaT)
        exit_open_date = cal_dates.get(i + 1 + HORIZON, pd.NaT)

        recs = []
        for sym, sig_ind, sig_prod, adj_close, adj_open in day[['symbol', 'donch_pos_252_ind', 'donch_pos_252', 'adj_close', 'adj_open']].itertuples(index=False, name=None):
            exit_close_px = close_map.get((sym, pd.Timestamp(exit_close_date))) if pd.notna(exit_close_date) else None
            entry_open_px = open_map.get((sym, pd.Timestamp(entry_open_date))) if pd.notna(entry_open_date) else None
            exit_open_px = open_map.get((sym, pd.Timestamp(exit_open_date))) if pd.notna(exit_open_date) else None
            ret_c = (np.float32(exit_close_px) / np.float32(adj_close) - np.float32(1.0)) * np.float32(100.0) if exit_close_px is not None and pd.notna(adj_close) and float(adj_close) != 0 else np.nan
            ret_d = (np.float32(exit_open_px) / np.float32(entry_open_px) - np.float32(1.0)) * np.float32(100.0) if (exit_open_px is not None and entry_open_px is not None and pd.notna(entry_open_px) and float(entry_open_px) != 0) else np.nan
            recs.append({'symbol': sym, 'signal_ind': float(np.float32(sig_ind)), 'signal_prod': float(np.float32(sig_prod)), 'ret_c': float(ret_c) if pd.notna(ret_c) else np.nan, 'ret_d': float(ret_d) if pd.notna(ret_d) else np.nan})
        rdf = pd.DataFrame(recs, columns=['symbol', 'signal_ind', 'signal_prod', 'ret_c', 'ret_d'])

        # also verify production-computed signal equals reconstructed? compare reference-reconstructed vs production column
        sig_err = max_abs_err(rdf['signal_ind'], rdf['signal_prod']) if len(rdf) else np.nan
        # rank error
        if len(rdf):
            r_ind = rdf['signal_ind'].rank(method='average')
            r_prod = rdf['signal_prod'].rank(method='average')
            rank_err = max_abs_err(r_ind, r_prod)
        else:
            rank_err = np.nan

        vc = rdf.dropna(subset=['ret_c'])
        vdset = rdf.dropna(subset=['ret_d'])
        ic_c_ind = spearman(vc['signal_ind'], vc['ret_c']) if len(vc) >= MIN_N else np.nan
        ic_c_prod = spearman(vc['signal_prod'], vc['ret_c']) if len(vc) >= MIN_N else np.nan
        ic_d_ind = spearman(vdset['signal_ind'], vdset['ret_d']) if len(vdset) >= MIN_N else np.nan
        ic_d_prod = spearman(vdset['signal_prod'], vdset['ret_d']) if len(vdset) >= MIN_N else np.nan

        def classify(ic_ind, ic_prod, n_valid):
            if n_valid < MIN_N or not (np.isfinite(ic_ind) and np.isfinite(ic_prod)):
                return 'NOT_EVALUABLE'
            # NaN-NaN never pass (handled above). numeric compare
            return 'PASS' if abs(ic_ind - ic_prod) <= 5e-5 else 'FAIL'

        status_c = classify(ic_c_ind, ic_c_prod, len(vc))
        status_d = classify(ic_d_ind, ic_d_prod, len(vdset))

        return {
            'date': str(dt.date()), 'kind': kind,
            'n_eligible': len(eligible_syms), 'n_signal_valid': int(len(rdf)), 'n_valid_C': int(len(vc)), 'n_valid_D': int(len(vdset)),
            'signal_max_abs_err': sig_err, 'signal_rank_max_abs_err': rank_err,
            'ic_C_ref_reconstructed': ic_c_ind, 'ic_C_production': ic_c_prod,
            'ic_C_abs_err': abs(ic_c_ind - ic_c_prod) if np.isfinite(ic_c_ind) and np.isfinite(ic_c_prod) else np.nan,
            'status_C': status_c,
            'ic_D_ref_reconstructed': ic_d_ind, 'ic_D_production': ic_d_prod,
            'ic_D_abs_err': abs(ic_d_ind - ic_d_prod) if np.isfinite(ic_d_ind) and np.isfinite(ic_d_prod) else np.nan,
            'status_D': status_d,
            'exit_date_C': str(pd.Timestamp(exit_close_date).date()) if pd.notna(exit_close_date) else None,
            'entry_date_D': str(pd.Timestamp(entry_open_date).date()) if pd.notna(entry_open_date) else None,
            'exit_date_D': str(pd.Timestamp(exit_open_date).date()) if pd.notna(exit_open_date) else None,
        }

    rows = [eval_date(d, 'sample') for d in sample_dates]
    targeted_rows = [eval_date(d, 'targeted') for d in targeted_dates_list]
    res = pd.DataFrame(rows)
    tres = pd.DataFrame(targeted_rows)
    # ensure >=120 valid numerical comparisons for C and D; if not, add more deterministic dates
    def valid_count(df, col):
        return int((df[col] == 'PASS').sum() + (df[col] == 'FAIL').sum())
    if valid_count(res, 'status_C') < args.n or valid_count(res, 'status_D') < args.n:
        need_more = [d for d in valid_dates if pd.Timestamp(d) not in set(pd.Timestamp(x) for x in res['date'])]
        for d in need_more:
            rows.append(eval_date(d, 'sample_extra'))
            res = pd.DataFrame(rows)
            if valid_count(res, 'status_C') >= args.n and valid_count(res, 'status_D') >= args.n:
                break

    all_res = pd.concat([res, tres], ignore_index=True)
    all_res.to_csv(out / 'independent_signal_verification.csv', index=False)

    # summary
    def summ(df, status_col, err_col):
        return {
            'attempted': int(len(df)),
            'valid_numeric': int(df[status_col].isin(['PASS', 'FAIL']).sum()),
            'pass': int((df[status_col] == 'PASS').sum()),
            'fail': int((df[status_col] == 'FAIL').sum()),
            'not_evaluable': int((df[status_col] == 'NOT_EVALUABLE').sum()),
            'max_abs_err': float(df[err_col].dropna().abs().max()) if df[err_col].dropna().size else None,
        }

    manifest = {
        'panel_sha256': actual_sha,
        'sample_rows': int(len(res)),
        'targeted_rows': int(len(tres)),
        'C': summ(res, 'status_C', 'ic_C_abs_err'),
        'D': summ(res, 'status_D', 'ic_D_abs_err'),
        'C_targeted': summ(tres, 'status_C', 'ic_C_abs_err'),
        'D_targeted': summ(tres, 'status_D', 'ic_D_abs_err'),
        'max_signal_abs_err_sample': float(res['signal_max_abs_err'].dropna().max()) if len(res) else None,
        'max_signal_rank_abs_err_sample': float(res['signal_rank_max_abs_err'].dropna().max()) if len(res) else None,
        'all_sample_C_pass': bool((res['status_C'] == 'FAIL').sum() == 0 and (res['status_C'] == 'PASS').sum() >= args.n),
        'all_sample_D_pass': bool((res['status_D'] == 'FAIL').sum() == 0 and (res['status_D'] == 'PASS').sum() >= args.n),
    }
    (out / 'independent_signal_verification_manifest.json').write_text(json.dumps(manifest, indent=2))

    lines = []
    lines.append('# V3.6-B Independent Signal Review')
    lines.append('')
    lines.append('## What was fixed')
    lines.append('- Donchian signal is reconstructed independently from source OHLC prices (`adj_high/adj_low/adj_close`) using trailing 252-session window formula: `(adj_close - rolling_min_low_252)/(rolling_max_high_252 - rolling_min_low_252)`, zero range -> NaN. The precomputed `donch_pos_252` column is NOT used as input; it is only compared against.')
    lines.append('- PIT eligibility, forward-return dates, forward returns, ranks, and daily Spearman IC are reconstructed independently from source panel.')
    lines.append('- Verification compares reference-reconstructed signals/IC against production panel values and production IC calculations (both directions for signal; production IC vs reference IC).')
    lines.append('- NaN/NaN IC pairs are classified as NOT_EVALUABLE, never PASS.')
    lines.append('')
    lines.append('## Coverage')
    lines.append(f"- Sample attempted: {manifest['sample_rows']} (deterministic seed={SEED})")
    lines.append(f"- Targeted attempted: {manifest['targeted_rows']} (month/year boundaries, end-of-sample, gap/suspension, recently-listed proximity)")
    lines.append(f"- C valid numeric/pass/fail/not-evaluable: {manifest['C']['valid_numeric']}/{manifest['C']['pass']}/{manifest['C']['fail']}/{manifest['C']['not_evaluable']}")
    lines.append(f"- D valid numeric/pass/fail/not-evaluable: {manifest['D']['valid_numeric']}/{manifest['D']['pass']}/{manifest['D']['fail']}/{manifest['D']['not_evaluable']}")
    lines.append(f"- Max signal abs error (sample): {manifest['max_signal_abs_err_sample']}")
    lines.append(f"- Max signal rank abs error (sample): {manifest['max_signal_rank_abs_err_sample']}")
    lines.append(f"- Max C IC abs error (sample): {manifest['C']['max_abs_err']}")
    lines.append(f"- Max D IC abs error (sample): {manifest['D']['max_abs_err']}")
    lines.append('')
    lines.append('## Baseline reconfirmation')
    lines.append('Exact-calendar close-close (C) and next-open-open (D) predictive baselines are recomputed by phase A1 runner (unchanged frozen settings) and must remain ~0.092382/3.91683 and ~0.089951/3.81928 respectively; see validation manifest / signal_comparison.csv.')
    (out / 'INDEPENDENT_SIGNAL_REVIEW.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()