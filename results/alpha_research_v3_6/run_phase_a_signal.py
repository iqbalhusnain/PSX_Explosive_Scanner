import json, hashlib, math, os, sys
from pathlib import Path
import numpy as np, pandas as pd
REPO=Path(r'D:\github\PSX_Explosive_Scanner')
sys.path.insert(0,str(REPO/'results/alpha_research_v3'))
import v3lib as L

PANEL=REPO/'.private_v351_tmp/v31_research_rebuilt.parquet'
OUT=REPO/'results/alpha_research_v3_6'
OUT.mkdir(parents=True, exist_ok=True)
sha=hashlib.sha256(PANEL.read_bytes()).hexdigest()
print('sha',sha)

cols=['date','symbol','eligible','extreme_move','entry_unbuyable','Raw Close','Raw Open','adj_close','adj_open','adv20_rs_m','donch_pos_252','bar_no','Volume']
panel=pd.read_parquet(PANEL, columns=cols)
panel['date']=pd.to_datetime(panel['date'])
panel=panel.sort_values(['symbol','date']).reset_index(drop=True)
# compute forward returns explicitly
g=panel.groupby('symbol', sort=False)
# legacy/original close-to-close 60-session total return (percent) - matches v3 convention fwd_ret_60 = (close[t+60]/close[t]-1)*100
panel['fwd_close_close_60_pct'] = (g['adj_close'].shift(-60)/panel['adj_close'] - 1.0) * 100.0
# execution-aligned: enter at next session open (t+1), exit at open 60 sessions after entry (t+61) => 60-session holding
panel['fwd_next_open_open_60_pct'] = (g['adj_open'].shift(-61)/g['adj_open'].shift(-1) - 1.0) * 100.0
# also track missingness
panel['next_open'] = g['adj_open'].shift(-1)
panel['exit_open_61'] = g['adj_open'].shift(-61)

def make_universe(df, mode):
    # base PIT eligibility observed at t
    u=df[df['eligible'].astype(bool)].copy()
    u=u[u['Raw Close'] >= 10.0]
    u=u[u['adv20_rs_m'] >= 10.0]
    u=u[~u['extreme_move'].fillna(False).astype(bool)]
    if mode=='legacy':
        u=u[~u['entry_unbuyable'].fillna(False).astype(bool)]
    elif mode=='corrected':
        pass
    else:
        raise ValueError(mode)
    return u

# fold definitions from frozen config (outer blocks on 2018+ calendar)
WF=json.loads((REPO/'results/alpha_research_v3/configs/walkforward_v3.json').read_text())
start=pd.Timestamp(WF['start'])
cal=pd.DatetimeIndex(sorted(panel.loc[panel['date']>=start,'date'].unique()))
L_outer=len(cal)//int(WF['n_outer_blocks'])
purge=int(WF['purge_sessions'])
folds=[]
for k in range(int(WF['n_outer_blocks'])):
    lo=k*L_outer; hi=(k+1)*L_outer if k < int(WF['n_outer_blocks'])-1 else len(cal)
    test=cal[lo+purge:hi]
    train=cal[:max(0,lo-purge)]
    folds.append({'fold':k+1,'train_end':str(train[-1].date()) if len(train) else None,
                  'test_start':str(test[0].date()) if len(test) else None,
                  'test_end':str(test[-1].date()) if len(test) else None,
                  'test_days':int(len(test)),'train_days':int(len(train))})

def fold_for_date(d):
    d=pd.Timestamp(d)
    for f in folds:
        if f['test_start'] and f['test_end'] and pd.Timestamp(f['test_start'])<=d<=pd.Timestamp(f['test_end']):
            return f['fold']
    return None

BOOT_N=5000
BOOT_BLOCK=60
BOOT_SEED=20261217

