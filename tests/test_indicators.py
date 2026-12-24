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


def test_atr_ratio_uses_the_last_five_and_twenty_true_ranges():
    df = _sample_df(40)
    df["open"] = df["close"] = 100.0
    df["high"], df["low"] = 101.0, 99.0
    df.loc[35:, ["high", "low"]] = [104.0, 96.0]

    out = compute_indicators(df)
    # The last 20 ranges are fifteen 2s followed by five 8s.
    assert out.iloc[-1]["atr_5"] == 8.0
    assert out.iloc[-1]["atr_20"] == 3.5
    assert np.isclose(out.iloc[-1]["atr_ratio_5_20"], 8.0 / 3.5)
    assert out.iloc[19]["atr_ratio_5_20"] == 1.0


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
