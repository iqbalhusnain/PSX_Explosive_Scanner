"""Scoring, ranking and output for the explosive scanner."""
from __future__ import annotations

import concurrent.futures
import os
from datetime import datetime

import numpy as np
import pandas as pd

from .config import Settings
from .data_provider import DataProvider
from .indicators import compute_indicators

# Weights derived from historical information-coefficient research.
SIGNAL_WEIGHTS = {
    "trailing_vol_pct": 0.35,
    "bb_width_pct": 0.31,
    "vwap_dev_pct": 0.13,
    "pct_52w": 0.11,
    "atr_ratio_5_20": 0.10,
}

# Signals where a lower raw value is better.
INVERTED_SIGNALS = {"bb_width_pct", "pct_52w"}


def get_latest_indicators(
    provider: DataProvider,
    symbol: str,
    settings: Settings,
    cutoff_date: str | None = None,
    n_bars: int = 300,
) -> dict | None:
    """Latest indicator snapshot for one symbol, or None if filtered out."""
    df = provider.load_ohlcv(symbol, n_bars=n_bars + 50, cutoff_date=cutoff_date)
    if df is None or len(df) < 50:
        return None

    indicators = compute_indicators(df)
    if indicators is None:
        return None

    last = indicators.iloc[-1]

    # Measure age in calendar days in the bar's timezone, not elapsed hours.
    last_date = pd.Timestamp(indicators["time"].iloc[-1])
    ref_date = pd.Timestamp(cutoff_date) if cutoff_date else pd.Timestamp.now(tz=last_date.tz)
    age = (ref_date.date() - last_date.date()).days
    if age < 0 or age > settings.max_stale_days:
        return None

    # Liquidity floor.
    avg_value = float(
        (indicators["close"].tail(20) * indicators["volume"].tail(20)).mean()
    )
    if avg_value < settings.min_liquidity_value:
        return None

    def _f(col: str) -> float | None:
        value = last[col]
        return None if pd.isna(value) else float(value)

    return {
        "symbol": symbol,
        "date": last_date.strftime("%Y-%m-%d"),
        "close": float(last["close"]),
        "avg_value_traded": avg_value,
        "trailing_vol_pct": _f("trailing_vol_pct"),
        "bb_width_pct": _f("bb_width_pct"),
        "vwap_dev_pct": _f("vwap_dev_pct") if _f("vwap_dev_pct") is not None else 0.0,
        "pct_52w": _f("pct_52w") if _f("pct_52w") is not None else 50.0,
        "atr_ratio_5_20": _f("atr_ratio_5_20") if _f("atr_ratio_5_20") is not None else 1.0,
        "vol_z_abs": _f("vol_z_abs") if _f("vol_z_abs") is not None else 0.0,
    }


def compute_explosive_score(
    row: dict,
    weights: dict = SIGNAL_WEIGHTS,
    inverted: set = INVERTED_SIGNALS,
) -> float:
    """Weighted average of percentile ranks (ranks are precomputed)."""
    score = 0.0
    total_weight = 0.0
    for key, weight in weights.items():
        pct_rank = row.get(f"{key}_pctrank")
        if pct_rank is None or pd.isna(pct_rank):
            continue
        score += weight * pct_rank
        total_weight += weight
    return score / total_weight if total_weight > 0 else 0.0


