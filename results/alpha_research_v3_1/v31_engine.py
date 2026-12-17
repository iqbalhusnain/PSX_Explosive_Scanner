"""Corrected research engine for V3.1 and V4.

Canonical conventions
---------------------
* Every internal return, alpha, excess return, cost and confidence interval is
  a DECIMAL fraction: 1% == 0.01 == 100 bps.  Presentation helpers append
  ``_bps`` or ``_pct`` and are used only at the report boundary.
* Signals and universe memberships are formed from information available at the
  close of session t.  Orders are attempted at the open of t+1.
* Benchmarks, factors and strategies share the same execution timing.
  Benchmark/factor weights formed at t are held from the open of t+1.
* Untradeable, suspended, locked, stale or delisted names are logged.  Their
  weight is carried and marked at the last close; they are never silently
  removed to make a backtest look better.
* The V1 ``costs.py`` module remains the single source of truth for scheduled
  charges.  Spread, slippage and impact are explicit, reported assumptions.
* No historical period is an untouched holdout.  All 2015-2026 data is
  development data; walk-forward is a stability diagnostic only.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

warnings.filterwarnings("ignore", category=FutureWarning)

HERE = Path(__file__).resolve().parent
V2_DIR = Path(os.environ.get("V2_DIR", str(HERE.parent / "alpha_research_v2")))
V1_DIR = Path(os.environ.get("V1_DIR", str(HERE.parent / "alpha_research_20261214")))
RESEARCH_FILE = Path(os.environ.get(
    "V3_1_RESEARCH", str(V2_DIR / "daily_research.parquet")))
OUT = Path(os.environ.get("V3_1_OUT", str(HERE)))
RESULTS = OUT / "results"
for _d in (RESULTS, OUT / "equity_curves", OUT / "trade_logs",
           OUT / "reports", OUT / "tests"):
    _d.mkdir(parents=True, exist_ok=True)

BPS = 1.0e-4
TRADING_DAYS = 252
SEED = 20261214
HORIZONS = (1, 5, 10, 20, 40, 60, 90, 120)
LOCK_UP = 0.075
LOCK_DOWN = 0.075
STALE_GAP = 1

# Columns actually available in the V2 research parquet.
BASE_COLS = [
    "date", "symbol", "sector", "eligible", "extreme_move", "entry_unbuyable",
    "bar_no", "Gap Sessions", "Volume", "Raw Open", "Raw High", "Raw Low",
    "Raw Close", "Open", "High", "Low", "Close", "adj_open", "adj_high",
    "adj_low", "adj_close", "value_rs", "adv20_rs_m", "log_value", "vol_10",
    "vol_20", "vol_60", "wick_tail_10", "wick_z_60", "dist_ma_200",
    "amihud_20", "ret1", "ret_10", "ret_20", "ret_60", "ret_120", "ret_252",
    "mom_20", "mom_60", "mom_252", "beta_120", "resid_mom_20", "resid_mom_60",
    "rel_sec_60", "rel_mkt_252", "adv20", "adj_event",
]

MATRIX_COLS = [
    "adj_open", "adj_close", "adj_high", "adj_low", "Raw Open", "Raw Close",
    "adv20_rs_m", "vol_20", "vol_z_20", "bar_no", "Volume", "Gap Sessions",
    "eligible", "extreme_move", "entry_unbuyable", "dist_ma_200", "sector",
    "donch_close_252", "donch_hl_252", "dist_hi_close_252", "dist_hi_hl_252",
    "resid_mom_252", "sec_rel_252", "breadth_200", "inv_vol_20",
    "inv_wick_10", "ret_252", "ret1",
]


# ---------------------------------------------------------------------------
# V1 cost model is the single source of truth
# ---------------------------------------------------------------------------
def _load_v1_costs():
    candidates = [
        V1_DIR / "costs.py",
        HERE / "costs.py",
        HERE.parent / "alpha_research_20261214" / "costs.py",
        HERE.parent / "alpha_research_v3_1" / "costs.py",
    ]
    path = next((p for p in candidates if p.exists()), None)
    if path is None:
        raise FileNotFoundError(
            "costs.py not found. Checked: " + ", ".join(str(p) for p in candidates)
        )
    spec = importlib.util.spec_from_file_location("v1_costs_v31", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["v1_costs_v31"] = mod
    spec.loader.exec_module(mod)
    return mod


V1_COSTS = _load_v1_costs()
COST = V1_COSTS.CostModel()


def one_way_cost(raw_price, half_spread_bps: float = 10.0,
                 impact_bps: float = 0.0, costs_enabled: bool = True) -> float:
    """One executed leg as a DECIMAL fraction of traded notional.

    costs_enabled=False disables ALL costs (scheduled + spread + impact) for
    deterministic synthetic tests. When enabled, scheduled brokerage/exchange
    charges always apply; zero spread/impact do NOT disable scheduled charges.
    """
    if not bool(costs_enabled):
        return 0.0
    p = float(raw_price)
    if not np.isfinite(p) or p <= 0:
        return (float(half_spread_bps) + float(impact_bps)) * BPS
    trade = COST.one_way(p, 1.0, schedule=COST.schedule)
    scheduled = (trade.commission + trade.other_charges) / (p * 1.0)
    return scheduled + (float(half_spread_bps) + float(impact_bps)) * BPS


def round_trip_cost(raw_price, half_spread_bps: float = 10.0,
                    impact_bps: float = 0.0, costs_enabled: bool = True) -> float:
    p = float(raw_price)
    if not np.isfinite(p) or p <= 0:
        return np.nan
    return 2.0 * one_way_cost(p, half_spread_bps, impact_bps, costs_enabled=costs_enabled)


def cost_matrix(rawpx: pd.DataFrame, half_spread_bps: float = 10.0,
                impact_bps: float = 0.0,
                costs_enabled: bool = True) -> np.ndarray:
    """Vectorised V1 schedule on EXECUTION-DAY RAW OPEN prices.

    costs_enabled=False disables ALL costs for deterministic synthetic tests.
    When enabled, scheduled brokerage/exchange charges always apply; zero
    spread/impact do NOT disable scheduled charges.
    """
    p = rawpx.to_numpy(dtype=float)
    if not bool(costs_enabled):
        return np.zeros_like(p, dtype=float)
    broker = np.where(p <= COST.price_threshold,
                      COST.cheap_fixed_per_share / np.where(p > 0, p, np.nan) * 1.0e4,
                      0.0015 * 1.0e4)
    scheduled_bps = broker * (1.0 + COST.sales_tax) + COST.other_bps_side
    bps = scheduled_bps + float(half_spread_bps) + float(impact_bps)
    return np.nan_to_num(bps * BPS, nan=np.inf, posinf=np.inf, neginf=0.0)


# ---- explicit unit conversions -------------------------------------------
def to_bps(x):
    return np.asarray(x, dtype=float) * 10000.0


def to_pct(x):
    return np.asarray(x, dtype=float) * 100.0


def from_bps(x):
    return np.asarray(x, dtype=float) / 10000.0


def from_pct(x):
    return np.asarray(x, dtype=float) / 100.0


def bps_to_pct(x):
    return to_pct(from_bps(x))


def pct_to_bps(x):
    return to_bps(from_pct(x))


# ---------------------------------------------------------------------------
# IO and reproducibility
# ---------------------------------------------------------------------------
def _json_default(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, (pd.Timestamp, Path)):
        return str(o)
    raise TypeError(type(o))


def write_json(path, obj) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, default=_json_default)


def read_json(path):
    with Path(path).open(encoding="utf-8") as fh:
        return json.load(fh)


def write_md(path, lines) -> None:
    flat = []
    for x in lines:
        flat.extend(str(i) for i in x) if isinstance(x, (list, tuple)) else flat.append(str(x))
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(flat) + "\n", encoding="utf-8")


def md_table(rows, header, nd=4) -> list[str]:
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        cells = []
        for x in r:
            if isinstance(x, (float, np.floating)):
                cells.append("nan" if not np.isfinite(x) else f"{x:,.{nd}f}")
            elif isinstance(x, (int, np.integer)):
                cells.append(f"{int(x):,}")
            elif isinstance(x, (bool, np.bool_)):
                cells.append(str(bool(x)))
            else:
                cells.append(str(x))
        out.append("| " + " | ".join(cells) + " |")
    return out


def input_fingerprint() -> dict:
    import hashlib
    h = hashlib.sha256()
    with RESEARCH_FILE.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 22), b""):
            h.update(chunk)
    v1 = (V1_DIR / "costs.py").read_bytes()
    return {
        "research_file": RESEARCH_FILE.name,
        "research_sha256": h.hexdigest(),
        "research_bytes": RESEARCH_FILE.stat().st_size,
        "costs_sha256": hashlib.sha256(v1).hexdigest(),
        "seed": SEED,
        "canonical_units": "decimal returns; 1 = 100% = 10000 bps",
    }


def load_raw() -> pd.DataFrame:
    import pyarrow.parquet as pq
    avail = set(pq.ParquetFile(RESEARCH_FILE).schema_arrow.names)
    cols = [c for c in BASE_COLS if c in avail]
    missing = [c for c in BASE_COLS if c not in avail]
    if missing:
        print("missing source columns (documented):", missing)
    df = pd.read_parquet(RESEARCH_FILE, columns=cols)
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values(["symbol", "date"]).reset_index(drop=True)


def _pivot(df: pd.DataFrame, col: str, calendar, symbols) -> pd.DataFrame:
    if col not in df.columns:
        return pd.DataFrame(np.nan, index=calendar, columns=symbols)
    return (df.pivot(index="date", columns="symbol", values=col)
              .reindex(index=calendar, columns=symbols))


# ---------------------------------------------------------------------------
# Standardised, trailing-only features and executable forward labels
# ---------------------------------------------------------------------------
def add_features(panel: pd.DataFrame) -> pd.DataFrame:
    """Add standardised 0-1 channels and decimal forward returns.

    The inherited 252-day Donchian used rolling closes on a -0.5..+0.5 scale.
    Here both close-based and high/low-based channels use a 0-1 scale.  All
    rolling windows are trailing; any value on date t uses t and earlier only.
    """
    out = panel.sort_values(["symbol", "date"]).reset_index(drop=True).copy()
    g = out.groupby("symbol", sort=False)

    for w in (20, 60, 126, 189, 252):
        c_hi = g["adj_close"].rolling(w, min_periods=w).max().reset_index(level=0, drop=True)
        c_lo = g["adj_close"].rolling(w, min_periods=w).min().reset_index(level=0, drop=True)
        rng = (c_hi - c_lo).replace(0, np.nan)
        out[f"donch_close_{w}"] = ((out["adj_close"] - c_lo) / rng).clip(0, 1)
        out[f"dist_hi_close_{w}"] = (out["adj_close"] / c_hi - 1.0)
        h_hi = g["adj_high"].rolling(w, min_periods=w).max().reset_index(level=0, drop=True)
        h_lo = g["adj_low"].rolling(w, min_periods=w).min().reset_index(level=0, drop=True)
        h_rng = (h_hi - h_lo).replace(0, np.nan)
        out[f"donch_hl_{w}"] = ((out["adj_close"] - h_lo) / h_rng).clip(0, 1)
        out[f"dist_hi_hl_{w}"] = (out["adj_close"] / h_hi - 1.0)

    # Trend strength and efficiency, unchanged economically but trailing only.
    logp = np.log(out["adj_close"].clip(lower=1e-9))
    out["_logp"] = logp
    for w in (126, 252):
        x = np.arange(w, dtype=float)
        xc = x - x.mean()
        denom = float(xc @ xc)
        roll_mean = g["_logp"].rolling(w, min_periods=w).mean().reset_index(level=0, drop=True)
        yc = out["_logp"] - roll_mean
        num = g["_logp"].rolling(
            w, min_periods=w).apply(lambda a: float(xc @ (a - a.mean())), raw=True
        ).reset_index(level=0, drop=True)
        ss_tot = g["_logp"].rolling(
            w, min_periods=w).apply(lambda a: float(((a - a.mean()) ** 2).sum()), raw=True
        ).reset_index(level=0, drop=True)
        out[f"trend_r2_{w}"] = (num ** 2 / (denom * ss_tot.replace(0, np.nan))).clip(0, 1)
    out["eff_252"] = (out["adj_close"] - g["adj_close"].shift(252)).abs() / (
        g["adj_close"].rolling(253, min_periods=253).apply(
            lambda a: float(np.abs(np.diff(a)).sum()), raw=True
        ).reset_index(level=0, drop=True).replace(0, np.nan))
    out.drop(columns=["_logp"], inplace=True)

    # Observable controls.  ret_* are percent in V2; convert to decimal.
    out["resid_mom_252"] = out["ret_252"] / 100.0 - out["beta_120"] * (
        out.groupby("date")["ret_252"].transform("mean") / 100.0)
    sec_mean = out.groupby(["date", "sector"])["ret_252"].transform("mean")
    out["sec_rel_252"] = out["ret_252"] / 100.0 - sec_mean / 100.0
    out["breadth_200"] = out.groupby("date")["dist_ma_200"].transform(
        lambda s: (s > 0).mean())
    out["mkt_ret_20"] = out.groupby("date")["ret_20"].transform("mean") / 100.0
    out["mkt_vol_20"] = out.groupby("date")["ret1"].transform("std") * np.sqrt(TRADING_DAYS)
    out["inv_vol_20"] = -out["vol_20"]
    out["inv_wick_10"] = -out["wick_tail_10"]
    out["dist_hi_252_dec"] = out["dist_hi_close_252"]
    out["resid_mom_60_dec"] = out["resid_mom_60"] / 100.0 if "resid_mom_60" in out else out["resid_mom_60"]

    # Executable forward labels: signal at t close, entry at t+1 open,
    # exit at t+h close.  Missing bars produce NaN, never stale substitutes.
    cal = pd.DatetimeIndex(sorted(out["date"].unique()))
    syms = pd.Index(sorted(out["symbol"].unique()))
    close = _pivot(out, "adj_close", cal, syms)
    openp = _pivot(out, "adj_open", cal, syms)
    high = _pivot(out, "adj_high", cal, syms)
    low = _pivot(out, "adj_low", cal, syms)
    entry = openp.shift(-1)
    for h in HORIZONS:
        exit_px = close.shift(-h)
        lab = (exit_px / entry - 1.0).replace([np.inf, -np.inf], np.nan)
        lab.index.name = "date"
        lab.columns.name = "symbol"
        s = lab.stack().rename(f"fwd_ret_{h}")
        out = out.merge(s.reset_index(), on=["date", "symbol"], how="left")
    for h in (20, 60):
        mfe = high.rolling(h, min_periods=1).max().shift(-h) / entry - 1.0
        mae = low.rolling(h, min_periods=1).min().shift(-h) / entry - 1.0
        for name, mat in ((f"fwd_mfe_{h}", mfe), (f"fwd_mae_{h}", mae)):
            mat = mat.replace([np.inf, -np.inf], np.nan)
            mat.index.name, mat.columns.name = "date", "symbol"
            out = out.merge(mat.stack().rename(name).reset_index(),
                            on=["date", "symbol"], how="left")
    return out.sort_values(["symbol", "date"]).reset_index(drop=True)


def pit_universe(panel: pd.DataFrame, min_price: float = 20.0,
                 min_adv_m: float = 25.0, min_bars: int = 250) -> pd.DataFrame:
    """Point-in-time universe known at close t.

    Deliberately does NOT filter on ``entry_unbuyable``: that column is derived
    from the NEXT session's open and would be look-ahead at selection time.
    """
    u = panel[panel["eligible"].astype(bool)].copy()
    u = u[u["bar_no"] >= min_bars]
    u = u[u["Raw Close"] >= min_price]
    u = u[u["adv20_rs_m"] >= min_adv_m]
    u = u[u["Volume"] > 0]
    u = u[~u["extreme_move"].astype(bool)]
    if "Gap Sessions" in u.columns:
        u = u[u["Gap Sessions"] <= STALE_GAP]
    return u.sort_values(["date", "symbol"]).reset_index(drop=True)


def prepare_matrices(panel: pd.DataFrame, calendar=None, symbols=None,
                     cols=None) -> dict:
    if calendar is None:
        calendar = pd.DatetimeIndex(sorted(panel["date"].unique()))
    if symbols is None:
        symbols = pd.Index(sorted(panel["symbol"].unique()))
    cols = list(dict.fromkeys(cols or MATRIX_COLS))
    d = panel[panel["date"].isin(calendar)]
    M = {c: _pivot(d, c, calendar, symbols) for c in cols}
    M["calendar"] = calendar
    M["symbols"] = symbols
    M["close_ffill"] = M["adj_close"].ffill()
    M["prev_close"] = M["adj_close"].shift(1)
    M["rawpx_ffill"] = M["Raw Close"].ffill()
    bool_cols = ("eligible", "extreme_move", "entry_unbuyable")
    for c in bool_cols:
        if c in M:
            M[c] = M[c].fillna(False).infer_objects(copy=False).astype(bool)
    return M


def pit_from_matrices(M: dict, min_price: float = 20.0,
                      min_adv_m: float = 25.0, min_bars: int = 250) -> pd.DataFrame:
    gap = M.get("Gap Sessions", pd.DataFrame(1.0, index=M["calendar"], columns=M["symbols"]))
    ok = (M["eligible"] & ~M["extreme_move"] &
          (M["bar_no"] >= min_bars) &
          (M["Raw Close"] >= min_price) &
          (M["adv20_rs_m"] >= min_adv_m) &
          (M["Volume"] > 0) & (gap <= STALE_GAP) &
          np.isfinite(M["adj_close"].to_numpy()))
    return pd.DataFrame(ok, index=M["calendar"], columns=M["symbols"])


def execution_status(M: dict, i: int, prev_ix: int | None = None) -> dict:
    """Execution feasibility known at the open of calendar[i]."""
    if prev_ix is None:
        prev_ix = i - 1
    op = M["adj_open"].iloc[i].to_numpy(float)
    pc = M["adj_close"].iloc[prev_ix].to_numpy(float)
    gap = M["Gap Sessions"].iloc[i].fillna(99).to_numpy(float)
    valid = np.isfinite(op) & (op > 0) & (gap <= STALE_GAP)
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = op / pc
    buy_ok = valid & (ratio < (1.0 + LOCK_UP))
    sell_ok = valid & (ratio > (1.0 - LOCK_DOWN))
    stale = (~np.isfinite(M["adj_close"].iloc[i].to_numpy(float))) | (gap > STALE_GAP)
    return {"buy": buy_ok, "sell": sell_ok, "valid": valid, "stale": stale,
            "open": op, "ratio": ratio}


# ---------------------------------------------------------------------------
# Lagged weighted-book returns used by benchmarks and factor spreads
# ---------------------------------------------------------------------------
def simulate_weighted_book(M: dict, weights: pd.DataFrame,
                           half_spread_bps: float = 10.0,
                           normalise: bool = True,
                           start: int = 1,
                           costs_enabled: bool = True) -> dict:
    """Execute target weights at next open, carrying actual executed holdings.

    Accounting model (long-only benchmark path, normalise=True):
    - Starts in cash (no pre-entry gap exposure).
    - Target is `weights.loc[t-1]` (formed after close t-1), executed at open t.
    - Holdings are tracked in SHARES (not target weights) and drift with prices.
    - Turnover is computed from actual pre-trade drifted positions to target.
    - Suspensions: no execution while locked; mark at last valid close; reopening
      move is captured when a valid open/close appears.
    - Costs are charged on actual executed turnover at execution-day RAW OPEN.
    - Gross and net books are tracked separately so costs do not distort gross.
      Cash may go slightly negative by cost amount (funding convention).

    Long-short/factor path (normalise=False): signed target weights are explicit
    notional exposures, no normalisation. Costs charged on absolute turnover.
    """
    cal = M["calendar"]
    n = len(cal)
    close = M["close_ffill"].to_numpy(float)
    op = M["adj_open"].to_numpy(float)
    last_valid_close = M["adj_close"].ffill().to_numpy(float)
    prev_mark = M["adj_close"].ffill().shift(1).to_numpy(float)
    raw_open = M["Raw Open"].reindex(index=cal).to_numpy(float) if "Raw Open" in M else op
    raw_cost_px = np.where(np.isfinite(raw_open) & (raw_open > 0), raw_open,
                           np.where(np.isfinite(op) & (op > 0), op, np.nan))
    cm = cost_matrix(pd.DataFrame(raw_cost_px, index=cal, columns=M["symbols"]),
                     half_spread_bps, impact_bps=0.0, costs_enabled=costs_enabled)
    W = weights.reindex(index=cal, columns=M["symbols"]).fillna(0.0).to_numpy(float)
    m = W.shape[1]

    gross = pd.Series(index=cal[1:], dtype=float)
    net = gross.copy(); turn = gross.copy(); cost_s = gross.copy(); diag = []

    def _step(nav, shares, i, apply_costs):
        st = execution_status(M, i)
        can_buy = st["buy"]; can_sell = st["sell"]; can_trade = can_buy & can_sell
        nav_prev = nav
        # opening marks
        open_px = np.where(np.isfinite(op[i]) & (op[i] > 0), op[i], np.nan)
        mark_open = np.where(np.isfinite(open_px), open_px,
                             np.where(np.isfinite(prev_mark[i]) & (prev_mark[i] > 0), prev_mark[i], 0.0))
        open_val = np.where(shares != 0.0, shares * mark_open, 0.0)
        nav_open = float(open_val.sum()) + max(0.0, nav_prev - float(np.where(shares != 0.0, shares * prev_mark[i], 0.0).sum()))

        tgt = np.nan_to_num(W[i - 1], nan=0.0, posinf=0.0, neginf=0.0)
        if not normalise:
            # Signed notional path: target weights as fraction of NAV.
            new_val = tgt * nav_open
            blocked = ((new_val > open_val) & (~can_buy)) | ((new_val < open_val) & (~can_sell))
            new_val = np.where(blocked, open_val, new_val)
        else:
            locked = (shares != 0.0) & (~can_trade)
            locked_val = np.where(locked, open_val, 0.0)
            free_budget = max(0.0, nav_open - float(locked_val.sum()))
            free_mask = can_trade & (~locked)
            tgt_free = np.where(free_mask, np.maximum(tgt, 0.0), 0.0)
            denom = float(tgt_free.sum())
            desired_free = tgt_free * (free_budget / denom) if denom > 0 else np.zeros_like(tgt_free)
            new_val = locked_val + desired_free
            # block direction locks
            blocked = ((new_val > open_val) & (~can_buy)) | ((new_val < open_val) & (~can_sell))
            new_val = np.where(blocked, open_val, new_val)

        trade_amt = np.abs(new_val - open_val)
        # Fund buy costs from cash: scale buys if buy notional+cost exceeds cash
        # (same convention as previous V3.3 production accounting).
        if apply_costs:
            buys = np.maximum(new_val - open_val, 0.0)
            sells = np.maximum(open_val - new_val, 0.0)
            sell_proceeds_net = float((sells * (1.0 - cm[i])).sum())
            buy_budget = max(0.0, float(nav_prev - np.where(shares != 0.0, shares * prev_mark[i], 0.0).sum()) + sell_proceeds_net)
            buy_cost = float((buys * (1.0 + cm[i])).sum())
            if buy_cost > buy_budget + 1e-12 and buy_cost > 0:
                scale_b = min(1.0, buy_budget / buy_cost)
                new_val = open_val - sells + buys * scale_b
                trade_amt = np.abs(new_val - open_val)
        turnover = float(trade_amt.sum()) / max(nav_open, 1e-12)
        cost_dollars = float((trade_amt * cm[i]).sum()) if apply_costs else 0.0
        cfrac = cost_dollars / max(nav_open, 1e-12)
        # execute SHARE trades at the open mark
        with np.errstate(invalid="ignore", divide="ignore"):
            shares_new = np.where(np.isfinite(open_px) & (open_px > 0), new_val / open_px, shares)
        # for locked/suspended positions keep exact previous share count
        shares_new = np.where(np.isclose(new_val, open_val, rtol=0.0, atol=1e-15), shares, shares_new)
        shares_new = np.nan_to_num(shares_new, nan=0.0, posinf=0.0, neginf=0.0)
        cash_close = nav_open - float(new_val.sum()) - cost_dollars

        # Closing mark uses raw close when valid, otherwise the ffill close.
        # A missing open together with a valid close is therefore captured in
        # full at the close mark instead of being silently dropped.
        close_val = float(np.sum(shares_new * np.where(np.isfinite(close[i]), close[i],
                                 np.where(np.isfinite(last_valid_close[i]), last_valid_close[i], 0.0))))
        nav_close = cash_close + close_val
        ret = nav_close / max(nav_prev, 1e-12) - 1.0
        meta = {"turnover": turnover, "cost": cfrac, "nav": nav_close,
                "n_stale": int((~can_trade & (shares != 0.0)).sum()),
                "n_untradeable": int((~can_trade).sum()),
                "stale_value": float(np.where((~can_trade) & (shares != 0.0), open_val, 0.0).sum())}
        return nav_close, shares_new, ret, meta

    nav_g = 1.0; nav_n = 1.0
    shares_g = np.zeros(m, dtype=float); shares_n = np.zeros(m, dtype=float)
    for i in range(start, n):
        nav_g, shares_g, rg, _ = _step(nav_g, shares_g, i, False)
        nav_n, shares_n, rn, mn = _step(nav_n, shares_n, i, True)
        dt = cal[i]
        gross.loc[dt] = rg; net.loc[dt] = rn
        turn.loc[dt] = mn["turnover"]; cost_s.loc[dt] = mn["cost"]
        diag.append({"date": dt, "n_stale": mn["n_stale"], "n_untradeable": mn["n_untradeable"],
                     "turnover": mn["turnover"], "cost": mn["cost"], "stale_value": mn["stale_value"], "nav": mn["nav"]})
    return {"gross": gross, "net": net, "turnover": turn, "cost": cost_s,
            "diagnostics": pd.DataFrame(diag)}


def _normalised(valid: pd.DataFrame, affinity: pd.DataFrame | None = None) -> pd.DataFrame:
    raw = valid.astype(float)
    if affinity is not None:
        raw = raw * affinity.fillna(0.0).clip(lower=0.0)
    den = raw.sum(axis=1).replace(0, np.nan)
    return raw.div(den, axis=0).fillna(0.0)


def build_benchmarks(M: dict, half_spread_bps: float = 10.0,
                     min_price: float = 20.0, min_adv_m: float = 25.0,
                     min_bars: int = 250, costs_enabled: bool = True) -> dict:
    """A/B implementable benchmarks plus PIT diagnostic counts."""
    valid = pit_from_matrices(M, min_price, min_adv_m, min_bars)
    ew = _normalised(valid)
    advw = _normalised(valid, M["adv20_rs_m"])
    out = {}
    for name, W in (("ew", ew), ("advw", advw)):
        out[name] = simulate_weighted_book(M, W, half_spread_bps, normalise=True,
                                           costs_enabled=costs_enabled)
    daily = out["ew"]["diagnostics"][["date", "n_stale", "n_untradeable"]].copy()
    daily["n_eligible"] = valid.sum(axis=1).reindex(daily["date"]).to_numpy()
    out["universe"] = valid
    out["weights"] = {"ew": ew, "advw": advw}
    out["diagnostics"] = daily
    return out


def build_factors(M: dict, panel: pd.DataFrame, bmk: dict,
                  half_spread_bps: float = 10.0,
                  features=None) -> pd.DataFrame:
    """Lagged-rank factor spreads, DECIMAL returns.

    Long and short legs are formed at t from the PIT universe and executed at
    t+1 open.  Both gross and net (one-leg cost on each side) are returned.
    """
    features = features or [
        "size", "lowvol", "momentum", "donch", "liquidity",
        "dist_hi", "resid_mom_252", "inv_wick", "inv_vol",
    ]
    src = {
        "size": ("log_value", -1.0), "lowvol": ("vol_20", -1.0),
        "momentum": ("ret_252", 1.0), "donch": ("donch_close_252", 1.0),
        "dist_hi": ("dist_hi_close_252", 1.0),
        "resid_mom_252": ("resid_mom_252", 1.0),
        "inv_wick": ("wick_tail_10", -1.0), "inv_vol": ("vol_20", -1.0),
        "liquidity": ("adv20_rs_m", 1.0),
    }
    cal, syms = M["calendar"], M["symbols"]
    idx = cal[1:]
    out = pd.DataFrame(index=idx)
    out["market_ew"] = bmk["ew"]["gross"].reindex(idx).to_numpy()
    out["market_advw"] = bmk["advw"]["gross"].reindex(idx).to_numpy()
    out["market_ew_net"] = bmk["ew"]["net"].reindex(idx).to_numpy()
    out["market_advw_net"] = bmk["advw"]["net"].reindex(idx).to_numpy()

    pit_mask = pit_from_matrices(M).reindex(index=cal, columns=syms).fillna(False).astype(bool)
    try:
        u = pit_universe(panel)
        if isinstance(u, pd.DataFrame) and {"date", "symbol"}.issubset(u.columns):
            u_mask = (
                u.assign(_ok=True)
                 .pivot(index="date", columns="symbol", values="_ok")
                 .reindex(index=cal, columns=syms)
                 .fillna(False)
                 .astype(bool)
            )
            pit_mask = pit_mask & u_mask
    except Exception:
        pass

    for name in features:
        if name not in src:
            continue
        col, sign = src[name]
        if col in M:
            col_df = M[col].reindex(index=cal, columns=syms)
        elif col in panel.columns:
            col_df = (
                panel.pivot(index="date", columns="symbol", values=col)
                .reindex(index=cal, columns=syms)
            )
        else:
            continue
        ranks = col_df.where(pit_mask).rank(axis=1, pct=True, ascending=True)
        if sign < 0:
            ranks = 1.0 - ranks
        hi = (ranks >= 0.8).astype(float)
        lo = (ranks <= 0.2).astype(float)
        hi = hi.div(hi.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
        lo = lo.div(lo.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
        res = simulate_weighted_book(M, hi - lo, half_spread_bps, normalise=False)
        out[name] = res["gross"].reindex(idx).to_numpy()
        out[f"{name}_net"] = res["net"].reindex(idx).to_numpy()
    return out.fillna(0.0)


# ---------------------------------------------------------------------------
# Inference: decimal throughout, honest sample counts
# ---------------------------------------------------------------------------
def hac_t(x, lags: int = 0) -> float:
    s = pd.Series(x, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    if len(s) < 3:
        return np.nan
    try:
        fit = sm.OLS(s.to_numpy(), np.ones(len(s))).fit(
            cov_type="HAC", cov_kwds={"maxlags": max(0, int(lags))})
        se = float(fit.bse[0])
        return float(s.mean() / se) if se > 0 and np.isfinite(se) else np.nan
    except Exception:
        return np.nan


def block_bootstrap_ci(x, block: int = 5, n_boot: int = 3000,
                       seed: int = SEED) -> tuple[float, float]:
    s = pd.Series(x, dtype=float).replace([np.inf, -np.inf], np.nan).dropna().to_numpy()
    n = len(s)
    if n < block * 3:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=(n_boot, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n_boot, -1)[:, :n]
    means = s[idx].mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def effective_n(x, max_lag: int = 20) -> float:
    s = pd.Series(x, dtype=float).replace([np.inf, -np.inf], np.nan).dropna().to_numpy()
    n = len(s)
    if n < 3:
        return np.nan
    d = s - s.mean()
    v = float(d @ d) / n
    if v <= 0:
        return np.nan
    rho = 0.0
    for k in range(1, min(max_lag, n - 2) + 1):
        rho += (1.0 - k / (max_lag + 1.0)) * float(d[k:] @ d[:-k]) / (n * v)
    return float(np.clip(n / (1.0 + 2.0 * rho), 1.0, n))


def bh_fdr(p) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    ok = np.isfinite(p)
    q = np.full(p.shape, np.nan)
    pp = p[ok]
    n = len(pp)
    if not n:
        return q
    order = np.argsort(pp)
    ranked = pp[order] * n / (np.arange(n) + 1.0)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(ranked, 0, 1)
    q[ok] = out
    return q


def perf_stats(returns: pd.Series, bench: pd.Series | None = None,
               hac_lags: int = 5, n_regression: int | None = None) -> dict:
    """Decimal performance; performance and regression counts are separate."""
    r = pd.Series(returns, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    if r.empty:
        return {"n_performance": 0, "n_regression": n_regression}
    eq = (1.0 + r).cumprod()
    yrs = len(r) / TRADING_DAYS
    mu, sd = float(r.mean()), float(r.std(ddof=1))
    lo, hi = block_bootstrap_ci(r)
    out = {
        "n_performance": int(len(r)),
        "n_regression": int(n_regression) if n_regression is not None else None,
        "years": float(yrs),
        "total": float(eq.iloc[-1] - 1.0),
        "ann": float(eq.iloc[-1] ** (1.0 / max(yrs, 1e-12)) - 1.0),
        "ann_vol": float(sd * np.sqrt(TRADING_DAYS)),
        "sharpe": float(mu / sd * np.sqrt(TRADING_DAYS)) if sd > 0 else np.nan,
        "sortino": float(mu / r[r < 0].std(ddof=1) * np.sqrt(TRADING_DAYS))
        if (r < 0).any() and r[r < 0].std(ddof=1) > 0 else np.nan,
        "max_dd": float((eq / eq.cummax() - 1.0).min()),
        "hit": float((r > 0).mean()), "mean": mu,
        "hac_t": hac_t(r, hac_lags), "ci_lo": lo, "ci_hi": hi,
        "ess": effective_n(r),
    }
    if bench is not None:
        b = pd.Series(bench, dtype=float).reindex(r.index)
        ok = r.notna() & b.notna()
        ex = (r - b)[ok]
        out["n_excess"] = int(ok.sum())
        out["excess"] = float(ex.mean())
        out["excess_t"] = hac_t(ex, hac_lags)
        elo, ehi = block_bootstrap_ci(ex)
        out["excess_ci_lo"], out["excess_ci_hi"] = elo, ehi
        if ok.any():
            out["bench_total"] = float((1.0 + b[ok]).prod() - 1.0)
    return out


def factor_regression(returns: pd.Series, factors: pd.DataFrame,
                      hac_lags: int = 5, n_performance: int | None = None) -> dict:
    """Intersection-only HAC regression; no zero filling, no n overwrite."""
    y = pd.Series(returns, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    x = factors.reindex(y.index)
    idx = y.index.intersection(x.dropna(how="all").index)
    y, x = y.loc[idx].astype(float), x.loc[idx].astype(float)
    if len(y) < 30:
        return {"n_regression": int(len(y)), "n_performance": n_performance,
                "alpha": np.nan, "alpha_t": np.nan}
    X = sm.add_constant(x, has_constant="add")
    fit = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": int(hac_lags)})
    ci = fit.conf_int()
    vif = {}
    for c in x.columns:
        if x[c].std(ddof=1) == 0:
            vif[c] = np.nan
        else:
            z = sm.OLS(x[c], sm.add_constant(x.drop(columns=c))).fit()
            vif[c] = float(1.0 / max(1.0 - z.rsquared, 1e-12))
    finite_vif = [v for v in vif.values() if np.isfinite(v)]
    out = {
        "n_regression": int(len(y)), "n_performance": n_performance,
        "alpha": float(fit.params["const"]), "alpha_t": float(fit.tvalues["const"]),
        "alpha_lo": float(ci.loc["const", 0]), "alpha_hi": float(ci.loc["const", 1]),
        "r2": float(fit.rsquared), "cond": float(np.linalg.cond(X.to_numpy())),
        "vif_max": float(max(finite_vif)) if finite_vif else np.nan,
        "vif": vif,
    }
    for c in x.columns:
        out[f"beta_{c}"] = float(fit.params[c])
        out[f"t_{c}"] = float(fit.tvalues[c])
        out[f"beta_{c}_lo"] = float(ci.loc[c, 0])
        out[f"beta_{c}_hi"] = float(ci.loc[c, 1])
    return out


def deflated_sharpe(returns: pd.Series, n_trials: int,
                    skew: float | None = None, kurt: float | None = None) -> dict:
    """Verified DSR using the standard normal approximation.

    DSR = Phi((SR - E[max SR_null]) / SE(SR)), with the expected maximum from
    n_trials independent trials.  Skewness/kurtosis adjust the SR standard
    error.  This is a conservative research diagnostic, not proof.
    """
    from scipy.stats import norm, skew as _skew, kurtosis as _kurt
    r = pd.Series(returns, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    n = len(r)
    if n < 30:
        return {"dsr": np.nan, "sr": np.nan, "n": n}
    sr = float(r.mean() / r.std(ddof=1) * np.sqrt(TRADING_DAYS))
    g3 = float(_skew(r)) if skew is None else float(skew)
    g4 = float(_kurt(r, fisher=False)) if kurt is None else float(kurt)
    se = float(np.sqrt((1.0 + 0.5 * sr ** 2 - g3 * sr + (g4 - 3.0) / 4.0 * sr ** 2) / n))
    if se <= 0:
        return {"dsr": np.nan, "sr": sr, "n": n}
    nt = max(1, int(n_trials))
    emax = (1.0 - np.euler_gamma) * norm.ppf(1.0 - 1.0 / nt) + \
        np.euler_gamma * norm.ppf(1.0 - 1.0 / (nt * np.e))
    dsr = float(norm.cdf((sr - emax) / se))
    return {"dsr": dsr, "sr": sr, "se": se, "e_max_sr": float(emax), "n": n}


# ---------------------------------------------------------------------------
# Corrected portfolio engine
# ---------------------------------------------------------------------------
@dataclass
class PortfolioConfig:
    id: str = "unnamed"
    mode: str = "continuous"          # continuous | fixed
    entry_n: int = 10                 # genuine target rank / holdings count
    exit_rank: int = 20               # continuous rank-buffer exit
    rebalance: str = "weekly"         # daily | weekly | biweekly | monthly
    holding_period: int | None = None # fixed-cohort horizon
    min_hold: int = 0
    max_hold: int = 999
    buffer_days: int = 1
    partial_rebalance: float = 1.0
    weighting: str = "equal"          # equal | invvol
    max_weight: float = 1.0
    price_floor: float = 20.0
    min_adv_m: float = 25.0
    min_bars: int = 250
    half_spread_bps: float = 10.0
    impact_bps: float = 0.0
    costs_enabled: bool = True        # explicit master switch for ALL transaction costs
    donch_variant: str = "close"      # close | hl
    donch_window: int = 252
    score_col: str | None = None
    trend_exit: float = -1.0
    max_positions: int | None = None
    max_adv_participation: float = 0.02
    cgt_rate: float = 0.15
    allow_substitution: bool = False
    execution_delay: int = 1
    universe: str = "all"
    rollover_mode: str = "legacy"  # fixed-mode: legacy | replacement | netted
    description: str = ""

    def __post_init__(self):
        if self.max_positions is None:
            self.max_positions = self.entry_n
        if self.max_positions < self.entry_n:
            raise ValueError("max_positions must be >= entry_n")
        if self.mode not in {"continuous", "fixed"}:
            raise ValueError("mode must be continuous or fixed")
        if self.mode == "fixed":
            self.max_positions = self.entry_n
            self.holding_period = self.holding_period or self.max_hold
        if not (0 < self.partial_rebalance <= 1.0):
            raise ValueError("partial_rebalance must be in (0,1]")
        if self.rebalance not in {"daily", "weekly", "biweekly", "monthly"}:
            raise ValueError("unknown rebalance")
        if self.score_col is None:
            self.score_col = f"donch_{self.donch_variant}_{self.donch_window}"
        if self.weighting not in {"equal", "invvol"}:
            raise ValueError("weighting must be equal or invvol")

    @classmethod
    def from_dict(cls, d: dict) -> "PortfolioConfig":
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in d.items() if k in known})

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def _freq(rebalance: str) -> int:
    return {"daily": 1, "weekly": 5, "biweekly": 10, "monthly": 21, "calendar_month": 0}[rebalance]


def _cal_month_review(cal: pd.DIndex, i: int, last_rebal_ix: int | None = None, freq: int | None = None) -> bool:
    """Determine whether a review should occur at calendar index i.

    Modes:
    - freq > 0 (continuous/weekly/biweekly/monthly): use bar-period modulo
    - freq == 0 (calendar_month): use calendar month boundary detection
    """
    if freq is None or freq > 0:
        return (i % freq == 0) if freq else False
    # calendar_month mode
    if last_rebal_ix is None:
        return True
    cur_month = cal[i].year * 12 + cal[i].month
    last_month = cal[last_rebal_ix].year * 12 + cal[last_rebal_ix].month
    return cur_month != last_month


class Backtester:
    """Signals at t, orders at t+1 open, daily MTM, full audit trails."""

    def __init__(self, prep: dict, cfg: PortfolioConfig,
                 start: str | None = None, end: str | None = None):
        self.cfg = cfg
        self.full_cal = prep["calendar"]
        cal = self.full_cal
        if start:
            cal = cal[cal >= pd.Timestamp(start)]
        if end:
            cal = cal[cal <= pd.Timestamp(end)]
        self.cal = cal
        self.last_rebal_ix = 0  # index within self.cal of last rebalancing
        cal = self.full_cal
        if start:
            cal = cal[cal >= pd.Timestamp(start)]
        if end:
            cal = cal[cal <= pd.Timestamp(end)]
        self.cal = cal
        need = [cfg.score_col]
        missing = [c for c in need if c not in prep]
        if missing:
            raise KeyError(f"missing prepared matrices: {missing}")
        self.M = prep
        self.symbols = prep["symbols"]
        self.select_ok = pit_from_matrices(
            prep, cfg.price_floor, cfg.min_adv_m, cfg.min_bars)
        self.select_ok = self.select_ok.reindex(index=cal, columns=self.symbols).fillna(False)
        score = prep[cfg.score_col].reindex(index=cal, columns=self.symbols).astype(float)
        self.score = score
        # Cross-sectional ranking within ELIGIBLE stocks only, per date (axis=1).
        # Ineligible names are excluded so they cannot occupy ranks.
        eligible_score = score.where(self.select_ok)
        self.rank = eligible_score.rank(axis=1, ascending=False, method="first")

    def _tax_step(self, pnl: float, year: int, state: dict) -> float:
        """Annual net-gain CGT with loss set-off (order-independent within year).

        - 'net' is cumulative realized net PnL for current tax year.
        - 'paid' is cumulative CGT already recognized for that year.
        - Tax is computed on cumulative net gain (max(net,0)); delta can be
          negative (refund/credit) when losses reduce previously taxable net.
        - On year boundary, settle prior year based on final net, then reset.
        """
        year = int(year)
        pnl = float(pnl)
        if state.get("year") is None:
            state.update({"year": year, "net": 0.0, "paid": 0.0})
        if year != int(state["year"]):
            prev_net = float(state.get("net", 0.0))
            prev_paid = float(state.get("paid", 0.0))
            settle = float(self.cfg.cgt_rate) * max(0.0, prev_net) - prev_paid
            state.update({"year": year, "net": 0.0, "paid": 0.0})
            state["net"] = pnl
            due_total = float(self.cfg.cgt_rate) * max(0.0, float(state["net"]))
            due = due_total - float(state["paid"])
            state["paid"] = float(state["paid"]) + due
            return float(settle + due)

        state["net"] = float(state.get("net", 0.0)) + pnl
        due_total = float(self.cfg.cgt_rate) * max(0.0, float(state["net"]))
        due = due_total - float(state.get("paid", 0.0))
        state["paid"] = float(state.get("paid", 0.0)) + due
        return float(due)

    def run(self) -> dict:
        cfg = self.cfg
        prep = self.M
        cal, syms = self.cal, self.symbols
        nT, nS = len(cal), len(syms)
        O = prep["adj_open"].reindex(index=cal).to_numpy(float)
        C = prep["close_ffill"].reindex(index=cal).to_numpy(float)
        ADJ_C = prep["adj_close"].reindex(index=cal).to_numpy(float)
        RAW_O = prep["Raw Open"].reindex(index=cal).to_numpy(float)
        ADV = prep["adv20_rs_m"].reindex(index=cal).to_numpy(float)
        VOL = prep["vol_20"].reindex(index=cal).to_numpy(float)
        RP = prep["Raw Close"].reindex(index=cal).to_numpy(float)
        GP = prep["Gap Sessions"].reindex(index=cal).fillna(99).to_numpy(float)
        CM = cost_matrix(prep["Raw Open"].reindex(index=cal),
                         cfg.half_spread_bps, cfg.impact_bps, costs_enabled=cfg.costs_enabled)
        SEL = self.select_ok.to_numpy()
        SC = self.score.to_numpy()
        RK = self.rank.to_numpy()
        prev_ix_global = {d: k for k, d in enumerate(prep["calendar"])}
        first_local = prev_ix_global[cal[0]]
        delay = max(1, int(cfg.execution_delay))
        freq = _freq(cfg.rebalance)
        cash, holdings = 1.0, {}
        daily, trades, rejected, positions, bad = [], [], [], {}, {}
        tax_state = {"year": int(cal[0].year), "net": 0.0, "paid": 0.0}
        tax_by_day = {}
        turn_day = 0.0
        cost_day = 0.0
        prev_nav = 1.0  # initial capital; local-calendar previous NAV for return reconciliation

        for i in range(1, nT):
            ip_local = i - delay
            if ip_local < 0:
                continue
            ip = first_local + ip_local
            prev_sig_ix = max(0, ip - 1)
            dt = cal[i]
            sig_dt = cal[ip_local]
            # Signal-day status (for diagnostics/reference) and actual execution-day feasibility.
            st = execution_status(prep, ip, prev_ix=prev_sig_ix)
            exec_ix = first_local + i
            exec_prev_ix = max(0, exec_ix - 1)
            exec_st = execution_status(prep, exec_ix, prev_ix=exec_prev_ix)
            buy_ok, sell_ok = exec_st["buy"], exec_st["sell"]
            # Previous local-calendar-row NAV is carried portfolio NAV.
            nav_prev = float(prev_nav)

            # ---- intended exits -------------------------------------------
            intended_exit = []
            for j, p in holdings.items():
                held = i - p["i"]
                r = RK[ip_local, j]
                if cfg.mode == "fixed":
                    # Evaluate horizon exit on scheduled review boundaries.
                    # This prevents unintended exits after a netted/replacement keep.
                    if held >= cfg.holding_period and (i % cfg.holding_period == 0):
                        intended_exit.append((j, "horizon"))
                    continue
                if not (np.isfinite(r) and r <= cfg.exit_rank):
                    bad[j] = bad.get(j, 0) + 1
                else:
                    bad[j] = 0
                buffered = bad.get(j, 0) >= cfg.buffer_days
                sc = SC[ip_local, j]
                trend = np.isfinite(sc) and sc < cfg.trend_exit
                if held >= cfg.max_hold or trend or (buffered and held >= cfg.min_hold):
                    why = "max_hold" if held >= cfg.max_hold else "trend" if trend else "rank"
                    intended_exit.append((j, why))

            # ---- intended entries -----------------------------------------
            intended_entry = []
            rollover_mode = str(getattr(cfg, "rollover_mode", "replacement")).lower()
            # calendar_month mode: rebalance at first liquid session of each calendar month
            if cfg.mode == "calendar_month":
                review = _cal_month_review(cal, i, last_rebal_ix, freq=freq)
            else:
                review = (i % freq == 0) if cfg.mode == "continuous" else (i % cfg.holding_period == 0)
            if review:
                if cfg.mode == "fixed" and rollover_mode in ("replacement", "netted"):
                    exit_set = {j for j, _ in intended_exit}
                    cand = np.flatnonzero(SEL[ip_local] & np.isfinite(SC[ip_local]))
                    if cand.size:
                        cand = cand[np.argsort(-SC[ip_local, cand], kind="stable")]
                        cand = cand[np.isfinite(RK[ip_local, cand]) & (RK[ip_local, cand] <= cfg.entry_n)]
                    target = list(cand[: max(0, int(cfg.entry_n))])
                    target_set = set(target)
                    if rollover_mode == "netted":
                        intended_exit = [(j, why) for (j, why) in intended_exit if j not in target_set]
                        for j in list(holdings.keys()):
                            if j not in target_set and all(jj != j for jj, _ in intended_exit):
                                intended_exit.append((j, "rebalance"))
                        intended_entry = [j for j in target if j not in holdings]
                    else:
                        # replacement: allow same-symbol re-entry when independently selected
                        intended_entry = [j for j in target if (j not in holdings) or (j in exit_set)]
                    after_exits = len(holdings) - len(intended_exit)
                    slots = max(0, int(cfg.entry_n) - after_exits)
                    filtered = []
                    for j in intended_entry:
                        if j in holdings and j not in exit_set:
                            continue
                        filtered.append(j)
                    intended_entry = filtered[:slots]
                else:
                    after_exits = len(holdings) - len(intended_exit)
                    slots = cfg.entry_n - after_exits
                    if slots > 0:
                        cand = np.flatnonzero(SEL[ip_local] & np.isfinite(SC[ip_local]) &
                                              ~np.isin(np.arange(nS), list(holdings)))
                        if cand.size:
                            cand = cand[np.argsort(-SC[ip_local, cand], kind="stable")]
                            cand = cand[np.isfinite(RK[ip_local, cand]) &
                                        (RK[ip_local, cand] <= cfg.entry_n)]
                            n_new = min(slots, cand.size)
                            if cfg.partial_rebalance < 1.0:
                                cap = max(1, int(np.ceil(cfg.entry_n * cfg.partial_rebalance)))
                                n_new = min(n_new, cap)
                            intended_entry = list(cand[:n_new])

            # ---- execute exits at t+1 open --------------------------------
            for j, why in intended_exit:
                if j not in holdings:
                    continue
                if not sell_ok[j]:
                    rejected.append({"date": dt, "signal_date": sig_dt,
                                     "symbol": syms[j], "side": "EXIT",
                                     "reason": "locked_or_stale", "price": O[i, j]})
                    continue
                p = holdings.pop(j)
                bad.pop(j, None)
                cst = float(CM[i, j])
                proceeds = p["shares"] * O[i, j] * (1.0 - cst)
                basis = p["shares"] * p["entry_px"] * (1.0 + p["entry_cost"])
                pnl = proceeds - basis
                tax = self._tax_step(pnl, dt.year, tax_state)
                # Cash settles pre-tax proceeds; CGT tracked separately and settled in after-tax equity.
                cash += proceeds
                tax_by_day[dt] = float(tax_by_day.get(dt, 0.0)) + tax
                notional = p["shares"] * O[i, j]
                turn_day += notional / max(nav_prev, 1e-12)
                cost_day += notional * cst / max(nav_prev, 1e-12)
                trades.append({
                    "entry_date": p["date"], "exit_date": dt, "signal_date": sig_dt,
                    "symbol": syms[j], "reason": why, "days_held": i - p["i"],
                    "shares": p["shares"], "entry_px": p["entry_px"],
                    "exit_px": O[i, j], "entry_notional": p["shares"] * p["entry_px"],
                    "exit_notional": notional, "entry_cost": p["shares"] * p["entry_px"] * p["entry_cost"],
                    "exit_cost": notional * cst, "entry_cost_bps": p["entry_cost"] / BPS,
                    "exit_cost_bps": cst / BPS, "pnl_before_tax": pnl, "tax": tax,
                    "pnl_after_tax": pnl - tax,
                })

            # ---- execute entries at t+1 open ------------------------------
            if intended_entry:
                if cfg.weighting == "invvol":
                    v = np.array([VOL[ip_local, j] if np.isfinite(VOL[ip_local, j]) and
                                  VOL[ip_local, j] > 0 else np.nanmedian(VOL[ip_local, intended_entry])
                                  for j in intended_entry])
                    iv = 1.0 / np.where(np.isfinite(v) & (v > 0), v, 1.0)
                    w = np.clip(iv / iv.sum(), 0, cfg.max_weight)
                    w = w / w.sum()
                else:
                    w = np.full(len(intended_entry), 1.0 / cfg.entry_n)
                for j, ww in zip(intended_entry, w):
                    if j in holdings:
                        continue
                    if not buy_ok[j]:
                        if not cfg.allow_substitution:  # never substitute on observed fill failure
                            rejected.append({"date": dt, "signal_date": sig_dt,
                                             "symbol": syms[j], "side": "ENTRY",
                                             "reason": "locked_or_stale", "price": O[i, j]})
                        continue
                    cst = float(CM[i, j])
                    budget = min(float(ww) * nav_prev, max(cash, 0.0))
                    liq_cap = cfg.max_adv_participation * (ADV[ip_local, j] * 1e6)
                    if np.isfinite(liq_cap):
                        budget = min(budget, max(liq_cap, 0.0))
                    if budget <= 0:
                        rejected.append({"date": dt, "signal_date": sig_dt,
                                         "symbol": syms[j], "side": "ENTRY",
                                         "reason": "no_cash_or_liquidity", "price": O[i, j]})
                        continue
                    qty = budget / (O[i, j] * (1.0 + cst))
                    spend = qty * O[i, j] * (1.0 + cst)
                    if spend > cash * (1.0 + 1e-9):
                        qty *= cash / spend
                        spend = cash
                        rejected.append({"date": dt, "signal_date": sig_dt,
                                         "symbol": syms[j], "side": "ENTRY",
                                         "reason": "partial_fill", "price": O[i, j]})
                    cash -= spend
                    holdings[j] = {"shares": qty, "entry_px": O[i, j],
                                   "entry_cost": cst, "date": dt, "i": i,
                                   "entry_notional": qty * O[i, j]}
                    turn_day += qty * O[i, j] / max(nav_prev, 1e-12)
                    cost_day += qty * O[i, j] * cst / max(nav_prev, 1e-12)

            # ---- daily MTM -------------------------------------------------
            mv, stale_count = 0.0, 0
            stale_value = 0.0
            day_pos = []
            for j, p in holdings.items():
                cl = C[i, j]
                raw_close = ADJ_C[i, j]
                is_stale = (not np.isfinite(raw_close)) or (GP[i, j] > STALE_GAP)
                if is_stale:
                    stale_count += 1
                # mark at last valid close (ffill) when suspended; if never had valid close, fall back to entry
                mark = cl if np.isfinite(cl) else p["entry_px"]
                val = p["shares"] * mark
                if is_stale:
                    stale_value += val
                p["_val"] = val
                mv += val
                day_pos.append({
                    "date": dt, "symbol": syms[j], "shares": p["shares"],
                    "market_value": val, "entry_date": p["date"]})
            nav = cash + mv
            # Weights computed after complete NAV is known (positions + cash = 100%).
            for rec in day_pos:
                rec["weight"] = float(rec["market_value"]) / nav if nav > 0 else 0.0
                positions.setdefault(dt, []).append(rec)
            daily.append({"date": dt, "equity": nav, "ret": nav / nav_prev - 1.0 if nav_prev > 0 else 0.0,
                          "cash": cash, "n_positions": len(holdings),
                          "exposure": mv / nav if nav > 0 else np.nan,
                          "stale_positions": stale_count,
                          "turnover": float(turn_day), "cost": float(cost_day),
                          "tax": float(tax_by_day.get(dt, 0.0))})
            turn_day = 0.0
            cost_day = 0.0
            prev_nav = nav
        eq = pd.DataFrame(daily).set_index("date")
        eq["after_tax_ret"] = eq["ret"] - eq["tax"] / eq["equity"].shift(1).fillna(1.0)
        eq["after_tax_equity"] = (1.0 + eq["after_tax_ret"]).cumprod()
        eq["turnover_cum"] = eq["turnover"].cumsum()
        tr = pd.DataFrame(trades)
        rej = pd.DataFrame(rejected)
        pos = pd.DataFrame([r for rows in positions.values() for r in rows])
        open_notional = sum(p["_val"] for p in holdings.values())
        open_cost = sum(p["_val"] * p["entry_cost"] for p in holdings.values())
        years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9) if len(eq) else 1.0
        summary = {
            "config": cfg.as_dict(),
            "n_performance": int(len(eq)),
            "n_observations": int(len(eq)),
            "n_trades": int(len(tr)),
            "n_rejected": int(len(rej)),
            "turnover_one_way_cum": float(eq["turnover"].sum()),
            "turnover_x_per_year": float(eq["turnover"].sum() / years),
            "cost_total": float(eq["cost"].sum()),
            "cost_drag_per_year": float(eq["cost"].sum() / years),
            "tax_total": float(eq["tax"].sum()),
            "avg_positions": float(eq["n_positions"].mean()),
            "max_positions_used": int(eq["n_positions"].max()) if len(eq) else 0,
            "avg_exposure": float(eq["exposure"].mean()),
            "open_positions": len(holdings),
            "unrealised_exit_turnover": float(open_notional / max(eq["equity"].iloc[-1], 1e-12)) if len(eq) else 0.0,
            "unrealised_exit_cost": float(open_cost),
        }
        return {"equity": eq, "trades": tr, "rejected": rej,
                "positions": pos, "summary": summary}


def register(rows: list[dict], name: str = "experiment_registry.csv") -> None:
    p = RESULTS / name
    new = pd.DataFrame(rows)
    if p.exists():
        new = pd.concat([pd.read_csv(p), new], ignore_index=True)
    if "experiment_id" in new.columns:
        new = new.drop_duplicates(subset=["experiment_id"], keep="last")
    new.to_csv(p, index=False)


def save_backtest(res: dict, tag: str) -> None:
    res["equity"].to_csv(OUT / "equity_curves" / f"{tag}.csv")
    if not res["trades"].empty:
        res["trades"].to_csv(OUT / "trade_logs" / f"trades_{tag}.csv", index=False)
    if not res["rejected"].empty:
        res["rejected"].to_csv(OUT / "trade_logs" / f"rejected_{tag}.csv", index=False)
    if not res["positions"].empty:
        res["positions"].to_csv(OUT / "trade_logs" / f"positions_{tag}.csv", index=False)
