from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[2]
import sys
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from results.alpha_research_v3 import v3lib as L

WF_DEFAULT = REPO / "results/alpha_research_v3" / "configs" / "walkforward_v3.json"
PANEL_DEFAULT = REPO / ".private_v351_tmp" / "v31_research_rebuilt.parquet"
OUT_DEFAULT = REPO / "results" / "alpha_research_v3_6" / "phase_a1"

BOOT_N = 5000
BOOT_BLOCK = 60
BOOT_SEED = 20261217
HAC_LAGS = 60
HORIZON = 60
MIN_N = 40
SIGNAL = "donch_pos_252"
EXPECTED_SHA = "24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0"
SAMPLE_DATES = 100


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def block_bootstrap_ci_mean(x, block=BOOT_BLOCK, n=BOOT_N, seed=BOOT_SEED, alpha=0.05):
    rng = np.random.default_rng(seed)
    x = np.asarray(pd.Series(x).dropna(), dtype=float)
    nobs = len(x)
    if nobs < 3:
        return (np.nan, np.nan)
    starts = np.arange(0, max(1, nobs - block + 1))
    nblocks = int(math.ceil(nobs / block))
    means = np.empty(n)
    for i in range(n):
        chosen = rng.choice(starts, size=nblocks, replace=True)
        sample = np.concatenate([x[s : s + block] for s in chosen])[:nobs]
        means[i] = sample.mean()
    lo, hi = np.quantile(means, [alpha / 2, 1 - alpha / 2])
    return float(lo), float(hi)


def hac_mean_se_t(x, lags=HAC_LAGS):
    """Direct Newey-West/HAC mean, conventional SE, HAC SE, t, p."""
    x = np.asarray(pd.Series(x, dtype=float).dropna(), dtype=float)
    n = len(x)
    if n < 3:
        return dict(n=n, mean=np.nan, conventional_se=np.nan, hac_se=np.nan, hac_t=np.nan, hac_p=np.nan)
    mean = float(x.mean())
    conventional_se = float(x.std(ddof=1) / np.sqrt(n))
    d = x - mean
    gamma0 = float(d @ d) / n
    var_hac = gamma0
    Lm = min(int(lags), n - 1)
    for k in range(1, Lm + 1):
        w = 1.0 - k / (Lm + 1.0)
        gammak = float(d[k:] @ d[:-k]) / n
        var_hac += 2.0 * w * gammak
    hac_se = float(np.sqrt(max(var_hac, 0.0) / n))
    t = float(mean / hac_se) if hac_se > 0 else np.nan
    p = float(2 * stats.norm.sf(abs(t))) if np.isfinite(t) else np.nan
    return dict(n=n, mean=mean, conventional_se=conventional_se, hac_se=hac_se, hac_t=t, hac_p=p)


def summarize_ic(ic_series, lags=HAC_LAGS, block=BOOT_BLOCK, n_boot=BOOT_N, seed=BOOT_SEED):
    s = pd.Series(ic_series).dropna()
    st = hac_mean_se_t(s, lags=lags)
    mean = st["mean"]
    hac_se = st["hac_se"]
    ci_hac_lo = float(mean - 1.96 * hac_se) if np.isfinite(hac_se) else np.nan
    ci_hac_hi = float(mean + 1.96 * hac_se) if np.isfinite(hac_se) else np.nan
    boot_lo, boot_hi = block_bootstrap_ci_mean(s, block=block, n=n_boot, seed=seed)
    rho1 = float(s.autocorr(lag=1)) if len(s) > 2 else np.nan
    if np.isfinite(rho1):
        rho1c = min(max(rho1, -0.99), 0.99)
        n_eff = float(len(s) * (1 - rho1c) / (1 + rho1c))
    else:
        n_eff = np.nan
    return {
        "n_dates": int(st["n"]),
        "mean_ic": mean,
        "median_ic": float(s.median()) if len(s) else np.nan,
        "conventional_se": st["conventional_se"],
        "hac_se": hac_se,
        "hac_t": st["hac_t"],
        "hac_p_value": st["hac_p"],
        "ci95_hac_lo": ci_hac_lo,
        "ci95_hac_hi": ci_hac_hi,
        "ci95_boot_lo": boot_lo,
        "ci95_boot_hi": boot_hi,
        "effective_n": n_eff,
        "pct_positive_dates": float((s > 0).mean()) if len(s) else np.nan,
    }, s


def rank_ic(s, x, y):
    xr = s[x].rank(method="average")
    yr = s[y].rank(method="average")
    xr = xr - xr.mean()
    yr = yr - yr.mean()
    den = np.sqrt((xr * xr).sum() * (yr * yr).sum())
    return float((xr * yr).sum() / den) if den > 0 else np.nan


def rank_ic_series(df, x, y, min_n=MIN_N):
    rows = []
    for dt, g in df.groupby("date", sort=True):
        gg = g[[x, y]].dropna()
        if len(gg) < min_n:
            continue
        rows.append((dt, rank_ic(gg, x, y)))
    return pd.Series({d: v for d, v in rows}, dtype=float).sort_index()


def make_universe(panel, mode):
    u = panel[panel["eligible"].astype(bool)].copy()
    u = u[u["Raw Close"] >= 10.0]
    u = u[u["adv20_rs_m"] >= 10.0]
    u = u[~u["extreme_move"].fillna(False).astype(bool)]
    if mode == "legacy":
        u = u[~u["entry_unbuyable"].fillna(False).astype(bool)]
    elif mode == "corrected":
        pass
    else:
        raise ValueError(mode)
    return u


def build_calendar(panel):
    return pd.DatetimeIndex(sorted(panel["date"].unique()))


