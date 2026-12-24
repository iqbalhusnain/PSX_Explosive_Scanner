import numpy as np
import pandas as pd

from results.alpha_research_v3_6.run_phase_a1_predictive import (
    SIGNAL,
    missing_outcome_rows,
    quantile_rows_for,
)


def _day(date):
    ranks = np.arange(50, dtype=float)
    return pd.DataFrame({"date": pd.Timestamp(date), SIGNAL: ranks / 50, "return": ranks})


def _summary(work):
    rows = quantile_rows_for(work, SIGNAL, "return", "test")
    return {row["quantile"]: row for row in rows}


def test_missing_outcome_does_not_promote_another_stock_into_the_top_quintile():
    work = _day("2026-01-05")
    work.loc[49, "return"] = np.nan
    top = _summary(work)[5]
    missing = missing_outcome_rows(work, "test", "return", "reason")
    missing_top = next(row for row in missing if row["reason"] == "missing_any__quintile_5")

    # Signals 40..49 were in Q5 at formation. Only 40..48 have returns.
    assert missing_top["n"] == 1
    assert top["n_stock_obs"] == 9
    assert top["mean_fwd_ret_pct_date_weighted"] == 44.0


def test_spread_uses_only_dates_with_both_extreme_quintiles_observed():
    first = _day("2026-01-05")
    second = _day("2026-01-06")
    second["return"] += 100
    second.loc[40:, "return"] = np.nan
    summary = _summary(pd.concat([first, second], ignore_index=True))

    assert summary[1]["n_dates"] == 2
    assert summary[5]["n_dates"] == 1
    spread = summary["Q5-Q1_spread"]
    assert spread["n_dates"] == 1
    assert spread["mean_fwd_ret_pct_date_weighted"] == 40.0
    assert spread["mean_fwd_ret_pct_pooled_stock"] == 40.0


def test_quintiles_require_the_frozen_minimum_signal_cross_section():
    summary = _summary(_day("2026-01-05").iloc[:39])
    assert summary[1]["n_dates"] == 0
    assert np.isnan(summary["Q5-Q1_spread"]["mean_fwd_ret_pct_date_weighted"])
