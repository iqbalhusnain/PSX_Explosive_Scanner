import numpy as np
import pandas as pd

from explosive_scanner.indicators import compute_indicators, rolling_atr


def _sample_df(n=300):
    rng = np.random.default_rng(1)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    openp = close * (1 + rng.normal(0, 0.003, n))
    high = np.maximum(openp, close) * 1.005
    low = np.minimum(openp, close) * 0.995
    volume = rng.lognormal(12, 0.5, n)
    dates = pd.bdate_range("2024-01-01", periods=n)
    return pd.DataFrame(
        {
            "time": dates,
            "open": openp,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        }
    )


def test_atr_is_positive():
    df = _sample_df()
    atr = rolling_atr(df, 14)
    assert atr.dropna().gt(0).all()


def test_indicators_have_expected_columns():
    out = compute_indicators(_sample_df())
    assert out is not None
    for col in [
        "trailing_vol_pct",
        "bb_width_pct",
        "vwap_dev_pct",
        "pct_52w",
        "atr_ratio_5_20",
        "vol_z_abs",
    ]:
        assert col in out.columns


def test_52w_position_is_bounded():
    out = compute_indicators(_sample_df())
    values = out["pct_52w"].dropna()
    assert values.between(0, 100).all()


def test_short_frame_returns_none():
    assert compute_indicators(_sample_df(10)) is None