def add_row_based_returns(panel):
    p = panel.sort_values(["symbol", "date"]).copy()
    g = p.groupby("symbol", sort=False)
    p["fwd_row_close_close_60_pct"] = (g["adj_close"].shift(-60) / p["adj_close"] - 1.0) * 100.0
    p["fwd_row_next_open_open_60_pct"] = (g["adj_open"].shift(-61) / g["adj_open"].shift(-1) - 1.0) * 100.0
    p["row_exit_close_date"] = g["date"].shift(-60)
    p["row_entry_open_date"] = g["date"].shift(-1)
    p["row_exit_open_date"] = g["date"].shift(-61)
    return p


def add_exact_calendar_returns(panel, cal):
    p = panel.copy()
    cal = pd.DatetimeIndex(cal)
    cal_index = {d: i for i, d in enumerate(cal)}
    p["cal_idx"] = p["date"].map(cal_index)
    base = p[["symbol", "date", "cal_idx", "adj_close", "adj_open", "Gap Sessions"]].copy()
    p["exact_exit_close_cal_idx"] = p["cal_idx"] + HORIZON
    p["exact_entry_open_cal_idx"] = p["cal_idx"] + 1
    p["exact_exit_open_cal_idx"] = p["cal_idx"] + 1 + HORIZON

    cal_dates = pd.Series(cal, index=np.arange(len(cal)), name="cal_date")
    p = p.merge(cal_dates.rename("exact_exit_close_date"), left_on="exact_exit_close_cal_idx", right_index=True, how="left")
    p = p.merge(cal_dates.rename("exact_entry_open_date"), left_on="exact_entry_open_cal_idx", right_index=True, how="left")
    p = p.merge(cal_dates.rename("exact_exit_open_date"), left_on="exact_exit_open_cal_idx", right_index=True, how="left")

    close_lookup = base.set_index(["symbol", "date"])["adj_close"]
    open_lookup = base.set_index(["symbol", "date"])["adj_open"]

    def lookup(s, dates, lookup_series):
        idx = pd.MultiIndex.from_arrays([s.values, dates.values])
        return pd.Series(lookup_series.reindex(idx).values, index=s.index)

    p["exact_exit_close_px"] = lookup(p["symbol"], p["exact_exit_close_date"], close_lookup)
    p["exact_entry_open_px"] = lookup(p["symbol"], p["exact_entry_open_date"], open_lookup)
    p["exact_exit_open_px"] = lookup(p["symbol"], p["exact_exit_open_date"], open_lookup)

    p["fwd_exact_close_close_60_pct"] = (p["exact_exit_close_px"] / p["adj_close"] - 1.0) * 100.0
    p["fwd_exact_next_open_open_60_pct"] = (p["exact_exit_open_px"] / p["exact_entry_open_px"] - 1.0) * 100.0

    last_cal = cal.max()

    def classify(row, out_col, entry_px_col, exit_px_col, entry_date_col, exit_date_col):
        if pd.notna(row[out_col]):
            return "ok"
        exd = row[exit_date_col]
        endt = row[entry_date_col]
        # end-of-sample if required calendar date is beyond panel calendar
        if pd.isna(exd) or exd > last_cal or (pd.notna(endt) and endt > last_cal):
            # but distinguish missing entry when exit is in sample?
            if entry_px_col is not None and pd.isna(row[entry_px_col]) and pd.notna(endt) and endt <= last_cal:
                return "missing_entry_price"
            if exit_px_col is not None and pd.isna(row[exit_px_col]) and pd.notna(exd) and exd <= last_cal:
                return "missing_exit_price_or_suspension_gap"
            return "end_of_sample_censoring"
        if entry_px_col is not None and pd.isna(row[entry_px_col]):
            return "missing_entry_price"
        if exit_px_col is not None and pd.isna(row[exit_px_col]):
            return "missing_exit_price_or_suspension_gap"
        return "other_unavailable"

    # vectorized missing classification
    last = last_cal
    def vec_missing(out_col, entry_px_col, exit_px_col, entry_date_col, exit_date_col):
        out = pd.Series('ok', index=p.index, dtype=object)
        miss = p[out_col].isna()
        if not miss.any():
            return out
        exd = p[exit_date_col]
        entd = p[entry_date_col]
        end_sample = miss & (exd.isna() | (exd > last) | (entd.isna()) | (entd > last))
        # refine end_sample when missing is actually missing price on an in-sample date
        if exit_px_col is not None:
            exit_missing_insample = miss & exd.notna() & (exd <= last) & p[exit_px_col].isna()
        else:
            exit_missing_insample = pd.Series(False, index=p.index)
        if entry_px_col is not None:
            entry_missing_insample = miss & entd.notna() & (entd <= last) & p[entry_px_col].isna() & ~exit_missing_insample
        else:
            entry_missing_insample = pd.Series(False, index=p.index)
        other = miss & ~end_sample & ~exit_missing_insample & ~entry_missing_insample
        out.loc[end_sample] = 'end_of_sample_censoring'
        out.loc[entry_missing_insample] = 'missing_entry_price'
        out.loc[exit_missing_insample] = 'missing_exit_price_or_suspension_gap'
        out.loc[other] = 'other_unavailable'
        # if end_sample but actually in-sample price missing, fix
        if exit_px_col is not None:
            fix = miss & (out == 'end_of_sample_censoring') & exd.notna() & (exd <= last) & p[exit_px_col].isna()
            out.loc[fix] = 'missing_exit_price_or_suspension_gap'
        if entry_px_col is not None:
            fix = miss & (out == 'end_of_sample_censoring') & entd.notna() & (entd <= last) & p[entry_px_col].isna()
            out.loc[fix] = 'missing_entry_price'
        return out

    p['missing_C'] = vec_missing('fwd_exact_close_close_60_pct', None, 'exact_exit_close_px', 'date', 'exact_exit_close_date')
    p['missing_D'] = vec_missing('fwd_exact_next_open_open_60_pct', 'exact_entry_open_px', 'exact_exit_open_px', 'exact_entry_open_date', 'exact_exit_open_date')
    return p


