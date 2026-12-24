"""Data adapters.

The scanner never knows where data comes from. It only knows the
`DataProvider` contract. Supply a real implementation by pointing
`SCANNER_DATA_DIR` at a folder of `<SYMBOL>.parquet` files, or use the
built-in synthetic provider for a zero-config demo.
"""
from __future__ import annotations

import glob
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ["open", "high", "low", "close", "volume"]


class DataProvider(ABC):
    """Minimal contract the scanner depends on."""

    name: str = "abstract"

    @abstractmethod
    def symbols(self) -> list[str]:
        """Return the tradable symbol list."""

    @abstractmethod
    def load_ohlcv(
        self,
        symbol: str,
        n_bars: int = 550,
        cutoff_date: Optional[str] = None,
    ) -> Optional[pd.DataFrame]:
        """Return a DataFrame with columns time/open/high/low/close/volume."""


class LocalParquetProvider(DataProvider):
    """Reads a local directory of `<SYMBOL>.parquet` OHLCV files.

    Source-agnostic: the directory can be produced by any pipeline. Nothing
    about how the files were created is stored here.
    """

    name = "local parquet directory"

    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir)
        if not self.data_dir.is_dir():
            raise FileNotFoundError(f"data directory not found: {self.data_dir}")
        self._symbols: list[str] | None = None

    def symbols(self) -> list[str]:
        if self._symbols is None:
            self._symbols = sorted(
                Path(p).stem for p in glob.glob(str(self.data_dir / "*.parquet"))
            )
        return self._symbols

    def load_ohlcv(
        self, symbol: str, n_bars: int = 550, cutoff_date: Optional[str] = None
    ) -> Optional[pd.DataFrame]:
        fpath = self.data_dir / f"{symbol}.parquet"
        if not fpath.exists():
            return None
        try:
            df = pd.read_parquet(fpath)
            df.columns = [str(c).lower().strip() for c in df.columns]

            # Read the original index before resetting it. Row counters are
            # otherwise interpreted as nanoseconds after 1970-01-01.
            time_col = next(
                (c for c in ("date", "time", "datetime", "timestamp", "index") if c in df),
                None,
            )
            stamps = df[time_col] if time_col else df.index
            if time_col in (None, "index") and pd.api.types.is_numeric_dtype(stamps.dtype):
                return None
            df["time"] = pd.to_datetime(stamps)

            if "adj close" in df.columns:
                df["close"] = df["adj close"]
            elif "adj_close" in df.columns:
                df["close"] = df["adj_close"]

            for col in REQUIRED_COLUMNS:
                if col not in df.columns:
                    df[col] = 0

            df = df[["time"] + REQUIRED_COLUMNS].reset_index(drop=True)
            df = df.dropna(subset=["time", "close"]).sort_values("time")

            if cutoff_date:
                cutoff = pd.Timestamp(cutoff_date)
                if cutoff.tz is None:
                    cutoff = cutoff.tz_localize(df["time"].dt.tz)
                if cutoff_date == cutoff.date().isoformat():
                    # Include the full local session, even for bars stamped at close.
                    df = df[df["time"] < cutoff + pd.DateOffset(days=1)]
                else:
                    df = df[df["time"] <= cutoff]

            return df.tail(n_bars + 50).reset_index(drop=True).copy()
        except Exception:
            return None


class SyntheticProvider(DataProvider):
    """Deterministic fake data so the repo runs with no external files."""

    name = "synthetic demo data (NOT real)"

    def __init__(self, n_symbols: int = 40, n_bars: int = 600, seed: int = 7):
        self.n_symbols = n_symbols
        self.n_bars = n_bars
        self.seed = seed
        self._symbols = [f"SYM{i:03d}" for i in range(n_symbols)]
        self._data: dict[str, pd.DataFrame] = {}
        for i, symbol in enumerate(self._symbols):
            self._data[symbol] = self._make_series(seed + i, n_bars)

    @staticmethod
    def _make_series(seed: int, n_bars: int) -> pd.DataFrame:
        rng = np.random.default_rng(seed)
        drift = rng.normal(0.0004, 0.0002)
        vol = rng.uniform(0.012, 0.03)
        rets = rng.normal(drift, vol, size=n_bars)
        close = 100.0 * np.exp(np.cumsum(rets))
        openp = close * (1.0 + rng.normal(0.0, 0.004, size=n_bars))
        high = np.maximum(openp, close) * (1.0 + np.abs(rng.normal(0.0, 0.006, size=n_bars)))
        low = np.minimum(openp, close) * (1.0 - np.abs(rng.normal(0.0, 0.006, size=n_bars)))
        volume = rng.lognormal(mean=12.0, sigma=0.6, size=n_bars) * (
            1.0 + 3.0 * np.abs(rets) / vol
        )
        dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n_bars)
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

    def symbols(self) -> list[str]:
        return list(self._symbols)

    def load_ohlcv(
        self, symbol: str, n_bars: int = 550, cutoff_date: Optional[str] = None
    ) -> Optional[pd.DataFrame]:
        df = self._data.get(symbol)
        if df is None:
            return None
        out = df
        if cutoff_date:
            out = out[out["time"] <= pd.Timestamp(cutoff_date)]
        return out.tail(n_bars + 50).reset_index(drop=True).copy()
