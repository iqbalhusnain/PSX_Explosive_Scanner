"""Shared infrastructure for the V3 slow-trend alpha programme.

Design rules (inherited from V2, tightened here)
------------------------------------------------
* V1/V2 are read-only.  V3 never writes to those workspaces.
* Signals use completed candles only; entry is the next session's open.
* Returns are total-return (``Adj Close`` based); ``Adj Factor`` is split-only
  and is never used for total-return returns.
* Costs come from the V1 ``costs.py`` model, imported dynamically so there is a
  single source of truth.  Continuous portfolios charge one-way costs on actual
  executed turnover, never a round trip on a hypothetical full replacement.
* Every statistic is cross-sectional within a date first, then aggregated.
* Inference uses HAC standard errors; lag equals the forward-window length for
  overlapping cohort series and 0 for non-overlapping cohort-end series.
* All private paths are supplied by environment variables with portable
  defaults, so this module can be copied into a public repository safely.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
V2_DIR = Path(os.environ.get("V2_DIR", str(HERE.parent / "alpha_research_v2")))
V1_DIR = Path(os.environ.get("V1_DIR", str(HERE.parent / "alpha_research_20261214")))
RESEARCH_FILE = Path(os.environ.get(
    "V3_RESEARCH", str(V2_DIR / "daily_research.parquet")))
PANEL_FILE = Path(os.environ.get("V2_PANEL", str(V2_DIR / "daily_panel.parquet")))
OUT = Path(os.environ.get("V3_OUT", str(HERE)))
RESULTS = OUT / "results"
TRADES = OUT / "trade_logs"
EQUITY = OUT / "equity_curves"
for _d in (RESULTS, TRADES, EQUITY):
    _d.mkdir(parents=True, exist_ok=True)

BPS_PER_PCT = 100.0
TRADING_DAYS = 252
BASE_HALF_SPREAD = 10.0
CGT_RATE = 0.15


# ---------------------------------------------------------------------------
# V1 cost model (single source of truth)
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
    spec = importlib.util.spec_from_file_location("v1_costs_v3", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["v1_costs_v3"] = mod
    spec.loader.exec_module(mod)
    return mod


_v1_costs = _load_v1_costs()
COST = _v1_costs.CostModel()
COST_MODEL_DICT = dict(COST.__dict__)


def one_way_cost_bps(price: float, half_spread_bps: float = BASE_HALF_SPREAD,
                     impact_bps: float | None = None) -> float:
    """One executed leg (buy or sell) in bps of traded notional."""
    if price is None or not np.isfinite(price) or price <= 0:
        return np.nan
    im = COST.impact_bps if impact_bps is None else impact_bps
    return COST.charge_bps_side(float(price)) + half_spread_bps + im


def round_trip_cost_bps(price: float, half_spread_bps: float = BASE_HALF_SPREAD,
                        impact_bps: float | None = None) -> float:
    return COST.round_trip_bps(float(price), half_spread_bps=half_spread_bps,
                               impact_bps=impact_bps)


# ---------------------------------------------------------------------------
# I/O helpers
# ---------------------------------------------------------------------------
def write_json(path: str | Path, obj) -> None:
    def _default(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        if isinstance(o, (pd.Timestamp,)):
            return str(o)
        if isinstance(o, Path):
            return str(o)
        raise TypeError(type(o))

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, default=_default)


def read_json(path: str | Path):
    with Path(path).open(encoding="utf-8") as fh:
        return json.load(fh)


def read_csv(path: str | Path, **kwargs) -> pd.DataFrame:
    return pd.read_csv(Path(path), **kwargs)


def fmt(x, nd: int = 2) -> str:
    if x is None:
        return "-"
    try:
        if isinstance(x, (bool, np.bool_)):
            return str(bool(x))
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    if not np.isfinite(v):
        return "-"
    return f"{v:,.{nd}f}"


def write_md(path: str | Path, lines: list) -> None:
    flat: list[str] = []
    for x in lines:
        if isinstance(x, (list, tuple)):
            flat.extend(str(i) for i in x)
        else:
            flat.append(str(x))
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(flat) + "\n", encoding="utf-8")


def md_table(rows: list[list], header: list[str], nd: int = 2) -> list[str]:
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        cells = []
        for x in r:
            if isinstance(x, (bool, np.bool_)):
                cells.append(str(bool(x)))
            elif isinstance(x, (int, np.integer)):
                cells.append(f"{int(x):,}")
            elif isinstance(x, (float, np.floating)):
                cells.append(fmt(x, nd))
            else:
                cells.append(str(x))
        out.append("| " + " | ".join(cells) + " |")
    return out


def load_research(columns: list[str] | None = None) -> pd.DataFrame:
    if columns is not None:
        columns = list(dict.fromkeys(columns))
        import pyarrow.parquet as pq
        available = set(pq.ParquetFile(RESEARCH_FILE).schema_arrow.names)
        columns = [c for c in columns if c in available]
    df = pd.read_parquet(RESEARCH_FILE, columns=columns)
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
    return df


def load_market() -> pd.DataFrame:
    m = pd.read_parquet(V2_DIR / "daily_market.parquet")
    m["date"] = pd.to_datetime(m["date"])
    return m.set_index("date").sort_index()


# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------
def hac_t(x, lags: int = 0) -> float:
    x = np.asarray(pd.Series(x, dtype=float), dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 3:
        return np.nan
    try:
        from statsmodels.api import OLS
        fit = OLS(x, np.ones(n)).fit(
            cov_type="HAC", cov_kwds={"maxlags": max(0, int(lags))})
        se = float(fit.bse[0])
    except Exception:  # pragma: no cover - deterministic fallback
        mu = x.mean()
        d = x - mu
        denom = float(d @ d) / n
        for k in range(1, min(int(lags), n - 1) + 1):
            w = 1.0 - k / (int(lags) + 1.0)
            denom += 2.0 * w * float(d[k:] @ d[:-k]) / n
        se = float(np.sqrt(max(denom, 0.0) / n))
    return float(x.mean() / se) if se and np.isfinite(se) and se > 0 else np.nan


def block_bootstrap_ci(x, block: int = 5, n_boot: int = 4000,
                       seed: int = 20261214) -> tuple[float, float]:
    x = pd.Series(x, dtype=float).dropna().to_numpy()
    n = len(x)
    block = max(1, int(block))
    if n < block * 3:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=(n_boot, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :])
    idx = idx.reshape(n_boot, -1)[:, :n]
    means = x[idx].mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def summarize(x, lags: int = 0, block: int | None = None) -> dict:
    s = pd.Series(x, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    n = len(s)
    if n < 3:
        return {"n": n, "mean": np.nan, "std": np.nan, "t": np.nan,
                "p": np.nan, "ci_lo": np.nan, "ci_hi": np.nan,
                "pct_pos": np.nan}
    mean = float(s.mean())
    std = float(s.std(ddof=1))
    t = hac_t(s.to_numpy(), lags)
    p = float(2 * stats.norm.sf(abs(t))) if np.isfinite(t) else np.nan
    blk = max(1, int(lags) + 1) if block is None else int(block)
    lo, hi = block_bootstrap_ci(s, block=blk)
    return {"n": n, "mean": mean, "std": std, "t": t, "p": p,
            "ci_lo": lo, "ci_hi": hi, "pct_pos": float((s > 0).mean())}


def effective_sample_size(x, max_lag: int = 60) -> float:
    """Newey-West effective sample size for an autocorrelated return series."""
    s = pd.Series(x, dtype=float).dropna().to_numpy()
    n = len(s)
    if n < 3:
        return np.nan
    d = s - s.mean()
    var = float(d @ d) / n
    if var <= 0:
        return np.nan
    rho_sum = 0.0
    for k in range(1, min(int(max_lag), n - 2) + 1):
        r = float(d[k:] @ d[:-k]) / (n * var)
        w = 1.0 - k / (max_lag + 1.0)
        rho_sum += w * r
    ess = n / (1.0 + 2.0 * rho_sum)
    return float(np.clip(ess, 1.0, float(n)))


def rank_ic_series(df: pd.DataFrame, x: str, y: str, min_n: int = 30,
                   group: str = "date") -> pd.Series:
    sub = df[[group, x, y]].dropna()
    if sub.empty:
        return pd.Series(dtype=float)
    xr = sub.groupby(group)[x].rank()
    yr = sub.groupby(group)[y].rank()
    xc = xr - xr.groupby(sub[group]).transform("mean")
    yc = yr - yr.groupby(sub[group]).transform("mean")
    num = (xc * yc).groupby(sub[group]).sum()
    den = np.sqrt((xc ** 2).groupby(sub[group]).sum() *
                  (yc ** 2).groupby(sub[group]).sum())
    ic = (num / den).replace([np.inf, -np.inf], np.nan)
    return ic[(xc.groupby(sub[group]).size() >= min_n) & ic.notna()]


def bh_fdr(pvals) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    out = np.full_like(p, np.nan)
    ok = np.isfinite(p)
    if not ok.any():
        return out
    pv = p[ok]
    m = len(pv)
    order = np.argsort(pv)
    adj = pv[order] * m / np.arange(1, m + 1)
    adj = np.minimum.accumulate(adj[::-1])[::-1].clip(0, 1)
    tmp = np.empty(m)
    tmp[order] = adj
    out[ok] = tmp
    return out


def deflated_sharpe(sharpe: float, n_trials: int, skew: float, kurt: float,
                    n_obs: int) -> dict:
    """Bailey-Lopez de Prado deflated Sharpe ratio (normal approximation)."""
    if not np.isfinite(sharpe) or n_trials < 1 or n_obs < 3:
        return {"dsr": np.nan, "sr_threshold": np.nan, "z": np.nan}
    n = int(n_trials)
    euler = 0.5772156649015329
    z1 = stats.norm.ppf(1.0 - 1.0 / n)
    z2 = stats.norm.ppf(1.0 - 1.0 / (n * np.e))
    sr0 = (z1 * (1.0 - skew * z1 + (kurt - 1.0) * z1 ** 2 / 6.0) -
           z2 * (1.0 - skew * z2 + (kurt - 1.0) * z2 ** 2 / 6.0)) / np.sqrt(
               max(n, 1)) if n > 1 else np.nan
    # Annualised SR -> per-observation SR for the DSR z statistic.
    sr_per = float(sharpe) / np.sqrt(TRADING_DAYS)
    g1 = float(skew)
    g2 = float(kurt)
    z = ((sr_per - sr0 / np.sqrt(TRADING_DAYS)) *
         np.sqrt(np.clip(n_obs - 1, 1, n_obs)) /
         np.sqrt(max(1.0 - g1 * sr_per + (g2 - 1.0) / 4.0 * sr_per ** 2, 1e-12)))
    return {"dsr": float(stats.norm.cdf(z)),
            "sr_threshold": float(sr0 * np.sqrt(TRADING_DAYS)),
            "z": float(z)}


def pbo_cscv(trial_returns: pd.DataFrame, n_splits: int = 20, seed: int = 7) -> dict:
    """Probability of backtest overfitting via combinatorially symmetric CSCV.

    ``trial_returns`` columns are trials, index is time.  For each random split,
    the best in-sample trial (by Sharpe) is ranked out-of-sample; PBO is the
    fraction of splits where that trial's OOS rank is below the median.
    """
    if trial_returns.empty or trial_returns.shape[1] < 2:
        return {"pbo": np.nan, "splits": 0, "mean_oos_rank": np.nan}
    r = trial_returns.dropna(how="all").fillna(0.0)
    if len(r) < 20:
        return {"pbo": np.nan, "splits": 0, "mean_oos_rank": np.nan}
    rng = np.random.default_rng(seed)
    below, ranks, used = 0, [], 0
    x = r.to_numpy()
    n = len(x)
    for _ in range(int(n_splits)):
        idx = rng.permutation(n)
        cut = n // 2
        a, b = x[idx[:cut]], x[idx[cut:]]
        if a.std(axis=0).min() <= 0 or b.std(axis=0).min() <= 0:
            continue
        sr_a = a.mean(axis=0) / a.std(axis=0, ddof=1)
        sr_b = b.mean(axis=0) / b.std(axis=0, ddof=1)
        best = int(np.nanargmax(sr_a))
        rank = float((sr_b < sr_b[best]).mean())
        ranks.append(rank)
        below += int(rank < 0.5)
        used += 1
    if not used:
        return {"pbo": np.nan, "splits": 0, "mean_oos_rank": np.nan}
    return {"pbo": float(below / used), "splits": used,
            "mean_oos_rank": float(np.mean(ranks))}


# ---------------------------------------------------------------------------
# Features and universe
# ---------------------------------------------------------------------------
BASE_COLUMNS = [
    "date", "symbol", "sector", "eligible", "extreme_move", "entry_unbuyable",
    "Raw Close", "adj_open", "adj_close", "adj_high", "adj_low", "ret1",
    "adv20_rs_m", "bar_no", "Gap Sessions", "vol_20", "log_value",
    "amihud_20", "wick_tail_10", "wick_z_60", "dist_ma_200",
    "donch_pos_252", "dist_hi_252", "dist_lo_252", "mom_252", "mom_60",
    "ret_252", "ret_60", "rel_mkt_252", "rel_sec_60", "resid_mom_60",
    "vol_z_20", "rvol_20", "beta_120",
] + [f"fwd_ret_{h}" for h in (1, 5, 20, 60, 120)]


def load_base(columns: list[str] | None = None) -> pd.DataFrame:
    cols = sorted(set(BASE_COLUMNS) | set(columns or []))
    cols = [c for c in cols if c in pd.read_parquet(
        RESEARCH_FILE, columns=[]).columns] if False else cols
    df = load_research(cols)
    df = df.sort_values(["symbol", "date"]).reset_index(drop=True)
    return df


def add_v3_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add slow-trend and control features; all trailing, no lookahead."""
    out = df.copy().sort_values(["symbol", "date"]).reset_index(drop=True)
    g = out.groupby("symbol", sort=False)

    for w in (126, 189):
        hi = g["adj_high"].rolling(w, min_periods=w).max().reset_index(level=0, drop=True)
        lo = g["adj_low"].rolling(w, min_periods=w).min().reset_index(level=0, drop=True)
        px = g["adj_close"].reset_index(level=0, drop=True) if False else out["adj_close"]
        out[f"donch_pos_{w}"] = (px - lo) / (hi - lo).replace(0, np.nan)
        out[f"dist_hi_{w}"] = (px / hi - 1.0) * 100.0
        out[f"dist_lo_{w}"] = (px / lo - 1.0) * 100.0

    # Long-term trend strength: R^2 of log price on time over 252 sessions.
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
        out[f"trend_slope_{w}"] = num / denom
    out.drop(columns=["_logp"], inplace=True)
    out["eff_252"] = (out["adj_close"] - g["adj_close"].shift(252)).abs() / (
        g["adj_close"].rolling(253, min_periods=253).apply(
            lambda a: float(np.abs(np.diff(a)).sum()), raw=True
        ).reset_index(level=0, drop=True).replace(0, np.nan))

    # Cross-sectional controls and breadth.
    out["vol_rank"] = out.groupby("date")["vol_20"].rank(pct=True)
    out["liq_rank"] = out.groupby("date")["adv20_rs_m"].rank(pct=True)
    out["mom_rank"] = out.groupby("date")["mom_252"].rank(pct=True)
    out["donch_rank"] = out.groupby("date")["donch_pos_252"].rank(pct=True)
    out["breadth_200"] = out.groupby("date")["dist_ma_200"].transform(
        lambda s: (s > 0).mean())
    out["sec_ret_252"] = out.groupby(["date", "sector"])["ret_252"].transform("mean")
    out["sec_rel_252"] = out["ret_252"] - out["sec_ret_252"]
    out["mkt_ret_252"] = out.groupby("date")["ret_252"].transform("mean")
    out["resid_mom_252"] = out["ret_252"] - out["beta_120"] * out["mkt_ret_252"]
    out["upper_wick_overhang"] = -out["wick_z_60"].fillna(0.0)
    out["volume_confirm"] = out["vol_z_20"].fillna(0.0)

    # Portfolio ranking fields.  ``score`` increases with desirability;
    # ``rank`` is 1 = strongest and is used for rule-based exits.
    out["score"] = out["donch_pos_252"]
    out["rank"] = out.groupby("date")["donch_pos_252"].rank(
        ascending=False, method="first")
    return out


