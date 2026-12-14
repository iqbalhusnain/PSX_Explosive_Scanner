# Explosive Scanner

A small, dependency-light screener that ranks a universe of stocks by how
"explosive" their recent price/volatility behaviour looks. It is a research and
watchlist tool — it does **not** place orders or connect to a broker.

## What it measures

For the latest bar of each symbol it computes five signals, percentile-ranks
them across the scan, and combines them into one `explosive_score` (0–100):

| Signal | Meaning | Direction |
|---|---|---|
| `trailing_vol_pct` | 20-bar annualised realised volatility | higher is better |
| `bb_width_pct` | Bollinger band width as % of price | lower is better |
| `vwap_dev_pct` | Price vs 20-bar VWAP, % | higher is better |
| `pct_52w` | Position inside the 52-week range | lower is better |
| `atr_ratio_5_20` | ATR(5) / ATR(20) — volatility expanding | higher is better |

A liquidity floor (average daily value traded over 20 bars) and a staleness
guard drop illiquid or out-of-date symbols before ranking.

## Install

```bash
python -m pip install -r requirements.txt
```

Requires Python 3.10+.

## Data

The scanner is **source-agnostic**. It reads any local directory of
`<SYMBOL>.parquet` files that contain `open`, `high`, `low`, `close`, `volume`
and a date (or index) column. No data is bundled, and no data is ever committed.

Set the directory with an environment variable (or a `.env` file copied from
`.env.example`):

```bash
# Windows PowerShell
$env:SCANNER_DATA_DIR = "path\to\your\parquet\folder"

# macOS / Linux
export SCANNER_DATA_DIR="path/to/your/parquet/folder"
```

If `SCANNER_DATA_DIR` is not set, the scanner runs on **built-in synthetic demo
data** so you can try it immediately. It clearly labels that run as synthetic.

## Run

```bash
# all symbols, top 20
python -m explosive_scanner --top 20

# export the result to CSV as well
python -m explosive_scanner --top 20 --export

# scan specific symbols only
python -m explosive_scanner --symbols AAA BBB CCC

# historical / as-of scan
python -m explosive_scanner --cutoff 2026-12-11

# run the built-in demo on purpose
python -m explosive_scanner --demo
```

After `pip install -e .` you can also use the `explosive-scan` command.

## Configuration

All settings come from environment variables, so nothing local is hard-coded:

| Variable | Default | Purpose |
|---|---|---|
| `SCANNER_DATA_DIR` | *(empty → synthetic demo)* | Folder of parquet files |
| `SCANNER_OUTPUT_DIR` | `explosive_scan_output` | Where `--export` writes |
| `SCANNER_MIN_LIQUIDITY_VALUE` | `10000000` | Minimum avg daily value traded |
| `SCANNER_MAX_STALE_DAYS` | `3` | Drop symbols older than this |
| `SCANNER_WORKERS` | `12` | Parallel loaders |

## Privacy / what is deliberately excluded

- **No data files** are in this repo. `.gitignore` excludes `data/`, `*.parquet`,
  `*.csv`, `*.db`, and similar.
- **No source identity**: no vendor names, URLs, credentials, or absolute paths
  appear in the code. The loader only knows "a folder of parquet OHLCV files".
- **No local config**: `.env` (and `private/`) are gitignored; only
  `.env.example` is committed.
- A test (`tests/test_no_data_tracked.py`) fails if a data-looking file is ever
  added to git.

Because this is a public repository, treat the data contract above as the
boundary: keep the connector that *creates* those parquet files outside the
repo.

## Tests

```bash
python -m pytest -q
```

## Published backtest results

`results/` holds deliberately published run artefacts: the Markdown report,
per-configuration trade logs (net of commission, sales tax and CGT) and metric
JSON. Raw market data still never enters the repository — only result files
under `results/` are exempted in `.gitignore`, and a test enforces that binary
formats (`.parquet`, `.db`, `.pkl`, ...) stay banned even there.

```bash
results/
└─ 2026-12-14_retrained-model/
   ├─ REPORT.md
   ├─ metrics.json
   └─ *_trades.csv, *_summary.json
```

## Project layout

```
explosive_scanner/
├─ explosive_scanner/
│  ├─ config.py          # env-var settings
│  ├─ data_provider.py   # DataProvider interface + local parquet + synthetic
│  ├─ indicators.py      # ATR, volatility, Bollinger, VWAP, 52w, ...
│  ├─ scanner.py         # scoring, ranking, export
│  └─ cli.py             # command line
├─ examples/make_demo_data.py
├─ results/                # published backtest artefacts (see above)
└─ tests/
```

## Disclaimer

For research only. Not investment advice. Past behaviour does not predict
future returns.