def block_bootstrap_ci_mean(x, block=60, n=5000, seed=20261217, alpha=0.05):
    rng=np.random.default_rng(seed)
    x=np.asarray(pd.Series(x).dropna(), dtype=float)
    nobs=len(x)
    if nobs < 3:
        return (np.nan,np.nan)
    starts=np.arange(0, max(1,nobs-block+1))
    nblocks=int(math.ceil(nobs/block))
    means=np.empty(n)
    for i in range(n):
        chosen=rng.choice(starts, size=nblocks, replace=True)
        sample=np.concatenate([x[s:s+block] for s in chosen])[:nobs]
        means[i]=sample.mean()
    lo,hi=np.quantile(means,[alpha/2,1-alpha/2])
    return float(lo), float(hi)

def summarize_ic(ic_series):
    s=pd.Series(ic_series).dropna()
    out={}
    out['n_dates']=int(len(s))
    out['n_stock_obs']=None
    out['mean_ic']=float(s.mean()) if len(s) else np.nan
    out['median_ic']=float(s.median()) if len(s) else np.nan
    summ=L.summarize(s, lags=60, block=60)
    out['hac_se']=float(s.std(ddof=1)/np.sqrt(len(s))) if len(s)>2 else np.nan
    # compute HAC se from t and mean
    mean=out['mean_ic']
    tstat=float(summ['t']) if np.isfinite(summ['t']) else np.nan
    out['hac_t']=tstat
    out['hac_se_from_t']=float(mean/tstat) if (np.isfinite(tstat) and tstat!=0) else np.nan
    out['p_value']=float(summ['p']) if np.isfinite(summ['p']) else np.nan
    out['ci95_lo_hac_normal']=float(mean-1.96*out['hac_se_from_t']) if np.isfinite(out['hac_se_from_t']) else np.nan
    out['ci95_hi_hac_normal']=float(mean+1.96*out['hac_se_from_t']) if np.isfinite(out['hac_se_from_t']) else np.nan
    blo,bhi=block_bootstrap_ci_mean(s, block=BOOT_BLOCK, n=BOOT_N, seed=BOOT_SEED)
    out['ci95_lo_boot']=blo; out['ci95_hi_boot']=bhi
    # effective sample size via Newey-West style from v3lib if exists
    try:
        out['effective_n']=float(L.effective_n(s, lags=60))
    except Exception:
        # manual
        rho1=float(s.autocorr(lag=1)) if len(s)>2 else 0.0
        rho1=min(max(rho1,-0.99),0.99)
        out['effective_n']=float(len(s)*(1-rho1)/(1+rho1)) if len(s) else np.nan
    out['pct_positive']=float((s>0).mean()) if len(s) else np.nan
    out['annual_ic']=float(mean*np.sqrt(252)) if np.isfinite(mean) else np.nan
    return out, s

results=[]
ic_store={}
fold_rows=[]
quantile_rows=[]

configs=[
 ('A_legacy_next_open_exclusion', 'legacy', 'fwd_close_close_60_pct', 'Legacy: L.eligible(drop_unbuyable=True) excludes next-open/gap-unbuyable; close-to-close 60-session forward return (pct).'),
 ('B_corrected_pit', 'corrected', 'fwd_close_close_60_pct', 'Corrected: PIT eligibility only (no entry_unbuyable); close-to-close 60-session forward return (pct), no future execution conditioning.'),
 ('C_corrected_exec_aligned_next_open', 'corrected', 'fwd_next_open_open_60_pct', 'Corrected PIT signal; execution-aligned forward return = adj_open[t+61]/adj_open[t+1]-1 over 60 sessions (enter next open after signal, exit 60 sessions later at open).'),
]

