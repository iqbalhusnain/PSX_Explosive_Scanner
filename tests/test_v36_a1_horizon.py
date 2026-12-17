import numpy as np, pandas as pd
from pathlib import Path
import sys
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from results.alpha_research_v3_6.run_phase_a1_predictive import add_row_based_returns, add_exact_calendar_returns, build_calendar, make_universe, rank_ic_series


def _panel():
    # 3 symbols, calendar has a gap (missing date for BBB at idx+2)
    cal = pd.bdate_range('2024-01-01', periods=80)
    rows=[]
    for sym in ['AAA','BBB','CCC']:
        for i,d in enumerate(cal):
            if sym=='BBB' and i in (10,11,12):  # suspended/missing bars
                continue
            rows.append({
                'date':d,'symbol':sym,'adj_close':100+i*0.1,'adj_open':100+i*0.1-0.05,
                'Raw Close':100.0,'adv20_rs_m':100.0,'eligible':True,'extreme_move':False,'entry_unbuyable':False,
                'donch_pos_252':0.9 if sym=='AAA' else (0.5 if sym=='BBB' else 0.1),'Gap Sessions':0,'bar_no':i+300
            })
    return pd.DataFrame(rows)


def test_exact_calendar_uses_calendar_sessions_not_row_count():
    panel=_panel()
    cal=build_calendar(panel)
    p=add_row_based_returns(panel)
    p=add_exact_calendar_returns(p, cal)
    # BBB at date cal[9] (last before gap) should have row-based exit at next BBB rows (skipping missing) but exact should require calendar date
    b9 = p[(p['symbol']=='BBB') & (p['date']==cal[9])].iloc[0]
    # row-based exit is 60 BBB rows later: BBB missing 10,11,12 so row shift(-60) lands on cal[72]? compute manually
    # exact exit close date must be cal[9+60]
    assert pd.Timestamp(b9['exact_exit_close_date']) == pd.Timestamp(cal[69])
    # row exit close date is different because BBB missing 3 rows; row-based shifts by observations
    assert pd.Timestamp(b9['row_exit_close_date']) != pd.Timestamp(b9['exact_exit_close_date'])
    # extension should be positive (row-based goes further in calendar time)
    ext_days = (pd.Timestamp(b9['row_exit_close_date']) - pd.Timestamp(b9['exact_exit_close_date'])).days
    assert ext_days > 0


def test_exact_missing_exit_not_substituted():
    panel=_panel()
    cal=build_calendar(panel)
    p=add_row_based_returns(panel)
    p=add_exact_calendar_returns(p, cal)
    # create case where exact exit date exists on calendar but symbol missing that date
    # BBB at cal[9], exact exit is cal[69] which exists for BBB? yes. Need a case missing.
    # Use symbol DDD only early
    rows=[]
    for i,d in enumerate(cal[:30]):
        rows.append({'date':d,'symbol':'DDD','adj_close':50+i,'adj_open':50+i,'Raw Close':100.0,'adv20_rs_m':100.0,'eligible':True,'extreme_move':False,'entry_unbuyable':False,'donch_pos_252':0.2,'Gap Sessions':0,'bar_no':i+300})
    p2=pd.concat([panel, pd.DataFrame(rows)], ignore_index=True)
    p2=add_row_based_returns(p2); p2=add_exact_calendar_returns(p2, build_calendar(p2))
    d0 = p2[(p2['symbol']=='DDD')&(p2['date']==cal[0])].iloc[0]
    # exact exit would be cal[60], but DDD has no data there
    assert pd.Timestamp(d0['exact_exit_close_date']) == pd.Timestamp(cal[60])
    assert pd.isna(d0['fwd_exact_close_close_60_pct'])
    assert d0['missing_C'] in ('missing_exit_price_or_suspension_gap','end_of_sample_censoring')


def test_end_of_sample_censoring():
    panel=_panel(); cal=build_calendar(panel)
    p=add_row_based_returns(panel); p=add_exact_calendar_returns(p, cal)
    last = p[(p['symbol']=='AAA')&(p['date']==cal[-1])].iloc[0]
    assert pd.isna(last['fwd_exact_close_close_60_pct'])
    assert last['missing_C'] == 'end_of_sample_censoring'
    assert pd.isna(last['fwd_exact_next_open_open_60_pct'])
    assert last['missing_D'] == 'end_of_sample_censoring'


def test_d_next_open_uses_tplus1_and_tplus61():
    panel=_panel(); cal=build_calendar(panel)
    p=add_row_based_returns(panel); p=add_exact_calendar_returns(p, cal)
    a0 = p[(p['symbol']=='AAA')&(p['date']==cal[0])].iloc[0]
    assert pd.Timestamp(a0['exact_entry_open_date']) == pd.Timestamp(cal[1])
    assert pd.Timestamp(a0['exact_exit_open_date']) == pd.Timestamp(cal[61])
    # value check
    entry = 100 + 1*0.1 - 0.05
    exitp = 100 + 61*0.1 - 0.05
    assert np.isclose(a0['fwd_exact_next_open_open_60_pct'], (exitp/entry - 1)*100)