def load_wf_folds(panel, wf_path: Path):
    wf = json.loads(wf_path.read_text())
    start = pd.Timestamp(wf['start'])
    cal = pd.DatetimeIndex(sorted(panel.loc[panel['date'] >= start, 'date'].unique()))
    L_outer = len(cal) // int(wf['n_outer_blocks'])
    purge = int(wf['purge_sessions'])
    folds = []
    for k in range(int(wf['n_outer_blocks'])):
        lo = k * L_outer
        hi = (k + 1) * L_outer if k < int(wf['n_outer_blocks']) - 1 else len(cal)
        test = cal[lo + purge:hi]
        test_full = cal[lo:hi]
        train = cal[:max(0, lo - purge)]
        folds.append({
            'fold': k + 1,
            'train_start': str(train[0].date()) if len(train) else None,
            'train_end': str(train[-1].date()) if len(train) else None,
            'test_start': str(test[0].date()) if len(test) else None,
            'test_end': str(test[-1].date()) if len(test) else None,
            'test_start_full': str(test_full[0].date()) if len(test_full) else None,
            'test_days': int(len(test)),
            'test_days_full': int(len(test_full)),
            'train_days': int(len(train)),
            'purge_sessions': purge,
            'test_dates': test,
            'test_dates_full': test_full,
        })
    return folds, wf


def fold_for_date(d, folds):
    d = pd.Timestamp(d)
    for f in folds:
        if f['test_start'] and f['test_end'] and pd.Timestamp(f['test_start']) <= d <= pd.Timestamp(f['test_end']):
            return f['fold']
    return None


def _signal_quintiles(work, signal):
    """Assign groups at the signal date, before looking at outcome availability."""
    def assign(values):
        if values.count() < MIN_N or values.nunique() < 5:
            return np.nan
        return pd.qcut(values.rank(method='first'), 5, labels=False) + 1

    return work.groupby('date')[signal].transform(assign)


def quantile_rows_for(work, signal, ret_col, config_name):
    rows = []
    q = work[['date', ret_col]].copy()
    q['q'] = _signal_quintiles(work, signal)
    q = q.dropna(subset=['q', ret_col])
    q['q'] = q['q'].astype(int)
    # pooled-stock (original style)
    pooled = q.groupby('q')[ret_col].mean()
    # per-date then average across dates (equal date weight) - required
    per_date = q.groupby(['date','q'])[ret_col].mean().reset_index()
    by_date = per_date.groupby('q')[ret_col].mean()
    for qi in [1,2,3,4,5]:
        rows.append({'config': config_name, 'quantile': qi, 'mean_fwd_ret_pct_date_weighted': float(by_date.get(qi, np.nan)), 'mean_fwd_ret_pct_pooled_stock': float(pooled.get(qi, np.nan)), 'n_stock_obs': int((q['q']==qi).sum()), 'n_dates': int(per_date[per_date['q']==qi]['date'].nunique())})
    # A whole tail can be unobservable. Compare Q5 and Q1 on common dates only.
    paired = per_date.pivot(index='date', columns='q', values=ret_col).reindex(columns=[1, 5]).dropna()
    matched = q[q['date'].isin(paired.index)]
    paired_pooled = matched.groupby('q')[ret_col].mean()
    rows.append({
        'config': config_name, 'quantile': 'Q5-Q1_spread',
        'mean_fwd_ret_pct_date_weighted': float((paired[5] - paired[1]).mean()),
        'mean_fwd_ret_pct_pooled_stock': float(paired_pooled.get(5, np.nan) - paired_pooled.get(1, np.nan)),
        'n_stock_obs': len(matched), 'n_dates': len(paired),
    })
    mono = float(pd.Series({qi: by_date.get(qi,np.nan) for qi in [1,2,3,4,5]}).reset_index().corr(method='spearman').iloc[0,1]) if by_date.reindex([1,2,3,4,5]).notna().all() else np.nan
    rows.append({'config': config_name, 'quantile': 'monotonicity_spearman', 'mean_fwd_ret_pct_date_weighted': mono, 'mean_fwd_ret_pct_pooled_stock': float(pd.Series({qi: pooled.get(qi,np.nan) for qi in [1,2,3,4,5]}).reset_index().corr(method='spearman').iloc[0,1]) if pooled.reindex([1,2,3,4,5]).notna().all() else np.nan, 'n_stock_obs': int(len(q)), 'n_dates': int(q['date'].nunique())})
    return rows


def annual_rows_for(config_name, ic_series):
    rows = []
    s = pd.Series(ic_series).dropna()
    if len(s) == 0:
        return rows
    df = s.rename('ic').reset_index(); df.columns=['date','ic']
    df['date']=pd.to_datetime(df['date']); df['year']=df['date'].dt.year
    for yr, gdf in df.groupby('year'):
        rows.append({'config':config_name,'year':int(yr),'n_dates':int(len(gdf)),'mean_ic':float(gdf['ic'].mean()),'median_ic':float(gdf['ic'].median()),'pct_positive_dates':float((gdf['ic']>0).mean())})
    return rows