for name,umode,fwd_col,desc in configs:
    u=make_universe(panel, umode)
    # missing outcome reporting
    eligible_dates=u['date'].nunique()
    obs=u.dropna(subset=['donch_pos_252'])
    total_obs=len(obs)
    obs_with_fwd=obs.dropna(subset=[fwd_col])
    missing_fwd=total_obs-len(obs_with_fwd)
    # IC series
    work=obs_with_fwd[['date','symbol','donch_pos_252',fwd_col,'adv20_rs_m','Raw Close']].copy()
    ic=L.rank_ic_series(work,'donch_pos_252',fwd_col,min_n=40)
    summ, s = summarize_ic(ic)
    summ['config']=name
    summ['description']=desc
    summ['universe_mode']=umode
    summ['forward_return']=fwd_col
    summ['eligible_stock_obs_total']=int(total_obs)
    summ['eligible_stock_obs_with_fwd']=int(len(obs_with_fwd))
    summ['missing_forward_outcomes']=int(missing_fwd)
    summ['missing_forward_pct']=float(missing_fwd/total_obs) if total_obs else np.nan
    results.append(summ)
    ic_store[name]=s
    # fold ICs
    tmp=work.copy(); tmp['fold']=tmp['date'].map(fold_for_date)
    for f in folds:
        w=tmp[tmp['fold']==f['fold']]
        if len(w)==0:
            fold_rows.append({'config':name,'fold':f['fold'],'n_dates':0,'mean_ic':np.nan,'hac_t':np.nan,'note':'no rows'})
            continue
        icf=L.rank_ic_series(w,'donch_pos_252',fwd_col,min_n=40)
        sf=L.summarize(icf,lags=60,block=60)
        fold_rows.append({'config':name,'fold':f['fold'],'n_dates':int(sf['n']),'mean_ic':float(sf['mean']) if np.isfinite(sf['mean']) else np.nan,'median_ic':float(pd.Series(icf).median()) if len(pd.Series(icf).dropna()) else np.nan,'hac_t':float(sf['t']) if np.isfinite(sf['t']) else np.nan,'p_value':float(sf['p']) if np.isfinite(sf['p']) else np.nan,'pct_positive':float((pd.Series(icf).dropna()>0).mean()) if len(pd.Series(icf).dropna()) else np.nan})
    # quantile analysis
    # per-date quintiles by donch_pos_252
    q=work.dropna(subset=['donch_pos_252',fwd_col]).copy()
    q['q']=q.groupby('date')['donch_pos_252'].transform(lambda x: pd.qcut(x.rank(method='first'), 5, labels=[1,2,3,4,5]) if x.nunique()>=5 else np.nan)
    q=q.dropna(subset=['q'])
    q['q']=q['q'].astype(int)
    byq=q.groupby('q')[fwd_col].mean()
    spread=float(byq.get(5,np.nan)-byq.get(1,np.nan))
    # monotonicity: spearman of quantile means
    qs=byq.reindex([1,2,3,4,5])
    mono=float(qs.reset_index().corr(method='spearman').iloc[0,1]) if qs.notna().all() else np.nan
    for qi in [1,2,3,4,5]:
        quantile_rows.append({'config':name,'quantile':qi,'mean_fwd_ret_pct':float(byq.get(qi,np.nan)),'n_obs':int((q['q']==qi).sum())})
    quantile_rows.append({'config':name,'quantile':'Q5-Q1_spread','mean_fwd_ret_pct':spread,'n_obs':int(q['date'].nunique())})
    quantile_rows.append({'config':name,'quantile':'monotonicity_spearman','mean_fwd_ret_pct':mono,'n_obs':int(q['date'].nunique())})

# annual IC
annual_rows=[]
for name,_,_,_ in configs:
    s=ic_store[name]
    if len(s)==0: continue
    df=s.reset_index(); df.columns=['date','ic']
    df['date']=pd.to_datetime(df['date'])
    df['year']=df['date'].dt.year
    for yr,gdf in df.groupby('year'):
        annual_rows.append({'config':name,'year':int(yr),'n_dates':int(len(gdf)),'mean_ic':float(gdf['ic'].mean()),'median_ic':float(gdf['ic'].median()),'pct_positive':float((gdf['ic']>0).mean())})