def run_scanner(
    provider: DataProvider,
    settings: Settings,
    symbols: list[str] | None = None,
    cutoff_date: str | None = None,
    top_n: int = 20,
) -> dict:
    """Scan the universe and return ranked results."""
    if symbols is None:
        symbols = provider.symbols()

    results: list[dict] = []
    failed = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=settings.workers) as pool:
        futures = {
            pool.submit(get_latest_indicators, provider, sym, settings, cutoff_date): sym
            for sym in symbols
        }
        for future in concurrent.futures.as_completed(futures):
            try:
                row = future.result()
                if row is not None:
                    results.append(row)
                else:
                    failed += 1
            except Exception:
                failed += 1

    if not results:
        return {"error": "No symbols scanned successfully.", "rows": []}

    df = pd.DataFrame(results)

    for key in SIGNAL_WEIGHTS:
        if key not in df.columns:
            continue
        if key in INVERTED_SIGNALS:
            df[f"{key}_pctrank"] = 100 - (df[key].rank(pct=True) * 100)
        else:
            df[f"{key}_pctrank"] = df[key].rank(pct=True) * 100

    df["explosive_score"] = df.apply(
        lambda row: compute_explosive_score(row.to_dict()), axis=1
    )
    df = df.sort_values("explosive_score", ascending=False)

    columns = [
        "symbol",
        "date",
        "close",
        "avg_value_traded",
        "explosive_score",
        "trailing_vol_pct",
        "bb_width_pct",
        "vwap_dev_pct",
        "pct_52w",
        "atr_ratio_5_20",
        "vol_z_abs",
    ]
    out = df[columns].head(top_n).copy()

    rows = []
    for _, row in out.iterrows():
        rows.append(
            {
                "symbol": row["symbol"],
                "date": row["date"],
                "close": round(row["close"], 2),
                "avg_value_traded_m": round(row["avg_value_traded"] / 1_000_000, 1),
                "explosive_score": round(row["explosive_score"], 1),
                "trailing_vol_pct": round(row["trailing_vol_pct"], 1)
                if not pd.isna(row["trailing_vol_pct"])
                else None,
                "bb_width_pct": round(row["bb_width_pct"], 2)
                if not pd.isna(row["bb_width_pct"])
                else None,
                "vwap_dev_pct": round(row["vwap_dev_pct"], 2)
                if not pd.isna(row["vwap_dev_pct"])
                else None,
                "pct_52w": round(row["pct_52w"], 1) if not pd.isna(row["pct_52w"]) else None,
                "atr_ratio_5_20": round(row["atr_ratio_5_20"], 2)
                if not pd.isna(row["atr_ratio_5_20"])
                else None,
                "vol_z_abs": round(row["vol_z_abs"], 2)
                if not pd.isna(row["vol_z_abs"])
                else None,
            }
        )

    return {
        "n_scanned": len(results),
        "n_failed": failed,
        "top_n": min(top_n, len(rows)),
        "weights": SIGNAL_WEIGHTS,
        "inverted_signals": list(INVERTED_SIGNALS),
        "rows": rows,
    }


def print_results(scan_results: dict) -> None:
    """Print a ranked table."""
    if "error" in scan_results:
        print(f"Error: {scan_results['error']}")
        return

    print("\n" + "=" * 90)
    print("EXPLOSIVE STOCKS SCANNER")
    print("=" * 90)
    print(f"Scanned: {scan_results['n_scanned']} symbols (failed: {scan_results['n_failed']})")
    print(f"Showing: Top {scan_results['top_n']}")
    print()
    print("Weights:")
    for key, weight in scan_results["weights"].items():
        print(f"  {key}: {weight:.0%}")
    print(f"  Inverted signals: {', '.join(scan_results['inverted_signals'])}")
    print("-" * 90)

    header = ["Rank", "Symbol", "Score", "Vol%", "BB%", "VWAP%", "52W%", "ATR R", "VolZ", "Val(M)"]
    print(
        f"{header[0]:>5} {header[1]:<8} {header[2]:>7} {header[3]:>7} {header[4]:>7} "
        f"{header[5]:>7} {header[6]:>7} {header[7]:>7} {header[8]:>7} {header[9]:>8}"
    )
    print("-" * 90)

    for i, row in enumerate(scan_results["rows"], 1):
        score = row.get("explosive_score", 0) or 0
        vol = row.get("trailing_vol_pct", 0) or 0
        bb = row.get("bb_width_pct", 0) or 0
        vwap = row.get("vwap_dev_pct", 0) or 0
        pct52 = row.get("pct_52w", 0) or 0
        atr_r = row.get("atr_ratio_5_20", 0) or 0
        vol_z = row.get("vol_z_abs", 0) or 0
        val = row.get("avg_value_traded_m", 0) or 0
        print(
            f"{i:>5} {row['symbol']:<8} {score:>7.1f} {vol:>7.1f} {bb:>7.2f} "
            f"{vwap:>7.2f} {pct52:>7.1f} {atr_r:>7.2f} {vol_z:>7.2f} {val:>8.1f}"
        )

    print("-" * 90)
    print("Vol%   = annualised realised volatility (20 bars)")
    print("BB%    = Bollinger band width (% of price)")
    print("VWAP%  = price vs VWAP deviation")
    print("52W%   = position in 52-week range (lower = better here)")
    print("ATR R  = ATR(5)/ATR(20) (>1 = volatility expanding)")
    print("VolZ   = |volume z-score|")
    print("Val(M) = average daily value traded (local currency, millions)")


def export_results(
    scan_results: dict, output_dir: str, filename: str | None = None
) -> str:
    """Write ranked rows to CSV and return the path."""
    if filename is None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"explosive_scan_{stamp}.csv"

    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, filename)
    pd.DataFrame(scan_results["rows"]).to_csv(path, index=False)
    print(f"\nResults exported to: {path}")
    return path
