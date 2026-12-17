import numpy as np, pandas as pd
from pathlib import Path
import sys
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from results.alpha_research_v3_6.run_phase_a1_predictive import add_row_based_returns, add_exact_calendar_returns, build_calendar, make_universe


def _panel():
    cal = pd.bdate_range('2024-01-01', periods=90)
    rows=[]
    for si,sym in enumerate(['AAA','BBB','CCC','DDD','EEE']):
        for i,d in enumerate(cal):
            rows.append({'date':d,'symbol':sym,'adj_close':100+i+si,'adj_open':100+i+si,
                         'Raw Close':100.0,'adv20_rs_m':100.0,'eligible':True,'extreme_move':False,'entry_unbuyable':False,
                         'donch_pos_252':1.0-si*0.1,'Gap Sessions':0,'bar_no':i+300})
    return pd.DataFrame(rows), cal


def _snap(panel, t_date):
    u = make_universe(panel[panel['date']==t_date].copy(), 'corrected')
    u = u.dropna(subset=['donch_pos_252']).sort_values(['donch_pos_252','symbol'], ascending=[False,True])
    return list(zip(u['symbol'], u['donch_pos_252'].round(12)))


def test_future_price_and_availability_mutations_do_not_change_signal_universe_or_ranks():
    panel, cal = _panel()
    t_date = cal[30]
    base = _snap(panel, t_date)

    mutated = panel.copy()
    future = mutated['date'] > t_date
    # mutate future prices / availability / outcomes
    mutated['adj_close'] = mutated['adj_close'].astype(float)
    mutated.loc[future, 'adj_close'] = mutated.loc[future, 'adj_close'] * 9.9
    mutated.loc[future, 'adj_open'] = np.nan  # makes future outcomes missing
    mutated.loc[future, 'Raw Close'] = 5.0
    mutated.loc[future, 'adv20_rs_m'] = 0.0
    mutated.loc[future, 'eligible'] = False
    mutated.loc[future, 'extreme_move'] = True
    # also remove some future rows entirely (availability change)
    mutated = mutated[~((mutated['date'] > cal[40]) & (mutated['symbol']=='AAA'))].copy()

    mut = _snap(mutated, t_date)
    assert base == mut

    # verify observable future outcomes changed (the point of the test)
    cal2 = build_calendar(mutated)
    p = add_exact_calendar_returns(mutated, cal2)
    # AAA after t should have missing exact future outcomes
    a = p[(p['symbol']=='AAA')&(p['date']==t_date)].iloc[0]
    assert pd.isna(a['fwd_exact_next_open_open_60_pct']) or pd.isna(a['fwd_exact_close_close_60_pct'])