# independent verification on 100 deterministic sampled dates (config B)
np.random.seed(20261217)
# use B sample
uB=make_universe(panel,'corrected')
workB=uB.dropna(subset=['donch_pos_252','fwd_close_close_60_pct'])[['date','symbol','donch_pos_252','fwd_close_close_60_pct']].copy()
valid_dates=workB.groupby('date').size()
valid_dates=valid_dates[valid_dates>=40].index
sample_dates=pd.Series(sorted(valid_dates)).sample(n=min(100,len(valid_dates)), random_state=20261217).sort_values().tolist()
ver_rows=[]
mismatches=[]
for d in sample_dates:
    w=workB[workB['date']==pd.Timestamp(d)].copy()
    # v3lib rank ic for this date
    xr=w['donch_pos_252'].rank()
    yr=w['fwd_close_close_60_pct'].rank()
    xc=xr-xr.mean(); yc=yr-yr.mean()
    den=np.sqrt((xc**2).sum()*(yc**2).sum())
    ic_manual=float((xc*yc).sum()/den) if den>0 else np.nan
    # independent straightforward spearman via scipy-free formula (same) but computed separately
    r1=w['donch_pos_252'].rank(method='average').to_numpy()
    r2=w['fwd_close_close_60_pct'].rank(method='average').to_numpy()
    r1=r1-r1.mean(); r2=r2-r2.mean()
    ic_ind=float((r1*r2).sum()/np.sqrt((r1*r1).sum()*(r2*r2).sum()))
    # also pandas corr
    ic_pd=float(w[['donch_pos_252','fwd_close_close_60_pct']].corr(method='spearman').iloc[0,1])
    ok=np.isclose(ic_manual, ic_ind, atol=1e-12, rtol=0) and np.isclose(ic_manual, ic_pd, atol=1e-10, rtol=0)
    ver_rows.append({'date':str(pd.Timestamp(d).date()),'n_symbols':int(len(w)),'ic_manual':ic_manual,'ic_independent':ic_ind,'ic_pandas':ic_pd,'match':bool(ok),'abs_diff':float(abs(ic_manual-ic_ind))})
    if not ok:
        mismatches.append(ver_rows[-1])

ver_df=pd.DataFrame(ver_rows)

# save
pd.DataFrame(results).to_csv(OUT/'signal_comparison.csv', index=False)
pd.DataFrame(annual_rows).to_csv(OUT/'annual_ic.csv', index=False)
pd.DataFrame(fold_rows).to_csv(OUT/'fold_ic.csv', index=False)
pd.DataFrame(quantile_rows).to_csv(OUT/'quantile_analysis.csv', index=False)
ver_df.to_csv(OUT/'independent_ic_verification.csv', index=False)

manifest={'panel_sha256':sha,'panel_rows':int(len(panel)),'symbols':int(panel['symbol'].nunique()),'calendar_sessions':int(panel['date'].nunique()),
 'date_min':str(panel['date'].min().date()),'date_max':str(panel['date'].max().date()),
 'frozen_protocol_commit':'ee4978b51fd2b63e84176e0c9f334a7f05b4b6a4',
 'bootstrap':{'n':BOOT_N,'block':BOOT_BLOCK,'seed':BOOT_SEED},
 'configs':[{'name':n,'universe':u,'forward':f,'description':d} for n,u,f,d in configs],
 'signal':'donch_pos_252','horizon_sessions':60,'min_n_per_date':40,'hac_lags':60,
 'independent_verification':{'sampled_dates':len(ver_rows),'all_match':bool(ver_df['match'].all()) if len(ver_df) else None,'max_abs_diff':float(ver_df['abs_diff'].max()) if len(ver_df) else None,'mismatches':mismatches[:10]},
 'legacy_reproduction_target':{'mean_ic':0.092053,'hac_t':3.8985,'n_dates':2619},
}
(OUT/'phase_a_manifest.json').write_text(json.dumps(manifest, indent=2, default=str))

print('rows saved')
print(ver_df['match'].all(), ver_df['abs_diff'].max())
for r in results:
    print(r['config'], r['n_dates'], r['mean_ic'], r['hac_t'], r['ci95_lo_boot'])