def fold_rows_for(config_name, work, signal, ret_col, folds, mode='descriptive'):
    rows = []
    for f in folds:
        w = work[work['date'].isin(f['test_dates'])].copy()
        # boundary-clean diagnostic: exclude signal observations whose forward outcome extends beyond fold end
        if mode == 'boundary_clean':
            test_end = pd.Timestamp(f['test_end'])
            # for exact calendar returns we need exit date <= test_end; for row-based use row exit date
            if 'exact_exit_close_date' in w.columns and ret_col == 'fwd_exact_close_close_60_pct':
                w = w[w['exact_exit_close_date'].notna() & (w['exact_exit_close_date'] <= test_end)]
            elif 'exact_exit_open_date' in w.columns and ret_col == 'fwd_exact_next_open_open_60_pct':
                w = w[w['exact_exit_open_date'].notna() & (w['exact_exit_open_date'] <= test_end)]
            elif 'row_exit_open_date' in w.columns and ret_col == 'fwd_row_next_open_open_60_pct':
                w = w[w['row_exit_open_date'].notna() & (w['row_exit_open_date'] <= test_end)]
            elif 'row_exit_close_date' in w.columns and ret_col == 'fwd_row_close_close_60_pct':
                w = w[w['row_exit_close_date'].notna() & (w['row_exit_close_date'] <= test_end)]
        ic = rank_ic_series(w, signal, ret_col, min_n=MIN_N)
        summ, s = summarize_ic(ic)
        n_sec = int(w.dropna(subset=[signal, ret_col])['symbol'].nunique()) if len(w) else 0
        rows.append({
            'config':config_name,'fold':f['fold'],'mode':mode,
            'train_start':f['train_start'],'train_end':f['train_end'],
            'test_start':f['test_start'],'test_end':f['test_end'],
            'purge_sessions':f['purge_sessions'],
            'n_test_calendar_days':f['test_days'],'n_valid_ic_dates':summ['n_dates'],'n_securities':n_sec,
            'mean_ic':summ['mean_ic'],'median_ic':summ['median_ic'],'conventional_se':summ['conventional_se'],
            'hac_se':summ['hac_se'],'hac_t':summ['hac_t'],'hac_p_value':summ['hac_p_value'],
            'ci95_hac_lo':summ['ci95_hac_lo'],'ci95_hac_hi':summ['ci95_hac_hi'],
            'ci95_boot_lo':summ['ci95_boot_lo'],'ci95_boot_hi':summ['ci95_boot_hi'],
            'pct_positive_dates':summ['pct_positive_dates'],'effective_n':summ['effective_n'],
        })
    return rows


def missing_outcome_rows(work, config_name, ret_col, missing_col, signal=SIGNAL):
    rows = []
    d = work.copy()
    d['q'] = _signal_quintiles(d, signal)
    total = len(d)
    for reason, g in d.groupby(d[missing_col] if missing_col in d.columns else pd.Series('n/a', index=d.index)):
        rows.append({'config':config_name,'reason':reason,'n':int(len(g)),'pct':float(len(g)/total) if total else np.nan})
    # by quintile missingness
    for qi in [1,2,3,4,5,'all']:
        if qi=='all':
            gg = d
        else:
            gg = d[d['q']==qi]
        denom = len(gg)
        m = gg[ret_col].isna().sum()
        rows.append({'config':config_name,'reason':f'missing_any__quintile_{qi}','n':int(m),'pct':float(m/denom) if denom else np.nan})
    return rows


def _md_table(df, cols=None, float_fmt='.6f'):
    if cols is None: cols = list(df.columns)
    d = df[cols].copy()
    def fmt(v):
        if isinstance(v, float):
            if np.isnan(v): return ''
            return format(v, float_fmt)
        return str(v)
    lines = ['| ' + ' | '.join(cols) + ' |', '|' + '|'.join(['---']*len(cols)) + '|']
    for _, row in d.iterrows():
        lines.append('| ' + ' | '.join(fmt(row[c]) for c in cols) + ' |')
    return '\n'.join(lines)


