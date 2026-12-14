"""Command-line entry point."""
from __future__ import annotations

import argparse
import json
import os
import time

from .config import load_settings
from .data_provider import LocalParquetProvider, SyntheticProvider
from .scanner import export_results, print_results, run_scanner
from .store import ScanStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Explosive stock screener")
    parser.add_argument("--top", type=int, default=20, help="number of rows to show")
    parser.add_argument("--symbols", type=str, nargs="+", default=None, help="subset of symbols")
    parser.add_argument("--export", action="store_true", help="export results to CSV")
    parser.add_argument(
        "--save",
        action="store_true",
        help="append results to the local Parquet history store",
    )
    parser.add_argument(
        "--history-dir",
        type=str,
        default=None,
        help="history store directory (default: <output_dir>/scan_history)",
    )
    parser.add_argument(
        "--store-stats",
        action="store_true",
        help="print history-store statistics and exit",
    )
    parser.add_argument(
        "--compact-store",
        action="store_true",
        help="deduplicate and consolidate the history store, then exit",
    )
    parser.add_argument("--cutoff", type=str, default=None, help="as-of date (YYYY-MM-DD)")
    parser.add_argument("--demo", action="store_true", help="force synthetic demo data")
    parser.add_argument("--data-dir", type=str, default=None, help="override the data directory")
    return parser


def _history_dir(args: argparse.Namespace, settings) -> str:
    return (
        args.history_dir
        or settings.history_dir
        or os.path.join(settings.output_dir, "scan_history")
    )


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    settings = load_settings()

    if args.store_stats or args.compact_store:
        store = ScanStore(_history_dir(args, settings))
        if args.compact_store:
            print(json.dumps(store.compact(), indent=2))
        print(json.dumps(store.stats(), indent=2))
        return

    data_dir = args.data_dir or settings.data_dir
    if args.demo or not data_dir:
        provider = SyntheticProvider()
        if not args.demo:
            print(
                "WARNING: SCANNER_DATA_DIR is not set - running on SYNTHETIC demo data, "
                "not real market data."
            )
    else:
        provider = LocalParquetProvider(data_dir)

    symbols = args.symbols if args.symbols else provider.symbols()

    print("=" * 90)
    print("EXPLOSIVE STOCK SCREENER")
    print("=" * 90)
    print(f"Data source: {provider.name}")
    print(f"Symbols available: {len(provider.symbols())}")
    print(f"Symbols this run: {len(symbols)}")
    print("=" * 90)

    started = time.time()
    results = run_scanner(
        provider,
        settings,
        symbols=symbols,
        cutoff_date=args.cutoff,
        top_n=args.top,
    )
    elapsed = time.time() - started

    if "error" in results:
        print(f"Scan failed: {results['error']}")
    else:
        print(f"Scan completed in {elapsed:.1f} seconds")
        print_results(results)
        if args.export:
            export_results(results, settings.output_dir)
        if args.save and results["rows"]:
            store = ScanStore(_history_dir(args, settings))
            written = store.append(results["rows"])
            print(
                f"\nSaved {written} row(s) to {store.root} "
                f"({store.stats()['rows']:,} rows in history)"
            )

    print("\n" + "=" * 90)
    print("Done.")
    print("=" * 90)


if __name__ == "__main__":
    main()