def eligible(df: pd.DataFrame, min_price: float = 10.0, min_adv_m: float = 10.0,
             drop_extremes: bool = True, drop_unbuyable: bool = True,
             universe: str = "all") -> pd.DataFrame:
    u = df[df["eligible"].astype(bool)].copy()
    u = u[u["Raw Close"] >= min_price]
    u = u[u["adv20_rs_m"] >= min_adv_m]
    if drop_extremes:
        u = u[~u["extreme_move"].astype(bool)]
    if drop_unbuyable:
        u = u[~u["entry_unbuyable"].astype(bool)]
    if universe == "pre2015_listed":
        first_map = df.groupby("symbol")["date"].min()
        u = u[u["date"] >= u["symbol"].map(first_map)]
        u = u[u["symbol"].isin(first_map[first_map <= pd.Timestamp("2015-06-30")].index)]
    elif universe == "no_2026_listings":
        first = df.groupby("symbol")["date"].min()
        ok = first[first < pd.Timestamp("2026-01-01")].index
        u = u[u["symbol"].isin(ok)]
    elif universe == "continuous":
        first = df.groupby("symbol")["date"].min()
        last = df.groupby("symbol")["date"].max()
        ok = first[(first <= pd.Timestamp("2015-06-30")) &
                   (last >= pd.Timestamp("2026-01-01"))].index
        u = u[u["symbol"].isin(ok)]
    elif universe != "all":
        raise ValueError(f"unknown universe definition: {universe}")
    return u.sort_values(["date", "symbol"]).reset_index(drop=True)


