"""Generate a local synthetic dataset so you can run the CLI end to end.

Writes <SYMBOL>.parquet files into ./data (gitignored), then you can run:

    $env:SCANNER_DATA_DIR = "data"
    python -m explosive_scanner --top 10

The data is fake. It exists only to demonstrate the parquet code path.
"""
from __future__ import annotations

import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from explosive_scanner.data_provider import SyntheticProvider  # noqa: E402


def main() -> None:
    out_dir = os.path.join(os.getcwd(), "data")
    os.makedirs(out_dir, exist_ok=True)
    provider = SyntheticProvider(n_symbols=25, n_bars=600)
    for symbol in provider.symbols():
        df = provider.load_ohlcv(symbol, n_bars=600)
        df = df.rename(columns={"time": "date"})
        df.to_parquet(os.path.join(out_dir, f"{symbol}.parquet"), index=False)
    print(f"Wrote {len(provider.symbols())} synthetic parquet files to {out_dir}")


if __name__ == "__main__":
    main()
