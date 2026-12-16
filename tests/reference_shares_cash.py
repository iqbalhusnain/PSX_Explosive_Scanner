
"""Independent shares-and-cash reference engine for V3.4 validation.

Intentionally does NOT import production accounting functions from v31_engine.
Uses explicit loops and share+cash state. Cost rates are computed independently
from the documented schedule in results/alpha_research_v3_1/costs.py.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

# Independent copy of documented PSX schedule (from results/alpha_research_v3_1/costs.py)
# Brokerage: Rs 0.03/share when price <= 20, else 0.15% of value.
# Sales tax: 15% on brokerage, both sides.
# Exchange/CDC/SECP: 1.5 bps per side (0.015%).
# Half-spread/impact: scenario inputs, per side.
SALES_TAX = 0.15
OTHER_BPS_SIDE = 1.5
PRICE_THRESHOLD = 20.0
CHEAP_FIXED_PER_SHARE = 0.03


def _valid(x):
    return x is not None and np.isfinite(x) and float(x) > 0


def independent_cost_rate(exec_price: float, shares: float, side: str, half_spread_bps: float, impact_bps: float = 0.0, costs_enabled: bool = True) -> float:
    """Independent one-way cost fraction of notional, from documented schedule."""
    if not costs_enabled:
        return 0.0
    px = float(exec_price)
    if not np.isfinite(px) or px <= 0:
        # Production cost_matrix maps an unpriced execution row to +inf so the
        # order cannot be executed; costs_enabled=False still maps to zero.
        return float("inf")
    # brokerage bps
    if px <= PRICE_THRESHOLD:
        brokerage_bps = (CHEAP_FIXED_PER_SHARE / px) * 1e4
    else:
        brokerage_bps = 0.0015 * 1e4  # 15 bps
    charge_bps_side = brokerage_bps * (1.0 + SALES_TAX) + OTHER_BPS_SIDE
    total_bps_side = charge_bps_side + float(half_spread_bps) + float(impact_bps)
    return total_bps_side / 1e4


# Independent copy of documented PSX execution limits (mirrored from engine constants/config).
# PSX equity circuit limits are +/-7.5% for most boards; engine uses 0.075.
# Staleness is measured in calendar rows; the engine's documented limit is 1.
LOCK_UP = 0.075
LOCK_DOWN = 0.075
STALE_GAP = 1


def run_reference_long_only(M, weights, half_spread_bps=0.0, impact_bps=0.0, costs_enabled=True, start=1):
    """Independent long-only reference for simulate_weighted_book(normalise=True).

    - cash + shares state
    - target weights at t-1 executed at open t
    - drifted actual holdings between rebalances
    - suspension: hold shares, mark at last valid close; no trade when open missing
    - reopening: when open becomes valid again, overnight move from last valid close to open is captured
    - costs applied on traded notional at raw open/exec price
    - gross/net tracked as separate books (gross ignores costs)
    - execution feasibility mirrors documented rules independently (lock limits / stale gap)
    """
    cal = M["calendar"]
    syms = list(M["symbols"])
    n = len(cal); m = len(syms)
    op = M["adj_open"].reindex(index=cal, columns=syms).to_numpy(float)
    cl = M["adj_close"].reindex(index=cal, columns=syms).to_numpy(float)
    raw_open = M["Raw Open"].reindex(index=cal, columns=syms).to_numpy(float) if "Raw Open" in M else op
    gap = M["Gap Sessions"].reindex(index=cal, columns=syms).to_numpy(float) if "Gap Sessions" in M else np.ones((n,m))
    W = weights.reindex(index=cal, columns=syms).fillna(0.0).to_numpy(float)

    def stepper(apply_costs: bool):
        cash = 1.0
        shares = np.zeros(m)
        last_valid_close = np.full(m, np.nan)
        # initialize last_valid_close from day 0
        for j in range(m):
            if _valid(cl[0, j]):
                last_valid_close[j] = cl[0, j]
        rows = []
        for i in range(1, n):
            prev_valid_close = last_valid_close.copy()
            o = op[i]; c = cl[i]; ro = raw_open[i]
            # opening valuation
            open_val = np.zeros(m)
            for j in range(m):
                if shares[j] != 0.0:
                    if _valid(o[j]):
                        open_val[j] = shares[j] * o[j]
                    elif _valid(prev_valid_close[j]):
                        open_val[j] = shares[j] * prev_valid_close[j]
                    else:
                        open_val[j] = 0.0
            nav_open = cash + float(open_val.sum())
            nav_prev = cash + sum(shares[j] * (prev_valid_close[j] if _valid(prev_valid_close[j]) else 0.0) for j in range(m))
            if nav_prev <= 0:
                nav_prev = 1.0

            # rebalance using weights from i-1, executed at open i
            tgt = np.array(W[i-1], dtype=float)
            tgt = np.where(np.isfinite(tgt) & (tgt > 0), tgt, 0.0)
            s = tgt.sum()
            if s > 0:
                tgt = tgt / s
            # independent execution feasibility (mirror production execution_status)
            # Lock ratio uses previous calendar-row close (may be NaN), not last valid mark.
            can_trade = np.zeros(m, dtype=bool)
            can_buy = np.zeros(m, dtype=bool)
            can_sell = np.zeros(m, dtype=bool)
            prev_cal_close = cl[i-1]
            for j in range(m):
                g = gap[i, j] if np.isfinite(gap[i, j]) else 99.0
                prev = prev_cal_close[j]
                valid = _valid(o[j]) and (g <= STALE_GAP)
                ratio = (o[j] / prev) if (valid and _valid(prev)) else np.nan
                buy_ok = bool(valid and np.isfinite(ratio) and ratio < (1.0 + LOCK_UP))
                sell_ok = bool(valid and np.isfinite(ratio) and ratio > (1.0 - LOCK_DOWN))
                can_buy[j] = buy_ok
                can_sell[j] = sell_ok
                can_trade[j] = bool(buy_ok and sell_ok)
            # Match production simulate_weighted_book(normalise=True)
            tradable = can_buy & can_sell
            locked = (shares != 0.0) & (~tradable)
            locked_val = float(np.where(locked, open_val, 0.0).sum())
            free_budget = max(0.0, nav_open - locked_val)
            tgt_free = np.where(tradable, tgt, 0.0)
            denom = float(tgt_free.sum())
            desired = np.where(locked, open_val, 0.0)
            if denom > 0:
                desired = desired + np.where(tradable, tgt_free * (free_budget / denom), 0.0)
            else:
                # no tradable target mass: keep locked, liquidate tradable to cash
                desired = np.where(locked, open_val, 0.0)
            # block disallowed directions (safety)
            for j in range(m):
                delta = desired[j] - open_val[j]
                if delta > 1e-12 and not can_buy[j]:
                    desired[j] = open_val[j]
                if delta < -1e-12 and not can_sell[j]:
                    desired[j] = open_val[j]
            # sells first
            turnover = 0.0
            trade_cost_total = 0.0
            for j in range(m):
                delta = desired[j] - open_val[j]
                if delta < -1e-12 and can_sell[j]:
                    sell_val = -delta
                    px = o[j]
                    sh_sell = sell_val / px
                    sh_sell = min(sh_sell, shares[j])
                    proceeds = sh_sell * px
                    fee = 0.0
                    if apply_costs and costs_enabled:
                        rate = independent_cost_rate(ro[j] if _valid(ro[j]) else px, sh_sell, 'sell', half_spread_bps, impact_bps, True)
                        fee = proceeds * rate
                    shares[j] -= sh_sell
                    cash += proceeds - fee
                    turnover += abs(proceeds)
                    trade_cost_total += fee
            # compute total buy cost budget and scale all buys together (same as production)
            buy_vals = []
            buy_fees = []
            for j in range(m):
                delta = desired[j] - open_val[j]
                if delta > 1e-12 and can_buy[j]:
                    buy_val = delta
                    px = o[j]
                    fee = buy_val * independent_cost_rate(ro[j] if _valid(ro[j]) else px, buy_val/px, 'buy', half_spread_bps, impact_bps, True) if (apply_costs and costs_enabled) else 0.0
                    buy_vals.append((j, buy_val, px, fee))
            total_buy_cost = sum(v[1] + v[3] for v in buy_vals)
            scale_b = 1.0
            # Production net path funds buy costs from cash and scales buys by
            # (cash / buy_cost) whenever buy_cost exceeds available cash.
            if apply_costs and costs_enabled and total_buy_cost > cash + 1e-12:
                scale_b = min(1.0, max(0.0, cash) / total_buy_cost)
            if not apply_costs and total_buy_cost > cash + 1e-12:
                scale_b = min(1.0, max(0.0, cash) / total_buy_cost)
            for j, buy_val, px, fee in buy_vals:
                sh_buy = (buy_val / px) * scale_b
                buy_val *= scale_b
                fee *= scale_b
                shares[j] += sh_buy
                cash -= (buy_val + fee)
                turnover += abs(buy_val)
                trade_cost_total += fee

            # close valuation / mark update
            close_val = 0.0
            for j in range(m):
                if _valid(c[j]):
                    last_valid_close[j] = c[j]
                if shares[j] != 0.0:
                    if _valid(c[j]):
                        mark = c[j]
                    elif _valid(o[j]):
                        mark = o[j]  # no close but open existed; unusual
                    elif _valid(last_valid_close[j]):
                        mark = last_valid_close[j]
                    elif _valid(prev_valid_close[j]):
                        mark = prev_valid_close[j]
                    else:
                        mark = 0.0
                    close_val += shares[j] * mark
            nav_close = cash + close_val
            ret = nav_close / nav_prev - 1.0 if nav_prev > 0 else 0.0
            rows.append({
                "date": cal[i], "gross": ret, "net": ret, "turnover": turnover / nav_open if nav_open > 0 else 0.0,
                "cost": trade_cost_total / nav_open if nav_open > 0 else 0.0, "nav": nav_close, "cash": cash,
            })
        return pd.DataFrame(rows).set_index("date") if rows else pd.DataFrame()

    g = stepper(False)
    ndf = stepper(True)
    if g.empty:
        return pd.DataFrame(columns=["gross","net","turnover","cost","nav"])
    out = pd.DataFrame(index=g.index)
    out["gross"] = g["gross"]
    out["net"] = ndf["gross"]  # net book return is its gross (includes cost effects)
    out["turnover"] = ndf["turnover"]
    out["cost"] = ndf["cost"]
    out["nav_gross"] = g["nav"]
    out["nav_net"] = ndf["nav"]
    out["cash_net"] = ndf["cash"]
    return out


# ---------------------------------------------------------------------------
# Independent share+cash reference for the fixed-mode Backtester
# ---------------------------------------------------------------------------
BPS = 1.0e-4


def _matrix(M, name, default=np.nan):
    idx, cols = M["calendar"], M["symbols"]
    if name in M:
        return M[name].reindex(index=idx, columns=cols).to_numpy(float)
    return np.full((len(idx), len(cols)), float(default))


def _bool_matrix(M, name):
    idx, cols = M["calendar"], M["symbols"]
    if name not in M:
        return np.zeros((len(idx), len(cols)), dtype=bool)
    return M[name].reindex(index=idx, columns=cols).fillna(False).to_numpy(dtype=bool)


def independent_execution_flags(M, i):
    """Independently reproduce the documented open-of-day feasibility rules."""
    op = _matrix(M, "adj_open")[i]
    pc = _matrix(M, "adj_close")[i - 1]
    gap = _matrix(M, "Gap Sessions")[i]
    gap = np.where(np.isfinite(gap), gap, 99.0)
    valid = np.isfinite(op) & (op > 0.0) & (gap <= STALE_GAP)
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = op / pc
    buy = valid & np.isfinite(ratio) & (ratio < (1.0 + LOCK_UP))
    sell = valid & np.isfinite(ratio) & (ratio > (1.0 - LOCK_DOWN))
    return buy, sell


def independent_tax_step(pnl: float, year: int, state: dict) -> float:
    """Annual net-gain CGT with loss set-off, order-independent within a year."""
    year, pnl = int(year), float(pnl)
    if state.get("year") is None:
        state.update({"year": year, "net": 0.0, "paid": 0.0})
    if year != state["year"]:
        settle = float(state["rate"]) * max(0.0, float(state["net"])) - float(state["paid"])
        state.update({"year": year, "net": pnl, "paid": 0.0})
        due = float(state["rate"]) * max(0.0, pnl)
        state["paid"] = due
        return float(settle + due)
    state["net"] = float(state["net"]) + pnl
    due_total = float(state["rate"]) * max(0.0, float(state["net"]))
    due = due_total - float(state["paid"])
    state["paid"] += due
    return float(due)


def _freq(s):
    return {"daily": 1, "weekly": 5, "biweekly": 10, "monthly": 21}.get(str(s).lower(), 5)


def run_reference_strategy(M, cfg, *, start_ts=None, full_calendar=None):
    """Independent share+cash reference for Backtester.run().

    Supports fixed and continuous modes used by frozen V3/V4 candidates.
    cfg is a plain dict of exogenous configuration values. The reference
    derives eligibility, ranking, orders, fills, costs, CGT and daily MTM with
    explicit loops; it does not import or call any production function.

    start_ts selects the evaluation window (same as Backtester.start). Matrices
    are reindexed to the local calendar so signal timing uses the same local
    indices/delay boundary as production.
    """
    mode = str(cfg.get("mode", "continuous")).lower()
    full_cal = pd.DatetimeIndex(M["calendar"])
    cal = full_cal
    if start_ts is not None:
        start_ts = pd.Timestamp(start_ts)
        cal = full_cal[full_cal >= start_ts]
    Mlocal = {"calendar": cal, "symbols": M["symbols"]}
    for k, v in M.items():
        if k in ("calendar", "symbols"):
            continue
        if isinstance(v, pd.DataFrame):
            try:
                Mlocal[k] = v.reindex(index=cal)
            except Exception:
                Mlocal[k] = v
        elif isinstance(v, pd.Series):
            try:
                Mlocal[k] = v.reindex(cal)
            except Exception:
                Mlocal[k] = v
        else:
            Mlocal[k] = v
    M = Mlocal
    syms = M["symbols"]
    nT, nS = len(cal), len(syms)
    delay = max(1, int(cfg.get("execution_delay", 1)))
    entry_n = int(cfg["entry_n"])
    hold = int(cfg.get("holding_period") or 0)
    rollover = str(cfg.get("rollover_mode", "replacement")).lower()
    costs_enabled = bool(cfg.get("costs_enabled", True))
    half_spread = float(cfg.get("half_spread_bps", 10.0))
    impact = float(cfg.get("impact_bps", 0.0))
    max_adv = float(cfg.get("max_adv_participation", 0.02))
    weighting = str(cfg.get("weighting", "equal"))
    max_weight = float(cfg.get("max_weight", 1.0))
    score_col = cfg.get("score_col", "score")
    allow_substitution = bool(cfg.get("allow_substitution", False))
    exit_rank = int(cfg.get("exit_rank", entry_n))
    buffer_days = int(cfg.get("buffer_days", 1))
    min_hold = int(cfg.get("min_hold", 0))
    max_hold_days = int(cfg.get("max_hold", 999))
    trend_exit = float(cfg.get("trend_exit", -1.0))
    partial_rebalance = float(cfg.get("partial_rebalance", 1.0))
    freq = _freq(cfg.get("rebalance", "weekly"))

    O = _matrix(M, "adj_open")
    C = _matrix(M, "close_ffill")
    ADJ_C = _matrix(M, "adj_close")
    RAW_O = _matrix(M, "Raw Open")
    RAW_C = _matrix(M, "Raw Close")
    ADV = _matrix(M, "adv20_rs_m")
    VOL = _matrix(M, "vol_20")
    GP = np.where(np.isfinite(_matrix(M, "Gap Sessions")),
                  _matrix(M, "Gap Sessions"), 99.0)
    SCORE = _matrix(M, score_col)

    eligible = _bool_matrix(M, "eligible")
    extreme = _bool_matrix(M, "extreme_move")
    bar_no = _matrix(M, "bar_no", 0.0)
    volume = _matrix(M, "Volume", 0.0)
    sel = (eligible & ~extreme & (bar_no >= float(cfg.get("min_bars", 0))) &
           (RAW_C >= float(cfg.get("price_floor", 0.0))) &
           (ADV >= float(cfg.get("min_adv_m", 0.0))) & (volume > 0.0) &
           (GP <= STALE_GAP) & np.isfinite(ADJ_C))

    score_df = pd.DataFrame(SCORE, index=cal, columns=syms)
    sel_df = pd.DataFrame(sel, index=cal, columns=syms)
    rank = score_df.where(sel_df).rank(axis=1, ascending=False, method="first").to_numpy()

    cm = np.empty_like(O)
    for i in range(nT):
        for j in range(nS):
            px = RAW_O[i, j] if _valid(RAW_O[i, j]) else O[i, j]
            cm[i, j] = independent_cost_rate(px, 1.0, "buy", half_spread, impact, costs_enabled)

    tax_state = {"year": int(cal[0].year), "net": 0.0, "paid": 0.0,
                 "rate": float(cfg.get("cgt_rate", 0.0))}
    cash, holdings, prev_nav = 1.0, {}, 1.0
    equity_rows, trade_rows, reject_rows, pos_rows = [], [], [], []
    after_tax_equity = 1.0
    bad = {}

    for i in range(1, nT):
        ip = i - delay
        if ip < 0:
            continue
        dt, sig_dt = cal[i], cal[ip]
        nav_prev = float(prev_nav)

        intended_exit = []
        if mode == "fixed":
            if hold > 0 and (i % hold == 0):
                for j, p in holdings.items():
                    if i - p["i"] >= hold:
                        intended_exit.append((j, "horizon"))
        else:
            for j, p in holdings.items():
                held = i - p["i"]
                r = rank[ip, j]
                if not (np.isfinite(r) and r <= exit_rank):
                    bad[j] = bad.get(j, 0) + 1
                else:
                    bad[j] = 0
                buffered = bad.get(j, 0) >= buffer_days
                sc = SCORE[ip, j]
                trend = np.isfinite(sc) and sc < trend_exit
                if held >= max_hold_days or trend or (buffered and held >= min_hold):
                    why = "max_hold" if held >= max_hold_days else "trend" if trend else "rank"
                    intended_exit.append((j, why))

        intended_entry = []
        review = (i % hold == 0) if mode == "fixed" else (i % freq == 0)
        if review and (mode == "fixed" or True):
            if mode == "fixed":
                exit_set = {j for j, _ in intended_exit}
                cand = np.flatnonzero(sel[ip] & np.isfinite(SCORE[ip]))
                if cand.size:
                    cand = cand[np.argsort(-SCORE[ip, cand], kind="stable")]
                    cand = cand[np.isfinite(rank[ip, cand]) & (rank[ip, cand] <= entry_n)]
                target = [int(j) for j in cand[:entry_n]]
                target_set = set(target)
                if rollover == "netted":
                    intended_exit = [(j, why) for j, why in intended_exit if j not in target_set]
                    exit_reasons = {j for j, _ in intended_exit}
                    for j in list(holdings.keys()):
                        if j not in target_set and j not in exit_reasons:
                            intended_exit.append((j, "rebalance"))
                    intended_entry = [j for j in target if j not in holdings]
                elif rollover == "replacement":
                    intended_entry = [j for j in target if j not in holdings or j in exit_set]
                else:  # legacy fixed-cohort semantics
                    intended_entry = [j for j in target if j not in holdings]
                after_exits = len(holdings) - len(intended_exit)
                slots = max(0, entry_n - after_exits)
                filtered = []
                for j in intended_entry:
                    if j in holdings and j not in exit_set:
                        continue
                    filtered.append(j)
                intended_entry = filtered[:slots]
            else:
                after_exits = len(holdings) - len(intended_exit)
                slots = entry_n - after_exits
                if slots > 0:
                    held_keys = np.array(list(holdings.keys()), dtype=int)
                    mask = sel[ip] & np.isfinite(SCORE[ip])
                    if held_keys.size:
                        mask[held_keys] = False
                    cand = np.flatnonzero(mask)
                    if cand.size:
                        cand = cand[np.argsort(-SCORE[ip, cand], kind="stable")]
                        cand = cand[np.isfinite(rank[ip, cand]) & (rank[ip, cand] <= entry_n)]
                        n_new = min(slots, cand.size)
                        if partial_rebalance < 1.0:
                            cap = max(1, int(np.ceil(entry_n * partial_rebalance)))
                            n_new = min(n_new, cap)
                        intended_entry = [int(j) for j in cand[:n_new]]

        buy_ok, sell_ok = independent_execution_flags(M, i)
        turn_day = 0.0
        cost_day = 0.0
        tax_day = 0.0

        for j, why in intended_exit:
            if j not in holdings:
                continue
            if not sell_ok[j]:
                reject_rows.append({"date": dt, "signal_date": sig_dt, "symbol": syms[j],
                                    "side": "EXIT", "reason": "locked_or_stale", "price": O[i, j]})
                continue
            p = holdings.pop(j)
            bad.pop(j, None)
            cst = float(cm[i, j])
            notional = p["shares"] * O[i, j]
            proceeds = notional * (1.0 - cst)
            basis = p["shares"] * p["entry_px"] * (1.0 + p["entry_cost"])
            pnl = proceeds - basis
            tax = independent_tax_step(pnl, dt.year, tax_state)
            cash += proceeds
            tax_day += tax
            turn_day += notional / max(nav_prev, 1e-12)
            cost_day += notional * cst / max(nav_prev, 1e-12)
            trade_rows.append({
                "entry_date": p["date"], "exit_date": dt, "signal_date": sig_dt,
                "symbol": syms[j], "reason": why, "days_held": i - p["i"],
                "shares": p["shares"], "entry_px": p["entry_px"], "exit_px": O[i, j],
                "entry_notional": p["shares"] * p["entry_px"], "exit_notional": notional,
                "entry_cost": p["shares"] * p["entry_px"] * p["entry_cost"],
                "exit_cost": notional * cst, "entry_cost_bps": p["entry_cost"] / BPS,
                "exit_cost_bps": cst / BPS, "pnl_before_tax": pnl, "tax": tax,
                "pnl_after_tax": pnl - tax,
            })

        if intended_entry:
            if weighting == "invvol":
                vols = []
                for j in intended_entry:
                    v = VOL[ip, j]
                    if not (np.isfinite(v) and v > 0):
                        # fallback to nanmedian over intended entries
                        vv = [VOL[ip, k] for k in intended_entry if np.isfinite(VOL[ip, k]) and VOL[ip, k] > 0]
                        v = float(np.nanmedian(vv)) if vv else 1.0
                    vols.append(v)
                v = np.array(vols, dtype=float)
                iv = 1.0 / np.where(np.isfinite(v) & (v > 0), v, 1.0)
                w = np.clip(iv / iv.sum(), 0.0, max_weight)
                w = w / w.sum()
            else:
                w = np.full(len(intended_entry), 1.0 / entry_n)
            for j, ww in zip(intended_entry, w):
                if j in holdings:
                    continue
                if not buy_ok[j]:
                    if not allow_substitution:
                        reject_rows.append({"date": dt, "signal_date": sig_dt,
                                            "symbol": syms[j], "side": "ENTRY",
                                            "reason": "locked_or_stale", "price": O[i, j]})
                    continue
                cst = float(cm[i, j])
                budget = min(float(ww) * nav_prev, max(cash, 0.0))
                liq_cap = max_adv * (ADV[ip, j] * 1.0e6)
                if np.isfinite(liq_cap):
                    budget = min(budget, max(liq_cap, 0.0))
                if budget <= 0:
                    reject_rows.append({"date": dt, "signal_date": sig_dt,
                                        "symbol": syms[j], "side": "ENTRY",
                                        "reason": "no_cash_or_liquidity", "price": O[i, j]})
                    continue
                qty = budget / (O[i, j] * (1.0 + cst))
                spend = qty * O[i, j] * (1.0 + cst)
                if spend > cash * (1.0 + 1e-9):
                    qty *= cash / spend
                    spend = cash
                    reject_rows.append({"date": dt, "signal_date": sig_dt,
                                        "symbol": syms[j], "side": "ENTRY",
                                        "reason": "partial_fill", "price": O[i, j]})
                cash -= spend
                holdings[j] = {"shares": qty, "entry_px": O[i, j], "entry_cost": cst,
                               "date": dt, "i": i}
                turn_day += qty * O[i, j] / max(nav_prev, 1e-12)
                cost_day += qty * O[i, j] * cst / max(nav_prev, 1e-12)

        mv = 0.0
        stale_count = 0
        day_pos = []
        for j, p in holdings.items():
            raw_close = ADJ_C[i, j]
            is_stale = (not np.isfinite(raw_close)) or (GP[i, j] > STALE_GAP)
            if is_stale:
                stale_count += 1
            mark = C[i, j] if np.isfinite(C[i, j]) else p["entry_px"]
            val = p["shares"] * mark
            mv += val
            day_pos.append({"date": dt, "symbol": syms[j], "shares": p["shares"],
                            "market_value": val, "entry_date": p["date"]})
        nav = cash + mv
        for rec in day_pos:
            rec["weight"] = rec["market_value"] / nav if nav > 0 else 0.0
            pos_rows.append(rec)
        ret = nav / nav_prev - 1.0 if nav_prev > 0 else 0.0
        after_tax_ret = ret - tax_day / nav_prev
        after_tax_equity *= (1.0 + after_tax_ret)
        equity_rows.append({
            "date": dt, "equity": nav, "ret": ret, "cash": cash,
            "n_positions": len(holdings), "exposure": mv / nav if nav > 0 else np.nan,
            "stale_positions": stale_count, "turnover": turn_day, "cost": cost_day,
            "tax": tax_day, "after_tax_ret": after_tax_ret,
            "after_tax_equity": after_tax_equity,
            "turnover_cum": turn_day if not equity_rows else equity_rows[-1]["turnover_cum"] + turn_day,
        })
        prev_nav = nav

    eq = pd.DataFrame(equity_rows).set_index("date") if equity_rows else pd.DataFrame()
    tr = pd.DataFrame(trade_rows)
    rej = pd.DataFrame(reject_rows)
    pos = pd.DataFrame(pos_rows)
    years = max((cal[-1] - cal[0]).days / 365.25, 1e-9) if nT else 1.0
    open_notional = sum(p["shares"] * (C[-1, j] if np.isfinite(C[-1, j]) else p["entry_px"])
                        for j, p in holdings.items())
    open_cost = sum(p["shares"] * (C[-1, j] if np.isfinite(C[-1, j]) else p["entry_px"]) * p["entry_cost"]
                    for j, p in holdings.items())
    summary = {
        "n_trades": int(len(tr)), "n_rejected": int(len(rej)),
        "turnover_one_way_cum": float(eq["turnover"].sum()) if len(eq) else 0.0,
        "cost_total": float(eq["cost"].sum()) if len(eq) else 0.0,
        "tax_total": float(eq["tax"].sum()) if len(eq) else 0.0,
        "avg_positions": float(eq["n_positions"].mean()) if len(eq) else 0.0,
        "max_positions_used": int(eq["n_positions"].max()) if len(eq) else 0,
        "avg_exposure": float(eq["exposure"].mean()) if len(eq) else 0.0,
        "open_positions": len(holdings),
        "unrealised_exit_turnover": float(open_notional / max(eq["equity"].iloc[-1], 1e-12)) if len(eq) else 0.0,
        "unrealised_exit_cost": float(open_cost),
    }
    return {"equity": eq, "trades": tr, "rejected": rej,
            "positions": pos, "summary": summary}