def composite_score(df: pd.DataFrame, features: dict[str, float],
                    group: str = "date") -> pd.Series:
    total = pd.Series(0.0, index=df.index)
    for f, sign in features.items():
        pct = df.groupby(group)[f].rank(pct=True)
        total = total + float(sign) * pct.fillna(0.5)
    return total / max(len(features), 1)


# ---------------------------------------------------------------------------
# Factor construction
# ---------------------------------------------------------------------------
def factor_spreads(df: pd.DataFrame, q: int = 5) -> pd.DataFrame:
    """Daily long-short factor spreads, in percent per session."""
    u = df[df["eligible"].astype(bool) & ~df["extreme_move"].astype(bool)].copy()
    out = pd.DataFrame(index=sorted(u["date"].unique()))
    out["market_ew"] = u.groupby("date")["ret1"].mean() * 100.0
    w = u["adv20_rs_m"].clip(lower=1e-9)
    out["market_advw"] = u.assign(_w=w, _wr=w * u["ret1"] * 100.0).groupby("date").apply(
        lambda g: g["_wr"].sum() / g["_w"].sum(), include_groups=False)
    for name, col, sign in [
        ("size", "log_value", -1.0),
        ("lowvol", "vol_20", -1.0),
        ("momentum", "mom_252", 1.0),
        ("donch", "donch_pos_252", 1.0),
        ("liquidity", "adv20_rs_m", 1.0),
    ]:
        r = u.groupby("date")[col].rank(pct=True)
        hi = u.loc[r >= 1.0 - 1.0 / q, ["date", "ret1"]].groupby("date")["ret1"].mean()
        lo = u.loc[r <= 1.0 / q, ["date", "ret1"]].groupby("date")["ret1"].mean()
        out[name] = sign * (hi - lo) * 100.0
    return out.fillna(0.0).sort_index()


