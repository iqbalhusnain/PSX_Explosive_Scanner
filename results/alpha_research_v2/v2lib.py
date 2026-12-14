"""Shared infrastructure for the V2 multi-timeframe alpha programme.

Design rules carried over from V1 and enforced here:

* every statistic is computed **within a date** (the cross-section) and then
  aggregated over dates, never by pooling rows across dates;
* forward returns start at the **next session's open**, never at the close of
  the signal bar;
* overlapping forward windows are accounted for with HAC standard errors whose
  lag scales with the holding period;
* costs come from one model (``costs.py`` in the V1 folder) so that gross and
  net numbers can never drift apart between reports.

Nothing in this module reads a report. Reports are rendered from the CSV/JSON
artefacts it and the phase scripts emit.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
V1 = r"<V1_RESEARCH_DIR>"
DAILY_DIR = r"<DAILY_DATA_DIR>"
INTRADAY_DIR = r"<INTRADAY_DATA_DIR>"
SECTOR_JSON = r"<SECTOR_JSON>"

PANEL = os.path.join(HERE, "daily_panel.parquet")
RESEARCH = os.path.join(HERE, "daily_research.parquet")
MARKET = os.path.join(HERE, "daily_market.parquet")
WEEKLY = os.path.join(HERE, "weekly_research.parquet")

# base universe: point-in-time, no survivorship filter
MIN_HISTORY = 250          # sessions of own history before a name can be traded
MIN_ADV_RS = 10e6          # 20-session average daily traded value
MIN_PRICE = 10.0           # raw share price
CAL_MIN_SYMBOLS = 100      # a session must have this many names to count

HALF_SPREAD_BPS = 10.0
BPS_PER_PCT = 100.0        # panel returns are in percent


# ---------------------------------------------------------------------------
# cost model (single source of truth: V1 costs.py)
# ---------------------------------------------------------------------------
def _load_costs():
    path = os.path.join(V1, "costs.py")
    spec = importlib.util.spec_from_file_location("v1_costs", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["v1_costs"] = mod          # dataclasses need the module registered
    spec.loader.exec_module(mod)
    return mod


costs = _load_costs()
COST = costs.CostModel()


def round_trip_bps(price: float, half_spread_bps: float = HALF_SPREAD_BPS) -> float:
    return COST.round_trip_bps(price, half_spread_bps=half_spread_bps)


# ---------------------------------------------------------------------------
# data loading
# ---------------------------------------------------------------------------
def load_panel(columns: list[str] | None = None) -> pd.DataFrame:
    if columns is not None:
        columns = list(dict.fromkeys(columns))   # dedupe, keep order
    df = pd.read_parquet(RESEARCH, columns=columns)
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
    return df


def load_market() -> pd.DataFrame:
    m = pd.read_parquet(MARKET)
    m["date"] = pd.to_datetime(m["date"])
    return m.set_index("date").sort_index()


def load_weekly() -> pd.DataFrame:
    w = pd.read_parquet(WEEKLY)
    w["date"] = pd.to_datetime(w["date"])
    return w


def sectors() -> dict[str, str]:
    with open(SECTOR_JSON, encoding="utf-8") as fh:
        raw = json.load(fh)
    return {str(k).upper(): str(v).upper() for k, v in raw.items()}


# ---------------------------------------------------------------------------
# inference
# ---------------------------------------------------------------------------
def _hac_se(x: np.ndarray, lags: int) -> float:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 3:
        return np.nan
    try:
        from statsmodels.api import OLS

        fit = OLS(x, np.ones(n)).fit(cov_type="HAC", cov_kwds={"maxlags": max(0, lags)})
        return float(fit.bse[0])
    except Exception:  # pragma: no cover
        mu, d = x.mean(), x - x.mean()
        s = float(d @ d) / n
        for lag in range(1, min(lags, n - 1) + 1):
            w = 1.0 - lag / (lags + 1.0)
            s += 2.0 * w * float(d[lag:] @ d[:-lag]) / n
        return float(np.sqrt(max(s, 0.0) / n))


def summarize(series, lags: int = 0) -> dict:
    """Mean / IR / HAC t / bootstrap CI of a per-date measurement series."""
    x = pd.Series(series, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    n = len(x)
    if n < 3:
        return {"n": n, "mean": np.nan, "std": np.nan, "ir": np.nan,
                "t": np.nan, "pct_pos": np.nan, "ci_lo": np.nan, "ci_hi": np.nan}
    mean = float(x.mean())
    std = float(x.std(ddof=1))
    se = _hac_se(x.to_numpy(), lags)
    lo, hi = block_bootstrap_mean(x, block=max(5, int(lags) + 1))
    return {"n": n, "mean": mean, "std": std,
            "ir": mean / std if std > 0 else np.nan,
            "t": mean / se if se and np.isfinite(se) and se > 0 else np.nan,
            "pct_pos": float((x > 0).mean()), "ci_lo": lo, "ci_hi": hi}


def block_bootstrap_mean(series, n_boot: int = 2000, block: int = 5,
                         seed: int = 7) -> tuple[float, float]:
    x = pd.Series(series, dtype=float).dropna().to_numpy()
    n = len(x)
    if n < block * 3:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=(n_boot, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n_boot, -1)[:, :n]
    means = x[idx].mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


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


def t_to_p(t) -> np.ndarray | float:
    from scipy.stats import norm

    arr = np.asarray(t, dtype=float)
    with np.errstate(invalid="ignore"):
        p = 2.0 * norm.sf(np.abs(arr))
    p = np.where(np.isfinite(arr), p, np.nan)
    return float(p) if p.ndim == 0 else p


# ---------------------------------------------------------------------------
# cross-sectional measurements
# ---------------------------------------------------------------------------
def _demeaned_ranks(sub: pd.DataFrame, col: str) -> pd.Series:
    r = sub.groupby("date")[col].rank(method="average")
    return r - r.groupby(sub["date"]).transform("mean")


def rank_ic_series(df: pd.DataFrame, x: str, y: str, min_n: int = 30,
                   group: str = "date") -> pd.Series:
    sub = df[[group, x, y]].dropna()
    if sub.empty:
        return pd.Series(dtype=float)
    xc = _demeaned_ranks(sub, x)
    yc = _demeaned_ranks(sub, y)
    g = sub[group]
    num = (xc * yc).groupby(g).sum()
    den = np.sqrt((xc ** 2).groupby(g).sum() * (yc ** 2).groupby(g).sum())
    ic = (num / den).replace([np.inf, -np.inf], np.nan)
    n = xc.groupby(g).size()
    return ic[n >= min_n].dropna()


def pearson_ic_series(df: pd.DataFrame, x: str, y: str, min_n: int = 30,
                      group: str = "date") -> pd.Series:
    sub = df[[group, x, y]].dropna()
    if sub.empty:
        return pd.Series(dtype=float)
    g = sub[group]
    xc = sub[x] - g.map(sub.groupby(group)[x].mean())
    yc = sub[y] - g.map(sub.groupby(group)[y].mean())
    num = (xc * yc).groupby(g).sum()
    den = np.sqrt((xc ** 2).groupby(g).sum() * (yc ** 2).groupby(g).sum())
    ic = (num / den).replace([np.inf, -np.inf], np.nan)
    n = xc.groupby(g).size()
    return ic[n >= min_n].dropna()


def decile_table(df: pd.DataFrame, x: str, y: str, n_bins: int = 10,
                 min_n: int = 30) -> tuple[pd.DataFrame, dict]:
    """Within-date quantile means of ``y``; returns (table, spreads)."""
    work = df[["date", x, y]].dropna().copy()
    if work.empty:
        return pd.DataFrame(), {}
    work["q"] = work.groupby("date")[x].transform(
        lambda s: np.floor(s.rank(method="first", pct=True) * n_bins).clip(0, n_bins - 1))
    width = work.groupby("date")["q"].nunique()
    keep = width[width == n_bins].index
    work = work[work["date"].isin(keep)]
    if work.empty:
        return pd.DataFrame(), {}
    per = work.groupby(["date", "q"])[y].mean().unstack()
    uni = work.groupby("date")[y].mean()
    top = per[n_bins - 1] - uni
    bot = per[0] - uni
    spread = per[n_bins - 1] - per[0]
    table = pd.DataFrame({
        "quantile": np.arange(n_bins),
        "mean": per.mean().to_numpy(),
        "n_dates": per.notna().sum().to_numpy(),
    })
    out = {
        "spread_series": spread.dropna(),
        "top_minus_uni": top.dropna(),
        "bottom_minus_uni": bot.dropna(),
        "universe_mean": float(uni.mean()),
    }
    return table, out


def top_n_series(df: pd.DataFrame, score: str, y: str, n: int = 10,
                 ascending: bool = False) -> pd.Series:
    """Per-date mean ``y`` of the top ``n`` names by ``score``."""
    work = df[["date", score, y]].dropna()
    if work.empty:
        return pd.Series(dtype=float)
    work = work.sort_values(["date", score], ascending=[True, ascending])
    head = work.groupby("date").head(n)
    return head.groupby("date")[y].mean()


def universe_series(df: pd.DataFrame, y: str) -> pd.Series:
    return df.groupby("date")[y].mean()


# ---------------------------------------------------------------------------
# report helpers
# ---------------------------------------------------------------------------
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


def md_table(rows: list[list], header: list[str], nd: int = 2) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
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


def write_json(path: str, obj) -> None:
    def _default(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        if isinstance(o, (pd.Timestamp,)):
            return str(o)
        raise TypeError(type(o))

    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, default=_default)


def config(tag: str) -> dict:
    p = os.path.join(HERE, "configs", f"{tag}.json")
    with open(p, encoding="utf-8") as fh:
        cfg = json.load(fh)
    print(f"config: {tag} -> {json.dumps(cfg)[:200]}")
    return cfg