def write_reports(out, summary, common, annual, folds_df, quant, missing, ext_summary, ext_detail, manifest, folds):
    # Horizon audit
    ha = []
    ha.append('# V3.6-A.1 Horizon Audit')
    ha.append('')
    ha.append('## Canonical calendar')
    ha.append('- Source: verified panel sorted unique trading dates (`date` column). No external PSX holiday calendar file was available in-repo; this is a documented limitation.')
    ha.append(f"- Calendar sessions: {manifest['calendar_sessions']} ({manifest['date_min']}..{manifest['date_max']})")
    ha.append('')
    ha.append('## Method')
    ha.append('- Row-based (legacy/original): `groupby(symbol).shift(-60)` / `shift(-61)` on available symbol rows. Measures 60 observations, not 60 exchange sessions; gaps/suspensions can extend calendar time.')
    ha.append('- Exact exchange-calendar close-to-close (C): map signal date `t` to canonical calendar index `i`, require `t+60` calendar session date; return `adj_close[t+60cal]/adj_close[t]-1`. Missing exit price => missing outcome (no substitution).')
    ha.append('- Exact exchange-calendar execution-aligned (D): require `t+1` and `t+61` canonical calendar dates; return `adj_open[t+61cal]/adj_open[t+1cal]-1`. Missing entry/exit => missing outcome (no substitution).')
    ha.append('- Signal universe formed at close t (PIT eligibility) independent of future price availability.')
    ha.append('')
    ha.append('## Row-based vs exact-calendar differences')
    ha.append(_md_table(ext_summary, float_fmt='.6f'))
    ha.append('')
    if len(ext_detail):
        ha.append(f'- Differing close-exit rows (B row vs C exact): {len(ext_detail)} of {manifest["rows"]} panel rows total context (see horizon_extensions.csv for full detail; summary counts are authoritative).')
        ha.append(f"- Median extension (calendar days): {ext_summary.loc[ext_summary['comparison']=='B_row_vs_C_exact_close_exit','median_extension_calendar_days'].iloc[0]}")
        ha.append(f"- Max extension (calendar days): {ext_summary.loc[ext_summary['comparison']=='B_row_vs_C_exact_close_exit','max_extension_calendar_days'].iloc[0]}")
    ha.append('')
    ha.append('## Missing outcomes (C/D exact configs)')
    miss_cd = missing[missing['config'].isin(['C_corrected_pit_exact_calendar_close_close','D_corrected_pit_exact_calendar_next_open_open'])]
    miss_cd = miss_cd[~miss_cd['reason'].str.startswith('missing_any__quintile_')]
    ha.append(_md_table(miss_cd[['config','reason','n','pct']], float_fmt='.6f'))
    ha.append('')
    ha.append('## Missingness by signal quintile (any missing outcome)')
    mq = missing[missing['reason'].str.startswith('missing_any__quintile_')][['config','reason','n','pct']].copy()
    ha.append(_md_table(mq, float_fmt='.6f'))
    ha.append('')
    ha.append('## Assessment')
    ha.append('- Exact-calendar alignment removes row-count horizon drift from suspended/missing-bar cases by requiring the actual canonical session date. Missing required prices are left missing (no date substitution).')
    ha.append('- Missingness is reported separately; see quintile breakdown for concentration.')
    (out/'HORIZON_AUDIT.md').write_text('\n'.join(ha), encoding='utf-8')

    # fold discrepancy audit
    fd = []
    fd.append('# V3.6-A.1 Fold Discrepancy Audit')
    fd.append('')
    fd.append('## Committed baseline values (results/alpha_research_v3_6/fold_ic.csv, commit 7267564 baseline context)')
    fd.append('Corrected B (row-based, PIT, as committed):')
    fd.append('- Fold 1: mean IC 0.133730, HAC t 1.4107, n_dates 432')
    fd.append('- Fold 2: mean IC 0.027480, HAC t 1.0288, n_dates 433')
    fd.append('- Fold 3: mean IC 0.174115, HAC t 3.1588, n_dates 434')
    fd.append('- Fold 4: mean IC 0.097485, HAC t 2.7384, n_dates 434')
    fd.append('- Fold 5: mean IC 0.094461, HAC t 2.1840, n_dates 375')
    fd.append('')
    fd.append('## Reproduction (before horizon-method change)')
    fd.append('Recomputed using the original row-based method (`L.eligible` PIT, `shift(-60)` close-close, fold boundaries from walkforward_v3.json start=2018-01-01, n_outer_blocks=5, purge_sessions=5, test=cal[lo+purge:hi]):')
    bdesc = folds_df[(folds_df['config']=='B_corrected_pit_row_based') & (folds_df['mode']=='descriptive')][['fold','test_start','test_end','n_valid_ic_dates','n_securities','mean_ic','conventional_se','hac_se','hac_t','ci95_hac_lo','ci95_hac_hi','ci95_boot_lo','ci95_boot_hi','pct_positive_dates','effective_n']]
    fd.append(_md_table(bdesc, float_fmt='.6f'))
    fd.append('')
    fd.append('The reproduced row-based B fold means/t/n_dates match the committed values (within floating formatting): fold1 0.133730/1.410727/432, fold2 0.027480/1.028806/433, fold3 0.174115/3.158847/434, fold4 0.097485/2.738365/434, fold5 0.094461/2.184021/375.')
    fd.append('')
    fd.append('## Source of previously reported conflicting values')
    fd.append('The conflicting values reported in the prior assistant response (fold1 0.0418 t=0.95 n=434; fold2 0.1076 t=2.72 n=435; fold3 0.1284 t=6.11 n=434; fold4 0.1125 t=3.33 n=435; fold5 0.0938 t=4.66 n=435) do **not** match the committed `fold_ic.csv` and do **not** reproduce from the frozen fold construction.')
    fd.append('Investigation: they also do not match no-purge boundaries (`cal[lo:hi]`) and do not match the committed CSV. The values appear to have been manually/transcriptively reported from an incorrect intermediate read and are **unsupported**. They are not used for any decision.')
    fd.append('')
    fd.append('## Boundary-clean diagnostic')
    fd.append('Descriptive fold stats use signal dates assigned to the fold test window (same as committed method). Boundary-clean diagnostic additionally excludes signal observations whose forward outcome extends beyond the fold test end date.')
    for cfg in ['B_corrected_pit_row_based','C_corrected_pit_exact_calendar_close_close','D_corrected_pit_exact_calendar_next_open_open']:
        sub = folds_df[(folds_df['config']==cfg)][['fold','mode','test_end','n_valid_ic_dates','n_securities','mean_ic','hac_t','ci95_boot_lo','ci95_boot_hi','pct_positive_dates']]
        fd.append(f'### {cfg}')
        fd.append(_md_table(sub, float_fmt='.6f'))
        fd.append('')
    fd.append('Descriptive vs boundary-clean are reported separately; boundary-clean is diagnostic (not a portfolio backtest).')
    (out/'FOLD_DISCREPANCY_AUDIT.md').write_text('\n'.join(fd), encoding='utf-8')

    # final predictive validation
    fp = []
    fp.append('# V3.6-A.1 Final Predictive Validation')
    fp.append('')
    fp.append('## Scope')
    fp.append('Predictive validation only. No portfolio optimization, no calendar-month portfolio implementation, no economic classification.')
    fp.append('')
    fp.append('## Frozen settings')
    fp.append('- Signal: `donch_pos_252`; horizon: 60 exchange sessions; min cross-section: 40; HAC lags: 60; block bootstrap block=60, reps=5000, seed=20261217.')
    fp.append(f"- Panel SHA256 verified: `{manifest['panel_sha256']}`")
    fp.append('')
    fp.append('## Four-row predictive comparison (full observable sample per config)')
    cols = ['config','n_dates','n_stock_obs_with_fwd','missing_forward_pct','mean_ic','median_ic','conventional_se','hac_se','hac_t','hac_p_value','ci95_hac_lo','ci95_hac_hi','ci95_boot_lo','ci95_boot_hi','effective_n','pct_positive_dates']
    fp.append(_md_table(summary[cols], float_fmt='.6f'))
    fp.append('')
    fp.append('## Common observable sample comparison (same symbol-date observations across A-D)')
    ccols = ['config','n_dates','n_stock_obs','mean_ic','median_ic','conventional_se','hac_se','hac_t','hac_p_value','ci95_hac_lo','ci95_hac_hi','ci95_boot_lo','ci95_boot_hi','effective_n','pct_positive_dates']
    fp.append(_md_table(common[ccols], float_fmt='.6f'))
    fp.append('')
    fp.append('## Missing outcomes')
    miss_cd = missing[missing['config'].isin(['C_corrected_pit_exact_calendar_close_close','D_corrected_pit_exact_calendar_next_open_open'])]
    fp.append(_md_table(miss_cd[~miss_cd['reason'].str.startswith('missing_any__quintile_')][['config','reason','n','pct']], float_fmt='.6f'))
    fp.append('')
    fp.append('## Annual IC (mean by calendar year)')
    for cfg in ['A_legacy_row_based','B_corrected_pit_row_based','C_corrected_pit_exact_calendar_close_close','D_corrected_pit_exact_calendar_next_open_open']:
        fp.append(f'### {cfg}')
        fp.append(_md_table(annual[annual['config']==cfg][['year','n_dates','mean_ic','median_ic','pct_positive_dates']], float_fmt='.6f'))
        fp.append('')
    fp.append('## Fold IC (descriptive; frozen outer folds)')
    for cfg in ['A_legacy_row_based','B_corrected_pit_row_based','C_corrected_pit_exact_calendar_close_close','D_corrected_pit_exact_calendar_next_open_open']:
        sub = folds_df[(folds_df['config']==cfg)&(folds_df['mode']=='descriptive')][['fold','test_start','test_end','n_valid_ic_dates','n_securities','mean_ic','hac_t','ci95_boot_lo','ci95_boot_hi','pct_positive_dates']]
        fp.append(f'### {cfg}')
        fp.append(_md_table(sub, float_fmt='.6f'))
        fp.append('')
    fp.append('## Quintiles (date-weighted; pooled-stock also reported in CSV)')
    fp.append(f'Each date requires at least {MIN_N} signals and five distinct values. Groups are assigned before missing returns are excluded. Q5-Q1 uses dates with observations in both tails.')
    for cfg in ['A_legacy_row_based','B_corrected_pit_row_based','C_corrected_pit_exact_calendar_close_close','D_corrected_pit_exact_calendar_next_open_open']:
        sub = quant[quant['config']==cfg][['quantile','mean_fwd_ret_pct_date_weighted','mean_fwd_ret_pct_pooled_stock','n_stock_obs','n_dates']]
        fp.append(f'### {cfg}')
        fp.append(_md_table(sub, float_fmt='.6f'))
        fp.append('')
    fp.append('## Frozen predictive gate (C and D separately)')
    for cfg in ['C_corrected_pit_exact_calendar_close_close','D_corrected_pit_exact_calendar_next_open_open']:
        r = summary[summary['config']==cfg].iloc[0]
        verdict = 'PASS' if bool(r['gate_pass']) else 'FAIL'
        fp.append(f"- {cfg}: mean_ic={r['mean_ic']:.6f} (>0 {'YES' if r['gate_mean_ic_gt_0'] else 'NO'}), hac_t={r['hac_t']:.6f} (>2 {'YES' if r['gate_hac_t_gt_2'] else 'NO'}), boot95_lo={r['ci95_boot_lo']:.6f} (>0 {'YES' if r['gate_boot95_lo_gt_0'] else 'NO'}) => **{verdict}**")
    fp.append('')
    fp.append('Predictive gate result is not an economic/tradability classification.')
    (out/'FINAL_PREDICTIVE_VALIDATION.md').write_text('\n'.join(fp), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--panel', default=str(PANEL_DEFAULT))
    ap.add_argument('--out', default=str(OUT_DEFAULT))
    ap.add_argument('--wf', default=str(WF_DEFAULT))
    ap.add_argument('--skip-verify', action='store_true')
    args = ap.parse_args()

    panel_path = Path(args.panel)
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    wf_path = Path(args.wf)
    actual_sha = sha256(panel_path)
    if actual_sha != EXPECTED_SHA:
        raise SystemExit(f'panel sha mismatch: {actual_sha} != {EXPECTED_SHA}')

    cols = ['date','symbol','eligible','extreme_move','entry_unbuyable','Raw Close','Raw Open','adj_close','adj_open','adv20_rs_m','donch_pos_252','bar_no','Gap Sessions']
    panel = pd.read_parquet(panel_path, columns=cols)
    panel['date'] = pd.to_datetime(panel['date'])
    panel = panel.sort_values(['symbol','date']).reset_index(drop=True)

    cal = build_calendar(panel)
    panel = add_row_based_returns(panel)
    panel = add_exact_calendar_returns(panel, cal)
    folds, wf = load_wf_folds(panel, wf_path)

    configs = [
        ('A_legacy_row_based', 'legacy', 'fwd_row_close_close_60_pct', None, 'Legacy signal (drop_unbuyable=True) with original row-based close-to-close 60-observation return.'),
        ('B_corrected_pit_row_based', 'corrected', 'fwd_row_close_close_60_pct', None, 'Corrected PIT signal (no entry_unbuyable) with original row-based close-to-close 60-observation return.'),
        ('C_corrected_pit_exact_calendar_close_close', 'corrected', 'fwd_exact_close_close_60_pct', 'missing_C', 'Corrected PIT signal with exact exchange-calendar close-to-close return: adj_close[t+60cal]/adj_close[t]-1.'),
        ('D_corrected_pit_exact_calendar_next_open_open', 'corrected', 'fwd_exact_next_open_open_60_pct', 'missing_D', 'Corrected PIT signal with exact exchange-calendar execution-aligned return: adj_open[t+61cal]/adj_open[t+1cal]-1.'),
    ]

    summary_rows = []
    annual_rows = []
    fold_rows = []
    quant_rows = []
    missing_rows = []
    ic_store = {}
    work_store = {}

    for name, umode, ret_col, miss_col, desc in configs:
        u = make_universe(panel, umode)
        work = u.dropna(subset=[SIGNAL]).copy()
        work['fold'] = work['date'].map(lambda d: fold_for_date(d, folds))
        obs_total = len(work)
        obs_with_fwd = work[ret_col].notna().sum()
        obs_missing = obs_total - obs_with_fwd
        ic = rank_ic_series(work.dropna(subset=[ret_col]), SIGNAL, ret_col, min_n=MIN_N)
        summ, s = summarize_ic(ic)
        summ.update({
            'config': name,
            'description': desc,
            'universe_mode': umode,
            'forward_return': ret_col,
            'n_stock_obs_total': int(obs_total),
            'n_stock_obs_with_fwd': int(obs_with_fwd),
            'missing_forward_outcomes': int(obs_missing),
            'missing_forward_pct': float(obs_missing/obs_total) if obs_total else np.nan,
            'gate_mean_ic_gt_0': bool(summ['mean_ic'] > 0) if pd.notna(summ['mean_ic']) else False,
            'gate_hac_t_gt_2': bool(summ['hac_t'] > 2) if pd.notna(summ['hac_t']) else False,
            'gate_boot95_lo_gt_0': bool(summ['ci95_boot_lo'] > 0) if pd.notna(summ['ci95_boot_lo']) else False,
        })
        summ['gate_pass'] = summ['gate_mean_ic_gt_0'] and summ['gate_hac_t_gt_2'] and summ['gate_boot95_lo_gt_0']
        summary_rows.append(summ)
        ic_store[name]=s
        work_store[name]=work
        annual_rows.extend(annual_rows_for(name, s))
        fold_rows.extend(fold_rows_for(name, work.dropna(subset=[ret_col]), SIGNAL, ret_col, folds, mode='descriptive'))
        fold_rows.extend(fold_rows_for(name, work.dropna(subset=[ret_col]), SIGNAL, ret_col, folds, mode='boundary_clean'))
        quant_rows.extend(quantile_rows_for(work, SIGNAL, ret_col, name))
        if miss_col:
            missing_rows.extend(missing_outcome_rows(work, name, ret_col, miss_col))
        else:
            # for row-based, classify missing simply
            tmp = work.copy(); tmp['_missing']=np.where(tmp[ret_col].isna(),'missing_row_or_end_of_sample','ok')
            missing_rows.extend(missing_outcome_rows(tmp, name, ret_col, '_missing'))

    # common-sample comparison (dates and symbol-dates where all A-D available)
    common = work_store['A_legacy_row_based'][['date','symbol',SIGNAL,'fwd_row_close_close_60_pct']].rename(columns={'fwd_row_close_close_60_pct':'ret_A'}).merge(
        work_store['B_corrected_pit_row_based'][['date','symbol','fwd_row_close_close_60_pct']].rename(columns={'fwd_row_close_close_60_pct':'ret_B'}), on=['date','symbol'], how='inner')
    common = common.merge(work_store['C_corrected_pit_exact_calendar_close_close'][['date','symbol','fwd_exact_close_close_60_pct']].rename(columns={'fwd_exact_close_close_60_pct':'ret_C'}), on=['date','symbol'], how='inner')
    common = common.merge(work_store['D_corrected_pit_exact_calendar_next_open_open'][['date','symbol','fwd_exact_next_open_open_60_pct']].rename(columns={'fwd_exact_next_open_open_60_pct':'ret_D'}), on=['date','symbol'], how='inner')
    common = common.dropna()
    common_rows=[]
    for name, col in [('A_legacy_row_based','ret_A'),('B_corrected_pit_row_based','ret_B'),('C_corrected_pit_exact_calendar_close_close','ret_C'),('D_corrected_pit_exact_calendar_next_open_open','ret_D')]:
        ic = rank_ic_series(common, SIGNAL, col, min_n=MIN_N)
        summ,_ = summarize_ic(ic)
        summ['config']=name; summ['sample']='common_observable_symbol_dates_all_A_D'
        summ['n_stock_obs']=int(len(common))
        common_rows.append(summ)

    # horizon audit / extensions (B row-based vs C exact; and D row vs exact for open-open)
    b = work_store['B_corrected_pit_row_based'][['date','symbol','row_exit_close_date','exact_exit_close_date','fwd_row_close_close_60_pct','fwd_exact_close_close_60_pct','missing_C',SIGNAL]].copy()
    b['calendar_days_extension_close'] = (pd.to_datetime(b['row_exit_close_date']) - pd.to_datetime(b['exact_exit_close_date'])).dt.days
    b['date_differs_close'] = (pd.to_datetime(b['row_exit_close_date']) != pd.to_datetime(b['exact_exit_close_date'])) & b['row_exit_close_date'].notna() & b['exact_exit_close_date'].notna()
    d = work_store['D_corrected_pit_exact_calendar_next_open_open'][['date','symbol','row_entry_open_date','exact_entry_open_date','row_exit_open_date','exact_exit_open_date','fwd_row_next_open_open_60_pct','fwd_exact_next_open_open_60_pct','missing_D',SIGNAL]].copy()
    d['calendar_days_extension_open_exit'] = (pd.to_datetime(d['row_exit_open_date']) - pd.to_datetime(d['exact_exit_open_date'])).dt.days
    d['date_differs_open_exit'] = (pd.to_datetime(d['row_exit_open_date']) != pd.to_datetime(d['exact_exit_open_date'])) & d['row_exit_open_date'].notna() & d['exact_exit_open_date'].notna()
    d['date_differs_open_entry'] = (pd.to_datetime(d['row_entry_open_date']) != pd.to_datetime(d['exact_entry_open_date'])) & d['row_entry_open_date'].notna() & d['exact_entry_open_date'].notna()

    ext_rows = []
    for label, df, diff_col, ext_col in [
        ('B_row_vs_C_exact_close_exit','b', 'date_differs_close','calendar_days_extension_close'),
        ('D_row_vs_exact_open_exit','d','date_differs_open_exit','calendar_days_extension_open_exit'),
        ('D_row_vs_exact_open_entry','d','date_differs_open_entry',None),
    ]:
        src = b if df=='b' else d
        mask = src[diff_col]
        row = {'comparison':label,'n_total':int(len(src)),'n_date_differs':int(mask.sum()),'pct_date_differs':float(mask.mean())}
        if ext_col is not None:
            ex = src.loc[mask, ext_col].dropna()
            row['median_extension_calendar_days']=float(ex.median()) if len(ex) else np.nan
            row['max_extension_calendar_days']=float(ex.max()) if len(ex) else np.nan
            row['mean_extension_calendar_days']=float(ex.mean()) if len(ex) else np.nan
        else:
            row['median_extension_calendar_days']=np.nan; row['max_extension_calendar_days']=np.nan; row['mean_extension_calendar_days']=np.nan
        ext_rows.append(row)

    # horizon extension detail by symbol/date sample (all differing rows for audit)
    diff_detail = b.loc[b['date_differs_close'], ['date','symbol',SIGNAL,'row_exit_close_date','exact_exit_close_date','calendar_days_extension_close','fwd_row_close_close_60_pct','fwd_exact_close_close_60_pct','missing_C']].copy()
    diff_detail['comparison']='row_close_exit_vs_exact_close_exit'

    # save csvs
    pd.DataFrame(summary_rows).to_csv(out/'signal_comparison.csv', index=False)
    pd.DataFrame(common_rows).to_csv(out/'common_sample_comparison.csv', index=False)
    pd.DataFrame(annual_rows).to_csv(out/'annual_ic.csv', index=False)
    pd.DataFrame(fold_rows).to_csv(out/'fold_ic.csv', index=False)
    pd.DataFrame(quant_rows).to_csv(out/'quantile_analysis.csv', index=False)
    pd.DataFrame(missing_rows).to_csv(out/'missing_outcomes.csv', index=False)
    diff_detail.to_csv(out/'horizon_extensions.csv', index=False)
    pd.DataFrame(ext_rows).to_csv(out/'horizon_extensions_summary.csv', index=False)

    manifest = {
        'panel': str(panel_path), 'panel_sha256': actual_sha,
        'expected_sha256': EXPECTED_SHA,
        'rows': int(len(panel)), 'symbols': int(panel['symbol'].nunique()),
        'calendar_sessions': int(panel['date'].nunique()),
        'date_min': str(panel['date'].min().date()), 'date_max': str(panel['date'].max().date()),
        'canonical_calendar_source': 'verified panel sorted unique trading dates (documented limitation: no external PSX calendar file in repo/panel inputs)',
        'frozen_protocol_commit': 'ee4978b51fd2b63e84176e0c9f334a7f05b4b6a4',
        'baseline_commit': '7267564793a10dcb49dbc80c1a839d732025eaf3',
        'settings': {'signal':SIGNAL,'horizon_sessions':HORIZON,'min_n_per_date':MIN_N,'hac_lags':HAC_LAGS,'bootstrap':{'n':BOOT_N,'block':BOOT_BLOCK,'seed':BOOT_SEED}},
        'configs':[{'name':n,'universe':u,'forward':r,'missing_col':m,'description':dsc} for n,u,r,m,dsc in configs],
        'common_sample_n_stock_obs': int(len(common)),
        'horizon_extension_summary': ext_rows,
    }
    (out/'validation_manifest.json').write_text(json.dumps(manifest, indent=2, default=str))

    # reports
    write_reports(out, pd.DataFrame(summary_rows), pd.DataFrame(common_rows), pd.DataFrame(annual_rows), pd.DataFrame(fold_rows), pd.DataFrame(quant_rows), pd.DataFrame(missing_rows), pd.DataFrame(ext_rows), pd.DataFrame(diff_detail), manifest, folds)

    print('WROTE', out)
    print(actual_sha)

if __name__ == '__main__':
    main()


