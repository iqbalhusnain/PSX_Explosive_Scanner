import numpy as np
import pandas as pd

from results.alpha_research_v3_1 import v31_engine as engine


def test_zero_spread_impact_still_applies_scheduled_charges_when_enabled():
    # A real priced instrument should incur scheduled brokerage/exchange charges
    # even when spread/impact are explicitly zero, unless costs are disabled.
    px = pd.DataFrame([[10.0, 500.0]], index=[pd.Timestamp("2024-01-01")], columns=["cheap", "expensive"])
    cm = engine.cost_matrix(px, half_spread_bps=0.0, impact_bps=0.0, costs_enabled=True)
    assert np.all(cm > 0)
    # Cheap vs expensive schedule should differ (fixed/share vs percent model).
    assert cm[0, 0] != cm[0, 1]
    # Must match scheduled charges (not silently zero / not spread+impact only).
    p = 500.0
    broker = 0.0015 * 1.0e4
    expected = (broker * (1.0 + engine.COST.sales_tax) + engine.COST.other_bps_side) * engine.BPS
    assert np.isclose(cm[0, 1], expected, rtol=0, atol=1e-12)


def test_costs_disabled_removes_all_transaction_costs():
    px = pd.DataFrame([[100.0, 500.0]], index=[pd.Timestamp("2024-01-01")], columns=["A", "B"])
    cm = engine.cost_matrix(px, half_spread_bps=10.0, impact_bps=5.0, costs_enabled=False)
    assert np.allclose(cm, 0.0)
    assert engine.one_way_cost(100.0, half_spread_bps=10.0, impact_bps=5.0, costs_enabled=False) == 0.0
    assert engine.round_trip_cost(100.0, half_spread_bps=10.0, impact_bps=5.0, costs_enabled=False) == 0.0
