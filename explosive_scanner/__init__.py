"""Explosive Scanner — volatility/breakout stock screener."""

__version__ = "1.0.0"

from .config import Settings, load_settings
from .data_provider import DataProvider, LocalParquetProvider, SyntheticProvider
from .scanner import run_scanner, export_results

__all__ = [
    "Settings",
    "load_settings",
    "DataProvider",
    "LocalParquetProvider",
    "SyntheticProvider",
    "run_scanner",
    "export_results",
]
