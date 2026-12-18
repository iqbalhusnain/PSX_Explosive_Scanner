"""Technical indicators used by the scanner.

All functions operate on a DataFrame with columns
time/open/high/low/close/volume and return a new DataFrame.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _true_range(df: pd.DataFrame) -> pd.Series:
    high_low = df["high"] - df["low"]
    high_close = (df["high"] - df["close"].shift()).abs()
    low_close = (df["low"] - df["close"].shift()).abs()
    return pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)


def rolling_atr(df: pd.DataFrame, window: int = 14) -> pd.Series:
    return _true_range(df).rolling(window).mean()


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame | None:
    """Return `df` with all screener indicators appended."""
    if df is None or len(df) < 30:
        return None

    df = df.copy()

    # 1. ATR
    true_range = _true_range(df)
    df["atr"] = true_range.rolling(14).mean()

    # 2. Trailing volatility (annualised realised volatility)
    df["daily_ret"] = df["close"].pct_change()
    df["trailing_vol_pct"] = df["daily_ret"].rolling(20).std() * np.sqrt(252) * 100

    # 3. Bollinger band width
    bb_window, bb_std = 20, 2
    df["ma"] = df["close"].rolling(bb_window).mean()
    df["bb_std"] = df["close"].rolling(bb_window).std()
    df["bb_width_pct"] = 2 * bb_std * df["bb_std"] / df["ma"] * 100

    # 4. VWAP deviation
    typical = (df["high"] + df["low"] + df["close"]) / 3
    df["vwap_20"] = (typical * df["volume"]).rolling(20).sum() / (
        df["volume"].rolling(20).sum().replace(0, np.nan)
    )
    df["vwap_dev_pct"] = (df["close"] - df["vwap_20"]) / df["vwap_20"] * 100

    # 5. 52-week position
    df["high_52w"] = df["high"].rolling(252, min_periods=1).max()
    df["low_52w"] = df["low"].rolling(252, min_periods=1).min()
    rng = (df["high_52w"] - df["low_52w"]).replace(0, np.nan)
    df["pct_52w"] = ((df["close"] - df["low_52w"]) / rng * 100).clip(0, 100)

    # 6. ATR ratio (5-bar vs 20-bar)
    df["atr_5"] = true_range.rolling(5).mean()
    df["atr_20"] = true_range.rolling(20).mean()
    df["atr_ratio_5_20"] = df["atr_5"] / df["atr_20"].replace(0, np.nan)

    # 7. Volume z-score (context only)
    df["vol_ma"] = df["volume"].rolling(20).mean()
    df["vol_std"] = df["volume"].rolling(20).std()
    df["vol_z"] = (df["volume"] - df["vol_ma"]) / df["vol_std"].replace(0, np.nan)
    df["vol_z_abs"] = df["vol_z"].abs()

    return df
