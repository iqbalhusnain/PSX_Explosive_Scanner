"""Reproducible CONT_W30_X60_MONTHLY research-vs-paper spec comparison (V3.5).

Private panel path is supplied by the user; no private data is embedded or written
to the repo. Outputs aggregate comparison only.
"""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
import numpy as np, pandas as pd
from results.alpha_research_v3_1.v31_engine import PortfolioConfig, Backtester, prepare_matrices, MATRIX_COLS
from results.alpha_research_v3_5.run_historical_reconciliation import cfg_for_candidate, load_panel, compare, build_reference_benchmarks
from tests.reference_shares_cash import run_reference_strategy

def sha256(p: Path) -> str:
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()

def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--panel', required=True)
    ap.add_argument('--candidates', default='results/alpha_research_v3/configs/frozen_candidates.json')
    ap.add_argument('--out', required=True)
    ap.add_argument('--start-date', default='2018-01-01')
    ap.add_argument('--expected-panel-sha256', default='')
    ap.add_argument('--spreads', default='10,20,40')
    a=ap.parse_args(argv)
    panel_path=Path(a.panel)
    panel_sha=sha256(panel_path)
    if a.expected_panel_sha256 and panel_sha.lower()!=a.expected_panel_sha256.lower():
        raise SystemExit(f'panel sha256 mismatch: {panel_sha}')
    panel=load_panel(panel_path)
    cand=json.loads(Path(a.candidates).read_text(encoding='utf-8'))['candidates']
    c=[x for x in cand if x['id']=='CONT_W30_X60_MONTHLY'][0]
    research=cfg_for_candidate(c)
    paper=dict(research); paper['partial_rebalance']=0.5; paper['trend_exit']=0.25; paper['id']='CONT_W30_X60_MONTHLY__PAPER_PROTOCOL'
    extra=[col for col in ['donch_pos_252','donch_close_252','vol_20','close_ffill'] if col in panel.columns and col not in MATRIX_COLS]
    M=prepare_matrices(panel, cols=list(dict.fromkeys(list(MATRIX_COLS)+extra)))
    cal=M['calendar']
    start_ts=cal[int(np.where(cal>=pd.Timestamp(a.start_date))[0][0])]
    spreads=[float(x) for x in a.spreads.split(',') if x.strip()]
    out=Path(a.out); out.mkdir(parents=True, exist_ok=True)
    rows=[]
    for bps in spreads:
        bench=build_reference_benchmarks(M, half_spread_bps=bps, min_price=20.0, min_adv_m=25.0, min_bars=250, costs_enabled=True)
        for spec_name,cfg in [('research',research),('paper',paper)]:
            cfg2=dict(cfg); cfg2['half_spread_bps']=bps
            res=Backtester(M, PortfolioConfig.from_dict(cfg2), start=start_ts).run()
            eq=res['equity'].copy(); ew=bench['ew'].reindex(eq.index); advw=bench['advw'].reindex(eq.index)
            row={'spec':spec_name,'half_spread_bps':bps,'sessions':int(len(eq)),'start':str(eq.index.min().date()),'end':str(eq.index.max().date()),
                 'trades':int(len(res['trades'])),'rejections':int(len(res['rejected'])),'turnover_one_way_cum':float(eq['turnover'].sum()),
                 'cost_total':float(eq['cost'].sum()),'max_dd_pct':float((eq['equity']/eq['equity'].cummax()-1).min()*100),
                 'cum_net_total_return_pct':float((eq['equity'].iloc[-1]-1)*100),'cum_after_tax_total_return_pct':float((eq['after_tax_equity'].iloc[-1]-1)*100),
                 'mean_daily_net_excess_ew_bps':float(((eq['ret']-ew['net'])*10000).mean()),
                 'mean_daily_net_excess_advw_bps':float(((eq['ret']-advw['net'])*10000).mean())}
            if spec_name=='paper':
                ref=run_reference_strategy(M,cfg2,start_ts=start_ts)
                comp=compare(res,ref); row['reference_pass']=bool(comp['pass']); row['reference_first_mismatch']=comp.get('first_mismatch')
            else:
                row['reference_pass']=None; row['reference_first_mismatch']=None
            rows.append(row)
            print('DONE',spec_name,bps,row['sessions'],row['mean_daily_net_excess_ew_bps'],row['mean_daily_net_excess_advw_bps'], flush=True)
    payload={'panel_sha256':panel_sha,'start_date':str(start_ts.date()),'rows':rows,
             'specs':{'research':research,'paper':paper},
             'benchmark_convention':'PIT EW/ADVW from build_reference_benchmarks(), same half_spread_bps as strategy, net-of-cost excess reported as mean(strategy_ret-benchmark_net)*10000 bps/day.'}
    (out/'cont_w30_spec_compare.json').write_text(json.dumps(payload,indent=2,default=str),encoding='utf-8')
    pd.DataFrame(rows).to_csv(out/'cont_w30_spec_compare.csv',index=False)
    print('wrote',out)

if __name__=='__main__': main()
