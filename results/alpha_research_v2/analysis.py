"""Analysis engine for V2: scoring, cohort portfolios, regime splits.

Two ideas keep the results honest and cheap to compute:

1. **Cohort portfolios.** A book is formed on a rebalance date, held for
   exactly ``h`` sessions, then sold. Cohorts never overlap, so the equity
   curve is a product of independent holding-period returns and there is no
   double counting of the same forward window. Turnover is therefore
   ``2/h`` per session by construction and is reported, not assumed.

2. **Excess is always versus the equal-weight eligible universe** measured over
   the same window. That removes the market and makes the long-only claim an
   actual claim about stock selection.

Costs are charged per name at that name's own raw price through the V1 cost
model, so a book that drifts into penny stocks pays for it automatically.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import v2lib as L


# ---------------------------------------------------------------------------
# universe and scores
# ---------------------------------------------------------------------------
def universe(panel: pd.DataFrame, min_price: float | None = None,
             min_adv_m: float | None = None, drop_extremes: bool = True) -> pd.DataFrame:
    u = panel[panel["eligible"]]
    if min_price is not None:
        u = u[u["Raw Close"] >= min_price]
    if min_adv_m is not None:
        u = u[u["adv20_rs_m"] >= min_adv_m]
    if drop_extremes:
        u = u[~u["extreme_move"].astype(bool)]
    return u


def composite_score(df: pd.DataFrame, features: dict[str, float],
                    group: str = "date") -> pd.Series:
    """Cross-sectional percentile score; ``sign`` = +1 means high is good."""
    total = pd.Series(0.0, index=df.index)
    for f, sign in features.items():
        pct = df.groupby(group)[f].rank(pct=True)
        total = total + sign * pct.fillna(0.5)
    return total / max(len(features), 1)


def zscore(df: pd.DataFrame, cols: list[str], group: str = "date") -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        mu = out.groupby(group)[c].transform("mean")
        sd = out.groupby(group)[c].transform("std")
        out[c] = ((out[c] - mu) / sd.replace(0, np.nan)).clip(-4, 4)
    return out


# ---------------------------------------------------------------------------
# cohort portfolio
# ---------------------------------------------------------------------------
def cohort_sim(df: pd.DataFrame, score: str, h: int, top_n: int = 10,
               weight: str = "equal", half_spread_bps: float = L.HALF_SPREAD_BPS,
               vol_target: float | None = None, regime: str | None = None,
               score_ascending: bool = False, min_names: int = 5,
               cost_cap_pct: float = 3.0) -> dict:
    """Non-overlapping h-session book; returns equity, cohorts and trades."""
    cols = ["date", "symbol", "sector", score, f"fwd_ret_{h}", "Raw Close",
            "adv20_rs_m", "vol_20", "entry_unbuyable", "extreme_move"]
    if regime:
        cols.append(regime)
    d = df[[c for c in cols if c in df.columns]].dropna(subset=[score, f"fwd_ret_{h}"])
    d = d[~d["entry_unbuyable"].astype(bool)]
    if d.empty:
        return {"cohorts": pd.DataFrame(), "equity": pd.Series(dtype=float),
                "trades": pd.DataFrame()}

    dates = np.array(sorted(d["date"].unique()))
    rebal = dates[::h]
    use = d[d["date"].isin(rebal)]

    cohorts, trades = [], []
    for dt, g in use.groupby("date", sort=True):
        g = g.assign(_rk=g[score].rank(ascending=score_ascending, method="first"))
        book = g[g["_rk"] <= top_n]
        if len(book) < min_names:
            continue
        w_all = g["adv20_rs_m"].clip(lower=1e-9)
        uni_ew = float(g[f"fwd_ret_{h}"].mean())
        uni_aw = float((g[f"fwd_ret_{h}"] * w_all).sum() / w_all.sum())
        if regime and not bool(book[regime].iloc[0]):
            cohorts.append({"date": dt, "n": 0, "gross_pct": 0.0, "cost_pct": 0.0,
                            "net_pct": 0.0, "uni_pct": uni_ew,
                            "uni_advw_pct": uni_aw, "exposure": 0.0})
            continue
        cost = np.array([L.round_trip_bps(p, half_spread_bps) / 100.0
                         for p in book["Raw Close"]])
        if weight == "equal":
            w = np.full(len(book), 1.0 / len(book))
        elif weight == "inv_vol":
            iv = 1.0 / book["vol_20"].replace(0, np.nan).fillna(book["vol_20"].median())
            w = (iv / iv.sum()).to_numpy()
        else:
            raise ValueError(weight)
        gross = float((book[f"fwd_ret_{h}"].to_numpy() * w).sum())
        cst = float((cost * w).sum())
        exposure = 1.0
        if vol_target is not None:
            rv = float(book["vol_20"].median()) / 100.0 * np.sqrt(252)
            exposure = float(np.clip(vol_target / max(rv, 1e-6), 0.0, 1.0))
        net = (gross - cst) * exposure
        cohorts.append({"date": dt, "n": len(book), "gross_pct": gross,
                        "cost_pct": cst, "net_pct": net,
                        "uni_pct": uni_ew, "uni_advw_pct": uni_aw,
                        "exposure": exposure})
        for _, r in book.iterrows():
            trades.append({"date": dt, "symbol": r["symbol"],
                           "sector": r.get("sector"), "score": float(r[score]),
                           "px": float(r["Raw Close"]),
                           "fwd_ret_pct": float(r[f"fwd_ret_{h}"]),
                           "cost_bps": float(L.round_trip_bps(r["Raw Close"], half_spread_bps))})

    cdf = pd.DataFrame(cohorts)
    if cdf.empty:
        return {"cohorts": cdf, "equity": pd.Series(dtype=float), "trades": pd.DataFrame()}
    cdf["excess_pct"] = cdf["net_pct"] - cdf["uni_pct"]
    cdf["excess_advw_pct"] = cdf["net_pct"] - cdf["uni_advw_pct"]
    equity = (1.0 + cdf["net_pct"] / 100.0).cumprod()
    return {"cohorts": cdf, "equity": pd.Series(equity.to_numpy(), index=cdf["date"]),
            "trades": pd.DataFrame(trades)}


def metrics(cohorts: pd.DataFrame, h: int, lags: int | None = None) -> dict:
    """Metrics of a cohort series. HAC lag defaults to ``h`` (conservative)."""
    if cohorts.empty:
        return {"periods": 0}
    return metrics_from(cohorts, h, lags=h if lags is None else lags)


def metrics_from(cohorts: pd.DataFrame, h: int, lags: int = 0) -> dict:
    if cohorts.empty:
        return {"periods": 0}
    net = cohorts["net_pct"].to_numpy() / 100.0
    per_year = 252.0 / h
    total = float(np.prod(1.0 + net) - 1.0)
    n = len(net)
    years = n / per_year
    ann = (1.0 + total) ** (1.0 / max(years, 1e-9)) - 1.0 if years > 0 else np.nan
    eq = np.cumprod(1.0 + net)
    dd = float((eq / np.maximum.accumulate(eq) - 1.0).min())
    uni = cohorts["uni_pct"].to_numpy() / 100.0
    ex = cohorts["excess_pct"].to_numpy() / 100.0
    exa = cohorts["excess_advw_pct"].to_numpy() / 100.0
    uni_curve = (1.0 + cohorts["uni_pct"].to_numpy() / 100.0).prod()
    advw_curve = (1.0 + cohorts["uni_advw_pct"].to_numpy() / 100.0).prod()
    uni_ann = uni_curve ** (1.0 / max(years, 1e-9)) - 1.0 if years > 0 else np.nan
    advw_ann = advw_curve ** (1.0 / max(years, 1e-9)) - 1.0 if years > 0 else np.nan
    return {
        "periods": n,
        "years": years,
        "total_return_pct": total * 100.0,
        "ann_return_pct": ann * 100.0,
        "ann_vol_pct": float(np.std(net, ddof=1) * np.sqrt(per_year) * 100.0),
        "sharpe": float(np.mean(net) / np.std(net, ddof=1) * np.sqrt(per_year))
        if np.std(net, ddof=1) > 0 else np.nan,
        "max_dd_pct": dd * 100.0,
        "hit_rate": float((net > 0).mean()),
        "gross_bps": float(cohorts["gross_pct"].mean() * 100.0),
        "cost_bps": float(cohorts["cost_pct"].mean() * 100.0),
        "net_bps": float(cohorts["net_pct"].mean() * 100.0),
        "uni_bps": float(cohorts["uni_pct"].mean() * 100.0),
        "excess_bps": float(cohorts["excess_pct"].mean() * 100.0),
        "excess_t": L.summarize(cohorts["excess_pct"], lags=lags)["t"],
        "excess_advw_bps": float(cohorts["excess_advw_pct"].mean() * 100.0),
        "excess_advw_t": L.summarize(cohorts["excess_advw_pct"], lags=lags)["t"],
        "uni_advw_bps": float(cohorts["uni_advw_pct"].mean() * 100.0),
        "uni_ann_pct": float(uni_ann) * 100.0,
        "advw_ann_pct": float(advw_ann) * 100.0,
        "net_t": L.summarize(cohorts["net_pct"], lags=lags)["t"],
        "avg_hold_days": h,
        "turnover_per_year": 2.0 * per_year,
        "avg_exposure": float(cohorts["exposure"].mean()),
        "breakeven_cost_bps": float(cohorts["gross_pct"].mean() * 100.0),
        "avg_positions": float(cohorts["n"].mean()),
    }


def buy_and_hold(df: pd.DataFrame, h: int) -> pd.Series:
    """Equal-weight eligible universe over the same cohorts (gross)."""
    d = df.dropna(subset=[f"fwd_ret_{h}"])
    dates = np.array(sorted(d["date"].unique()))
    rebal = dates[::h]
    s = d[d["date"].isin(rebal)].groupby("date")[f"fwd_ret_{h}"].mean()
    return s


# ---------------------------------------------------------------------------
# fast daily book series (used by the walk-forward)
# ---------------------------------------------------------------------------
def cost_bps_map(price: pd.Series, half_spread_bps: float = L.HALF_SPREAD_BPS) -> pd.Series:
    """Vectorised round-trip cost in bps; the model is a step function of price."""
    p = price.round(4)
    uniq = np.unique(p.dropna().to_numpy(dtype=float))
    table = {float(u): L.round_trip_bps(float(u), half_spread_bps)
             for u in uniq if u > 0}
    return p.map(table)


def daily_books(df: pd.DataFrame, score: str, h: int, top_n: int = 10,
                min_names: int = 5) -> pd.DataFrame:
    """Top-``n`` book re-formed every session, held ``h`` sessions.

    Rows are indexed by formation date and carry the h-session forward return of
    the book (``gross_pct``), its per-name cost (``cost_pct``), the net return
    and the two benchmarks measured over the same ``h`` sessions. Because the
    books overlap by construction, the series is *not* an equity curve; subsample
    every ``h``-th row (see ``cohort_view``) before compounding.
    """
    y = f"fwd_ret_{h}"
    need = ["date", "symbol", "Raw Close", "adv20_rs_m", "entry_unbuyable",
            y, score, "cost_bps"]
    d = df[need].dropna(subset=[score, y])
    d = d[~d["entry_unbuyable"].astype(bool)]
    if d.empty:
        return pd.DataFrame()
    d = d.assign(_rk=d.groupby("date")[score].rank(ascending=False, method="first"))
    bk = d[d["_rk"] <= top_n]
    g = bk.groupby("date").agg(n=("symbol", "size"), gross_pct=(y, "mean"),
                               cost_bps=("cost_bps", "mean"),
                               px=("Raw Close", "median"),
                               adv_m=("adv20_rs_m", "median"))
    g = g[g["n"] >= min_names]
    if g.empty:
        return g
    w = d["adv20_rs_m"].clip(lower=1e-9)
    d = d.assign(_wy=d[y] * w, _w=w)
    uni = d.groupby("date").agg(uni_pct=(y, "mean"), _wy=("_wy", "sum"),
                                _w=("_w", "sum"))
    uni["uni_advw_pct"] = uni["_wy"] / uni["_w"]
    g = g.join(uni[["uni_pct", "uni_advw_pct"]], how="left")
    g["cost_pct"] = g["cost_bps"] / 100.0
    g["net_pct"] = g["gross_pct"] - g["cost_pct"]
    g["excess_pct"] = g["net_pct"] - g["uni_pct"]
    g["excess_advw_pct"] = g["net_pct"] - g["uni_advw_pct"]
    g["exposure"] = 1.0
    return g


def cohort_view(per: pd.DataFrame, h: int) -> pd.DataFrame:
    """Non-overlapping subsample of a daily book series (every h-th date)."""
    return per.iloc[::h]


def daily_book_pair(df: pd.DataFrame, score: str, h: int, top_n: int = 10,
                    min_names: int = 5) -> pd.DataFrame:
    """Top-``n`` and bottom-``n`` books in one pass, for causal sign selection.

    Returns a per-date frame with ``gross_hi``/``cost_hi`` (top book) and
    ``gross_lo``/``cost_lo`` (bottom book) plus both benchmarks, all measured
    over the same ``h``-session forward window.
    """
    y = f"fwd_ret_{h}"
    need = ["date", "symbol", "Raw Close", "adv20_rs_m", "entry_unbuyable",
            y, score, "cost_bps"]
    d = df[need].dropna(subset=[score, y])
    d = d[~d["entry_unbuyable"].astype(bool)]
    if d.empty:
        return pd.DataFrame()
    d = d.assign(_rk=d.groupby("date")[score].rank(ascending=False, method="first"),
                 _n=d.groupby("date")[score].transform("size"))
    hi = d[d["_rk"] <= top_n]
    lo = d[d["_rk"] > d["_n"] - top_n]
    a = hi.groupby("date").agg(n_hi=("symbol", "size"), gross_hi=(y, "mean"),
                               cost_hi=("cost_bps", "mean"))
    b = lo.groupby("date").agg(n_lo=("symbol", "size"), gross_lo=(y, "mean"),
                               cost_lo=("cost_bps", "mean"))
    w = d["adv20_rs_m"].clip(lower=1e-9)
    d = d.assign(_wy=d[y] * w, _w=w)
    u = d.groupby("date").agg(uni_pct=(y, "mean"), _wy=("_wy", "sum"),
                              _w=("_w", "sum"))
    u["uni_advw_pct"] = u["_wy"] / u["_w"]
    g = a.join(b).join(u[["uni_pct", "uni_advw_pct"]])
    g = g[(g["n_hi"] >= min_names) & (g["n_lo"] >= min_names)]
    return g.drop(columns=["_wy", "_w"], errors="ignore")


def signed_view(per: pd.DataFrame, side: int) -> pd.DataFrame:
    """Turn a book pair into a single signed book series."""
    out = pd.DataFrame(index=per.index)
    if side > 0:
        out["gross_pct"] = per["gross_hi"]
        out["cost_pct"] = per["cost_hi"] / 100.0
        out["n"] = per["n_hi"]
    else:
        out["gross_pct"] = per["gross_lo"]
        out["cost_pct"] = per["cost_lo"] / 100.0
        out["n"] = per["n_lo"]
    out["net_pct"] = out["gross_pct"] - out["cost_pct"]
    out["uni_pct"] = per["uni_pct"]
    out["uni_advw_pct"] = per["uni_advw_pct"]
    out["excess_pct"] = out["net_pct"] - out["uni_pct"]
    out["excess_advw_pct"] = out["net_pct"] - out["uni_advw_pct"]
    out["exposure"] = 1.0
    return out


# ---------------------------------------------------------------------------
# conditional / stability measurements
# ---------------------------------------------------------------------------
def ic_by(df: pd.DataFrame, feature: str, target: str, by: str,
          min_n: int = 40) -> pd.DataFrame:
    """IC of ``feature`` vs ``target`` within each level of ``by``."""
    work = df[["date", by, feature, target]].dropna().copy()
    if work.empty:
        return pd.DataFrame()
    work[by] = work[by].astype(str)
    out = []
    for level, g in work.groupby(by):
        ic = L.rank_ic_series(g, feature, target, min_n=min_n)
        s = L.summarize(ic, lags=int(target.split("_")[-1]))
        out.append({by: level, "n_dates": s["n"], "ic_mean": s["mean"],
                    "ic_t": s["t"], "pct_pos": s["pct_pos"]})
    return pd.DataFrame(out)


def yearly_ic(df: pd.DataFrame, feature: str, target: str) -> pd.DataFrame:
    h = int(target.split("_")[-1])
    work = df[["date", feature, target]].dropna().copy()
    work["year"] = work["date"].dt.year
    out = []
    for yr, g in work.groupby("year"):
        ic = L.rank_ic_series(g, feature, target, min_n=40)
        s = L.summarize(ic, lags=h)
        out.append({"year": int(yr), "n_dates": s["n"], "ic_mean": s["mean"],
                    "ic_t": s["t"]})
    return pd.DataFrame(out)


def decile_detail(df: pd.DataFrame, feature: str, h: int, n_bins: int = 10,
                  min_n: int = 50) -> pd.DataFrame:
    """Decile ladder with the liquidity and cost of each decile."""
    y = f"fwd_ret_{h}"
    work = df[["date", feature, y, "Raw Close", "adv20_rs_m"]].dropna(
        subset=[feature, y])
    if work.empty:
        return pd.DataFrame()
    work["q"] = work.groupby("date")[feature].transform(
        lambda s: np.floor((s.rank(method="first") - 1) / len(s) * n_bins)).astype(int)
    width = work.groupby("date")["q"].nunique()
    work = work[work["date"].isin(width[width == n_bins].index)]
    if work.empty:
        return pd.DataFrame()
    per = work.groupby(["date", "q"]).agg(ret=(y, "mean"), px=("Raw Close", "median"),
                                          adv=("adv20_rs_m", "median")).reset_index()
    uni = work.groupby("date")[y].mean()
    out = []
    for k in range(n_bins):
        g = per[per["q"] == k].set_index("date")
        exc = (g["ret"] - uni.reindex(g.index)).dropna()
        out.append({"decile": k, "mean_bps": float(g["ret"].mean() * 100),
                    "excess_bps": float(exc.mean() * 100),
                    "excess_t": L.summarize(exc, lags=h)["t"],
                    "median_px": float(g["px"].median()),
                    "median_adv_m": float(g["adv"].median()),
                    "cost_bps": float(np.mean([L.round_trip_bps(p)
                                               for p in g["px"].dropna()])),
                    "n_dates": int(len(g))})
    return pd.DataFrame(out)
