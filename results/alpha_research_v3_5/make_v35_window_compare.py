import json, csv, hashlib, argparse
from pathlib import Path
import numpy as np, pandas as pd

def sha256(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def stats(eq_df, bmk_series):
    eq=eq_df.copy(); eq.index=pd.to_datetime(eq.index); eq=eq.sort_index()
    ret=eq['ret'].astype(float); bmk=bmk_series.reindex(eq.index).astype(float)
    assert bmk.notna().all(), 'benchmark alignment missing values'
    excess=ret-bmk
    d0=eq.index[0]
    return {
        'n':int(len(eq)),
        'start':str(d0.date()), 'end':str(eq.index[-1].date()),
        'net_total':float((1+ret).prod()-1),
        'cum_bmk':float((1+bmk).prod()-1),
        'cum_excess_total':float((1+ret).prod()-(1+bmk).prod()),
        'mean_daily_excess_bps':float(excess.mean()*10000),
        'ex_date':str(d0.date()),
        'ex_strat':float(ret.iloc[0]),
        'ex_bmk':float(bmk.iloc[0]),
        'ex_excess_bps':float(excess.iloc[0]*10000),
    }

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--private-dir', required=True, help='Local .private_v351_tmp dir (not committed)')
    ap.add_argument('--out-dir', default='results/alpha_research_v3_5')
    args=ap.parse_args()
    priv=Path(args.private_dir)
    out=Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    panel=priv/'v31_research_rebuilt.parquet'
    print('panel_sha256', sha256(panel))
    # load panel/benchmarks
    import sys
    root=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root))
    from results.alpha_research_v3_1 import v31_engine as E
    df=pd.read_parquet(panel); df['date']=pd.to_datetime(df['date']); df=df.sort_values(['date','symbol']).reset_index(drop=True)
    M=E.prepare_matrices(df, cols=list(E.MATRIX_COLS)+['donch_pos_252'])
    start18=pd.Timestamp('2018-01-01')
    bmk=E.build_benchmarks(M, half_spread_bps=10.0,min_price=20.0,min_adv_m=25.0,min_bars=250,costs_enabled=True)

    rows=[]
    # corrected 2016-start sliced to >=2018
    for f in sorted((priv/'historical_reconciliation_v352').glob('*__prod_equity.csv')):
        name=f.name.replace('__prod_equity.csv','')
        if name.endswith('__replacement'):
            cid=name[: -len('__replacement')]; rollover='replacement'
        elif name.endswith('__netted'):
            cid=name[: -len('__netted')]; rollover='netted'
        elif name.endswith('__na'):
            cid=name[: -len('__na')]; rollover='n/a'
        else:
            cid=name; rollover='unknown'
        eq=pd.read_csv(f, parse_dates=['date']).set_index('date').sort_index()
        eq=eq.loc[eq.index>=start18]
        for bname in ['ew','advw']:
            s=stats(eq,bmk[bname]['net'])
            rows.append({'candidate':cid,'engine':'corrected_v31','rollover':rollover,'window':'slice_2016start_from2018','benchmark':bname, **s})

    # corrected fresh 2018 start (replacement for fixed cohorts / n/a for continuous) from replay_comparison
    for f in sorted((priv/'replay_comparison').glob('*__corrected_equity_2018.csv')):
        cid=f.name.replace('__corrected_equity_2018.csv','')
        # replay_compare.py used replacement for fixed cohorts
        rollover='replacement' if cid.startswith('BASE_FIXED60') else 'n/a'
        eq=pd.read_csv(f, parse_dates=['date']).set_index('date').sort_index()
        for bname in ['ew','advw']:
            s=stats(eq,bmk[bname]['net'])
            rows.append({'candidate':cid,'engine':'corrected_v31','rollover':rollover,'window':'fresh_2018_start','benchmark':bname, **s})

    # original V3 engine fresh 2018 start (needs v2 panel/factors from temp build)
    try:
        sys.path.insert(0,str(priv))
        import v3lib as L, run_portfolio_v3 as R
        L.V2_DIR = priv; L.V1_DIR = priv
        panel_v2, fac = R.load_inputs()
        cand_doc=json.loads((root/'results/alpha_research_v3/configs/frozen_candidates.json').read_text())
        for c in cand_doc['candidates']:
            cid=c['id']
            row, full, tr, _ = R.run_one(panel_v2, fac, c)
            eq=full.copy(); eq.index=pd.to_datetime(eq.index)
            for bname in ['ew','advw']:
                s=stats(eq,bmk[bname]['net'])
                rows.append({'candidate':cid,'engine':'original_v3','rollover':'n/a','window':'fresh_2018_start','benchmark':bname, **s})
    except Exception as e:
        print('WARN original engine replay skipped:', e)

    cols=['candidate','engine','rollover','window','benchmark','n','start','end','net_total','cum_bmk','cum_excess_total','mean_daily_excess_bps','ex_date','ex_strat','ex_bmk','ex_excess_bps']
    with (out/'v35_window_compare_2018_aggregate.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=cols); w.writeheader(); w.writerows(rows)
    # md
    lines=['|candidate|engine|rollover|window|n|start|end|net total|EW cum net bench|cum excess total|mean daily excess vs EW (bps/day)|','|---|---|---|---|---:|---|---|---:|---:|---:|---:|']
    for r in rows:
        if r['benchmark']!='ew': continue
        lines.append(f"|{r['candidate']}|{r['engine']}|{r['rollover']}|{r['window']}|{r['n']}|{r['start']}|{r['end']}|{r['net_total']:.6f}|{r['cum_bmk']:.6f}|{r['cum_excess_total']:.6f}|{r['mean_daily_excess_bps']:.4f}|")
    (out/'v35_window_compare_2018_ew.md').write_text('\n'.join(lines),encoding='utf-8')
    print('rows',len(rows))

if __name__=='__main__':
    main()