def factor_regression(returns: pd.Series, factors: pd.DataFrame,
                      lags: int = 5) -> dict:
    """Daily alpha regression of a strategy return on factor returns."""
    y = pd.Series(returns, dtype=float).reindex(factors.index).fillna(0.0)
    x = factors.reindex(y.index).fillna(0.0).copy()
    x.insert(0, "const", 1.0)
    if len(y) < 20:
        return {"alpha_bps": np.nan, "alpha_t": np.nan, "r2": np.nan, "n": len(y)}
    fit = __import__("statsmodels.api", fromlist=["OLS"]).OLS(
        y, x).fit(cov_type="HAC", cov_kwds={"maxlags": int(lags)})
    return {
        "alpha_bps": float(fit.params["const"] * 100.0),
        "alpha_t": float(fit.tvalues["const"]),
        "r2": float(fit.rsquared),
        "n": int(len(y)),
        **{f"beta_{c}": float(fit.params[c]) for c in x.columns if c != "const"},
    }


def performance(returns: pd.Series, bench: pd.Series | None = None,
                factors: pd.DataFrame | None = None,
                periods_per_year: int = TRADING_DAYS,
                hac_lags: int = 0) -> dict:
    """Daily return performance summary with optional benchmark/factor alpha."""
    r = pd.Series(returns, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    if r.empty:
        return {"n": 0}
    eq = (1.0 + r).cumprod()
    yrs = len(r) / periods_per_year
    total = float(eq.iloc[-1] - 1.0)
    ann = float(eq.iloc[-1] ** (1.0 / max(yrs, 1e-9)) - 1.0)
    vol = float(r.std(ddof=1) * np.sqrt(periods_per_year))
    sharpe = float(r.mean() / r.std(ddof=1) * np.sqrt(periods_per_year)) if r.std(ddof=1) > 0 else np.nan
    downside = r[r < 0].std(ddof=1)
    sortino = float(r.mean() / downside * np.sqrt(periods_per_year)) if downside and downside > 0 else np.nan
    dd = float((eq / eq.cummax() - 1.0).min())
    out = {
        "n": int(len(r)), "years": float(yrs),
        "total_pct": total * 100.0, "ann_pct": ann * 100.0,
        "ann_vol_pct": vol * 100.0, "sharpe": sharpe, "sortino": sortino,
        "max_dd_pct": dd * 100.0, "hit_rate": float((r > 0).mean()),
        "mean_bps": float(r.mean() * 100.0),
        "t": hac_t(r, hac_lags),
        "ci_lo_bps": block_bootstrap_ci(r, block=max(5, hac_lags + 1))[0] * 100.0,
        "ci_hi_bps": block_bootstrap_ci(r, block=max(5, hac_lags + 1))[1] * 100.0,
        "ess": effective_sample_size(r),
    }
    if bench is not None:
        b = pd.Series(bench, dtype=float).reindex(r.index).fillna(0.0)
        ex = r - b
        out["bench_total_pct"] = float(((1.0 + b).prod() - 1.0) * 100.0)
        out["bench_ann_pct"] = float(((1.0 + b).prod() ** (1.0 / max(yrs, 1e-9)) - 1.0) * 100.0)
        out["excess_bps"] = float(ex.mean() * 100.0)
        out["excess_t"] = hac_t(ex, hac_lags)
        out["excess_ci_lo_bps"] = block_bootstrap_ci(ex, block=max(5, hac_lags + 1))[0] * 100.0
        out["excess_ci_hi_bps"] = block_bootstrap_ci(ex, block=max(5, hac_lags + 1))[1] * 100.0
    if factors is not None:
        out.update(factor_regression(r, factors, lags=max(1, hac_lags)))
    return out


def register_experiment(rows: list[dict], path: str | Path = None) -> None:
    p = Path(path) if path else RESULTS / "experiment_registry.csv"
    new = pd.DataFrame(rows)
    if p.exists():
        old = pd.read_csv(p)
        new = pd.concat([old, new], ignore_index=True)
    new.drop_duplicates(subset=[c for c in ["experiment_id"] if c in new.columns],
                        keep="last").to_csv(p, index=False)
