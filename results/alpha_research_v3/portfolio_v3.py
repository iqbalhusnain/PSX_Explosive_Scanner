"""Capital-constrained daily mark-to-market portfolio backtester (V3).

Key differences from V2's non-overlapping cohort books
------------------------------------------------------
* holdings are carried across rebalance dates instead of being liquidated and
  repurchased mechanically;
* costs are charged on executed one-way turnover only;
* entries/exits use rank buffers, minimum/maximum holds and trend exits;
* portfolio is marked to market every session, so drawdown is daily;
* price locks, suspensions and partial fills are enforced at execution;
* annual CGT uses realised-loss set-off rather than a winner-only haircut.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

import v3lib as L

warnings.filterwarnings("ignore", category=FutureWarning)

REQUIRED = [
    "date", "symbol", "eligible", "extreme_move", "entry_unbuyable", "Raw Close",
    "adj_open", "adj_close", "adv20_rs_m", "vol_20", "vol_z_20", "wick_tail_10",
    "donch_pos_126", "donch_pos_189", "donch_pos_252", "dist_hi_252",
    "rel_sec_60", "rel_mkt_252", "breadth_200", "score", "rank", "fwd_ret_60",
]


@dataclass
class PortfolioConfig:
    entry_n: int = 20
    exit_rank: int = 40
    rebalance: str = "weekly"
    min_hold: int = 0
    max_hold: int = 999
    buffer_days: int = 1
    partial_rebalance: float = 1.0
    vol_sizing: bool = False
    trend_exit_donch: float = -1.0
    dist_exit: float = -1.0
    liquidity_floor_m: float = 10.0
    half_spread_bps: float = 10.0
    max_positions: int = 20
    volume_confirm: bool = False
    sector_relative: bool = False
    relative_strength: bool = False
    upper_wick_filter: bool = False
    breadth_floor: float = 0.0
    universe: str = "all"
    cgt_rate: float = L.CGT_RATE

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PortfolioConfig":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def _freq_index(rebalance: str) -> int:
    return {"daily": 1, "weekly": 5, "biweekly": 10, "monthly": 21}.get(
        rebalance, 5)


def prepare_data(panel: pd.DataFrame, start: str | None = None,
                 end: str | None = None, score_col: str = "score") -> dict:
    """Precompute wide matrices once; reused by all configurations."""
    raw = panel.sort_values(["symbol", "date"]).reset_index(drop=True)
    # Rank is always derived from the selected score, so alternative Donchian
    # windows or composite scores can be tested without altering the panel.
    raw["rank"] = raw.groupby("date")[score_col].rank(
        ascending=False, method="first")
    calendar = pd.DatetimeIndex(sorted(raw["date"].unique()))
    if start:
        calendar = calendar[calendar >= pd.Timestamp(start)]
    if end:
        calendar = calendar[calendar <= pd.Timestamp(end)]
    symbols = pd.Index(sorted(raw["symbol"].unique()))
    d = raw[raw["date"].isin(calendar)]

    def pivot(col):
        if col not in d.columns:
            return pd.DataFrame(np.nan, index=calendar, columns=symbols)
        return d.pivot(index="date", columns="symbol", values=col).reindex(
            index=calendar, columns=symbols)

    p = {
        "calendar": calendar, "symbols": symbols, "raw": raw,
        "open": pivot("adj_open"), "close": pivot("adj_close").ffill(),
        "rawpx": pivot("Raw Close"), "adv": pivot("adv20_rs_m"),
        "vol": pivot("vol_20"), "score": pivot(score_col), "rank": pivot("rank"),
        "donch": pivot("donch_pos_252"), "dist_hi": pivot("dist_hi_252"),
        "sec_rel": pivot("rel_sec_60"), "rel_mkt": pivot("rel_mkt_252"),
        "wick": pivot("wick_tail_10"), "breadth": pivot("breadth_200"),
        "locked": pivot("entry_unbuyable").fillna(False).infer_objects(copy=False).astype(bool),
        "gap": pivot("Gap Sessions").fillna(1),
        "eligible": pivot("eligible").fillna(False).infer_objects(copy=False).astype(bool),
        "extreme": pivot("extreme_move").fillna(False).infer_objects(copy=False).astype(bool),
    }
    if "vol_z_20" in d.columns:
        p["vol_z"] = pivot("vol_z_20")
    p["tradable"] = p["eligible"] & ~p["extreme"] & (~p["locked"])
    return p


def slice_prep(prep: dict, start, end) -> dict:
    """Slice a prepared matrix dictionary to a calendar window (no recompute)."""
    cal = prep["calendar"]
    lo, hi = cal.searchsorted(pd.Timestamp(start)), cal.searchsorted(pd.Timestamp(end), side="right")
    lo, hi = int(lo), int(hi)
    out = {"calendar": cal[lo:hi], "symbols": prep["symbols"], "raw": prep["raw"]}
    for k, v in prep.items():
        if isinstance(v, pd.DataFrame):
            out[k] = v.iloc[lo:hi]
    return out


class ContinuousBacktest:
    def __init__(self, panel: pd.DataFrame | None, cfg: PortfolioConfig,
                 start: str | None = None, end: str | None = None,
                 prepared: dict | None = None):
        self.cfg = cfg
        self.raw = prepared["raw"] if prepared else panel.sort_values(
            ["symbol", "date"]).reset_index(drop=True)
        p = prepared or prepare_data(self.raw, start, end)
        self.calendar = p["calendar"]
        self.symbols = p["symbols"]
        for k in ("open", "close", "rawpx", "adv", "vol", "score", "rank",
                  "donch", "dist_hi", "sec_rel", "rel_mkt", "wick", "breadth",
                  "locked", "gap", "eligible", "extreme", "tradable"):
            setattr(self, k, p[k])
        self.vol_z = p.get("vol_z")

    def _pivot(self, d: pd.DataFrame, col: str) -> pd.DataFrame:
        if col not in d.columns:
            return pd.DataFrame(np.nan, index=self.calendar, columns=self.symbols)
        return d.pivot(index="date", columns="symbol", values=col).reindex(
            index=self.calendar, columns=self.symbols)

    def _one_way(self, price: float) -> float:
        return L.one_way_cost_bps(float(price), self.cfg.half_spread_bps)

    def run(self) -> dict:
        """Daily loop over precomputed numpy matrices (fast, auditable)."""
        cfg = self.cfg
        nT, nS = len(self.calendar), len(self.symbols)
        O = self.open.to_numpy(dtype=float)
        C = self.close.to_numpy(dtype=float)
        RP = self.rawpx.to_numpy(dtype=float)
        ADV = self.adv.to_numpy(dtype=float)
        VOL = self.vol.to_numpy(dtype=float)
        SC = self.score.to_numpy(dtype=float)
        RANK = self.rank.to_numpy(dtype=float)
        DON = self.donch.to_numpy(dtype=float)
        DH = self.dist_hi.to_numpy(dtype=float)
        LK = self.locked.to_numpy(dtype=bool)
        GP = self.gap.to_numpy(dtype=float)
        TR = self.tradable.to_numpy(dtype=bool)
        BR = self.breadth.to_numpy(dtype=float)
        SEC = self.sec_rel.to_numpy(dtype=float)
        RM = self.rel_mkt.to_numpy(dtype=float)
        WK = self.wick.to_numpy(dtype=float)
        VZ = (self.vol_z.to_numpy(dtype=float) if self.vol_z is not None
              else np.zeros((nT, nS)))
        syms = self.symbols.to_numpy()

        cash = 1.0
        holdings: dict[int, dict] = {}
        daily, trades, position_rows, bad_rank = [], [], [], {}
        nav_prev = 1.0
        freq = _freq_index(cfg.rebalance)
        all_j = np.arange(nS)

        for i in range(1, nT):
            ip = i - 1
            d, s = self.calendar[i], self.calendar[ip]
            sig_ok = TR[ip] & (ADV[ip] >= cfg.liquidity_floor_m) & (O[i] > 0)
            if cfg.volume_confirm:
                sig_ok &= np.nan_to_num(VZ[ip], nan=0.0) > 0
            if cfg.sector_relative:
                sig_ok &= np.nan_to_num(SEC[ip], nan=np.nan) > 0
            if cfg.relative_strength:
                sig_ok &= np.nan_to_num(RM[ip], nan=np.nan) > 0
            if cfg.upper_wick_filter:
                sig_ok &= np.nan_to_num(WK[ip], nan=np.nan) <= 0
            with np.errstate(invalid="ignore"):
                breadth = float(np.nanmean(BR[ip]))
            if not np.isfinite(breadth):
                breadth = 1.0
            allow_entries = breadth >= cfg.breadth_floor

            nav_prev = cash + sum(
                p["shares"] * (C[ip, j] if np.isfinite(C[ip, j]) else p["entry_px"])
                for j, p in holdings.items())

            # ---- exits -----------------------------------------------------
            for j in list(holdings):
                p = holdings[j]
                held = i - p["i"]
                r = RANK[ip, j]
                force = held >= cfg.max_hold
                trend = np.isfinite(DON[ip, j]) and DON[ip, j] < cfg.trend_exit_donch
                dist = np.isfinite(DH[ip, j]) and DH[ip, j] < cfg.dist_exit
                bad = bool(np.isfinite(r) and r > cfg.exit_rank)
                bad_rank[j] = bad_rank.get(j, 0) + 1 if bad else 0
                buffered = bad and bad_rank[j] >= cfg.buffer_days
                if not (force or trend or dist or (buffered and held >= cfg.min_hold)):
                    continue
                op = O[i, j]
                if not np.isfinite(op) or op <= 0 or LK[ip, j] or GP[i, j] > 1:
                    continue  # unfilled; retry next session
                qty = p["shares"]
                cost_bps = self._one_way(RP[i, j])
                proceeds = qty * op * (1.0 - cost_bps / 10000.0)
                entry_notional = qty * p["entry_px"] * (1.0 + p["entry_cost_bps"] / 10000.0)
                pnl = proceeds - entry_notional
                cash += proceeds
                trades.append({
                    "symbol": syms[j], "entry_date": p["date"], "exit_date": d,
                    "entry_px": p["entry_px"], "exit_px": op,
                    "entry_cost_bps": p["entry_cost_bps"], "exit_cost_bps": cost_bps,
                    "pnl": pnl, "return_pct": pnl / entry_notional * 100.0,
                    "shares": qty, "entry_notional": entry_notional,
                    "exit_notional": proceeds,
                    "days_held": held, "reason": "rank" if buffered else
                    ("max_hold" if force else "trend"),
                })
                del holdings[j]
                bad_rank.pop(j, None)

            # ---- entries ----------------------------------------------------
            if allow_entries and i % freq == 0:
                ok = sig_ok & np.isfinite(SC[ip])
                if holdings:
                    ok = ok & ~np.isin(all_j, list(holdings))
                idx = np.flatnonzero(ok)
                if idx.size:
                    order = idx[np.argsort(-SC[ip, idx], kind="stable")][:cfg.entry_n]
                    free = cfg.max_positions - len(holdings)
                    n_new = min(free, len(order))
                    if cfg.partial_rebalance < 1.0:
                        n_new = min(n_new, max(1, int(np.ceil(
                            cfg.max_positions * cfg.partial_rebalance))))
                    order = order[:n_new]
                    if cfg.vol_sizing and order.size:
                        med = np.nanmedian(VOL[ip, order])
                        vol = np.where(np.isfinite(VOL[ip, order]) & (VOL[ip, order] > 0),
                                       VOL[ip, order], med if np.isfinite(med) and med > 0 else 1.0)
                        iv = 1.0 / vol
                        w = iv / iv.sum()
                        w = np.minimum(w, 2.0 / cfg.max_positions)
                        w = w / w.sum()
                    else:
                        w = np.full(order.size, 1.0 / cfg.max_positions)
                    for k, j in enumerate(order):
                        op = O[i, j]
                        if not np.isfinite(op) or op <= 0 or LK[ip, j] or GP[i, j] > 1:
                            continue
                        cost_bps = self._one_way(RP[i, j])
                        budget = min(float(w[k]) * nav_prev, max(0.0, cash))
                        if budget <= 0:
                            continue
                        qty = budget / (op * (1.0 + cost_bps / 10000.0))
                        cash -= qty * op * (1.0 + cost_bps / 10000.0)
                        holdings[int(j)] = {"shares": qty, "entry_px": op,
                                            "entry_cost_bps": cost_bps,
                                            "date": d, "i": i}

            # ---- close of day ----------------------------------------------
            mv = 0.0
            for j, p in holdings.items():
                cl = C[i, j]
                p["_val"] = p["shares"] * (cl if np.isfinite(cl) else p["entry_px"])
                mv += p["_val"]
            nav = cash + mv
            for j, p in holdings.items():
                position_rows.append({
                    "date": d, "symbol": syms[j], "shares": p["shares"],
                    "market_value": p["_val"],
                    "weight": p["_val"] / nav if nav > 0 else 0.0,
                    "entry_date": p["date"], "entry_px": p["entry_px"]})
            daily.append({"date": d, "equity": nav, "ret": nav / nav_prev - 1.0,
                          "cash": cash, "n_positions": len(holdings),
                          "exposure": mv / nav if nav > 0 else 0.0,
                          "breadth": breadth})
            nav_prev = nav

        eq = pd.DataFrame(daily).set_index("date")
        trade_df = pd.DataFrame(trades)
        if not trade_df.empty:
            trade_df["exit_year"] = trade_df["exit_date"].dt.year
        tax = self._cgt(trade_df)
        if tax:
            eq["tax"] = 0.0
            for yr, amt in tax["tax_by_year"].items():
                mask = trade_df["exit_year"] == yr
                for idx, row in trade_df[mask].iterrows():
                    if row["exit_date"] in eq.index and row["pnl"] > 0:
                        share = row["pnl"] / trade_df.loc[mask & (trade_df.pnl > 0), "pnl"].sum()
                        eq.loc[row["exit_date"], "tax"] += amt * share
            eq["after_tax_ret"] = eq["ret"] - eq["tax"] / eq["equity"].shift(1).fillna(1.0)
            eq["after_tax_equity"] = (1.0 + eq["after_tax_ret"]).cumprod()
        positions = pd.DataFrame(position_rows)
        return {"equity": eq, "trades": trade_df, "positions": positions,
                "tax": tax, "config": cfg.as_dict()}

    def _cgt(self, trades: pd.DataFrame) -> dict:
        if trades.empty:
            return {}
        tax_by_year, after = {}, trades["pnl"].copy()
        for yr, g in trades.groupby("exit_year"):
            gains = float(g.loc[g.pnl > 0, "pnl"].sum())
            losses = float(g.loc[g.pnl < 0, "pnl"].sum())
            due = self.cfg.cgt_rate * max(0.0, gains + losses)
            tax_by_year[int(yr)] = float(due)
        return {"tax_by_year": tax_by_year, "total_tax": float(sum(tax_by_year.values()))}

    def _position_history(self, dates: pd.DatetimeIndex) -> pd.DataFrame:
        # Lightweight reconstruction: daily exposure/position count is the
        # auditable position history; full trade-level holdings are in trades.
        return pd.DataFrame({"date": dates, "n_positions": 0}).set_index("date")


def fixed_cohort_daily(panel: pd.DataFrame, h: int, n: int, start: str | None = None,
                       end: str | None = None) -> tuple[pd.Series, pd.DataFrame]:
    """Daily MTM series for V2's fixed h-session Donchian book."""
    raw = panel.sort_values(["symbol", "date"]).reset_index(drop=True)
    u = L.eligible(raw, drop_unbuyable=True)
    d = u.dropna(subset=["donch_pos_252", f"fwd_ret_{h}"]).copy()
    d = d.assign(_rk=d.groupby("date")["donch_pos_252"].rank(
        ascending=False, method="first"))
    d = d[d._rk <= n]
    cal = pd.DatetimeIndex(sorted(raw["date"].unique()))
    if start:
        cal = cal[cal >= pd.Timestamp(start)]
    if end:
        cal = cal[cal <= pd.Timestamp(end)]
    close = raw.pivot(index="date", columns="symbol", values="adj_close").reindex(cal).ffill()
    openp = raw.pivot(index="date", columns="symbol", values="adj_open").reindex(cal)
    dates = np.array(sorted(d["date"].unique()))
    rebal = pd.DatetimeIndex(dates[::h])
    rebal = rebal[(rebal >= cal[0]) & (rebal <= cal[-1])]
    pos = {x: i for i, x in enumerate(cal)}
    out = {}
    trades = []
    for dt in rebal:
        i = pos.get(dt)
        if i is None or i + h >= len(cal):
            continue
        g = d[d.date == dt].sort_values("donch_pos_252", ascending=False).head(n)
        if len(g) < 5:
            continue
        syms = list(g.symbol)
        costs = dict(zip(syms, [L.round_trip_cost_bps(p) / 200.0 for p in g["Raw Close"]]))
        for k in range(i + 1, i + h + 1):
            vals = []
            for sym in syms:
                cl = close.iloc[k].get(sym, np.nan)
                if not np.isfinite(cl):
                    vals.append(0.0)
                    continue
                if k == i + 1:
                    op = openp.iloc[k].get(sym, np.nan)
                    r = cl / op - 1.0 if np.isfinite(op) and op > 0 else 0.0
                    r -= costs[sym] / 100.0
                else:
                    prev = close.iloc[k - 1].get(sym, np.nan)
                    r = cl / prev - 1.0 if np.isfinite(prev) and prev > 0 else 0.0
                    if k == i + h:
                        r -= costs[sym] / 100.0
                vals.append(r)
            out[cal[k]] = float(np.mean(vals))
        for sym in syms:
            trades.append({"date": dt, "symbol": sym, "h": h, "n": n,
                           "fwd_ret_pct": float(g[g.symbol == sym][f"fwd_ret_{h}"].iloc[0]),
                           "cost_bps": float(L.round_trip_cost_bps(
                               g[g.symbol == sym]["Raw Close"].iloc[0]))})
    s = pd.Series(out).sort_index()
    return s, pd.DataFrame(trades)
