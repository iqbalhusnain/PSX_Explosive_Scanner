"""Reproducible Phase 1 audit of V2.

Reads V2 artefacts (never writes to V2), recomputes every disputed number, and
emits ``results/audit_results.json`` plus the human-readable ``V2_AUDIT.md``.

Run:
    python -X utf8 audit_v2.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

import v3lib as L

HERE = L.HERE
V2 = L.V2_DIR
RES = L.RESULTS
AUDIT_JSON = RES / "audit_results.json"


def load_book(cfg_name: str = "portfolio.json") -> dict:
    return L.read_json(V2 / "configs" / cfg_name)


def v2_donch_book(u: pd.DataFrame, h: int, n: int) -> pd.DataFrame:
    """Rebuild the V2 donch book on eligible rows (long only, next-open entry)."""
    d = u.dropna(subset=["donch_pos_252", f"fwd_ret_{h}"]).copy()
    d = d[~d["entry_unbuyable"].astype(bool)]
    d = d.assign(_rk=d.groupby("date")["donch_pos_252"].rank(
        ascending=False, method="first"))
    bk = d[d["_rk"] <= n].copy()
    bk["cost_bps"] = [L.round_trip_cost_bps(x) for x in bk["Raw Close"]]
    return bk


def cohort_frame(u: pd.DataFrame, h: int, n: int) -> pd.DataFrame:
    """Cohort-end net/excess/benchmark frame, matching V2 analysis.cohort_sim."""
    d = v2_donch_book(u, h, n)
    if d.empty:
        return pd.DataFrame()
    dates = np.array(sorted(d["date"].unique()))
    rebal = set(dates[::h])
    d = d[d["date"].isin(rebal)]
    rows = []
    costs = {}
    for dt, g in d.groupby("date", sort=True):
        g = g.sort_values("donch_pos_252", ascending=False).head(n)
        if len(g) < 5:
            continue
        w = np.full(len(g), 1.0 / len(g))
        gross = float((g[f"fwd_ret_{h}"].to_numpy() * w).sum())
        cst = float((g["cost_bps"].to_numpy() / 100.0 * w).sum())
        allu = u[(u["date"] == dt)].dropna(subset=[f"fwd_ret_{h}"])
        uni_ew = float(allu[f"fwd_ret_{h}"].mean())
        aw = allu["adv20_rs_m"].clip(lower=1e-9)
        uni_aw = float((allu[f"fwd_ret_{h}"] * aw).sum() / aw.sum())
        rows.append({"date": dt, "n": len(g), "gross_pct": gross,
                     "cost_pct": cst, "net_pct": gross - cst,
                     "uni_pct": uni_ew, "uni_advw_pct": uni_aw,
                     "excess_pct": gross - cst - uni_ew,
                     "excess_advw_pct": gross - cst - uni_aw})
        costs[pd.Timestamp(dt)] = dict(zip(g["symbol"], g["cost_bps"] / 200.0))
    out = pd.DataFrame(rows)
    return out, costs


def daily_mtm(u_all: pd.DataFrame, cohort_dates: pd.Series, h: int, n: int,
              entry_costs: dict) -> pd.Series:
    """Daily mark-to-market of a sequence of non-overlapping h-session books.

    Entry is the open of formation_date+1; exit is the close of formation_date+h.
    Half the round-trip cost is charged on entry and half on exit.  Halted names
    are retained (V2 convention) because removing them ex-post conditions on
    survival.
    """
    calendar = pd.DatetimeIndex(sorted(pd.to_datetime(u_all["date"].unique())))
    pos = {d: i for i, d in enumerate(calendar)}
    close = u_all.pivot(index="date", columns="symbol", values="adj_close").reindex(calendar).ffill()
    openp = u_all.pivot(index="date", columns="symbol", values="adj_open").reindex(calendar)
    rets = []
    for dt in cohort_dates:
        dt = pd.Timestamp(dt)
        i = pos.get(dt)
        if i is None or i + h >= len(calendar):
            continue
        c = entry_costs.get(dt, {})
        syms = [s for s in c if np.isfinite(openp.iloc[i + 1].get(s, np.nan))]
        if not syms:
            continue
        for k in range(i + 1, i + h + 1):
            vals = []
            for s in syms:
                cl = close.iloc[k].get(s, np.nan)
                if not np.isfinite(cl):
                    vals.append(0.0)
                    continue
                if k == i + 1:
                    o = openp.iloc[k].get(s, np.nan)
                    r = cl / o - 1.0 if np.isfinite(o) and o > 0 else 0.0
                    r -= c[s] / 100.0
                else:
                    prev = close.iloc[k - 1].get(s, np.nan)
                    r = cl / prev - 1.0 if np.isfinite(prev) and prev > 0 else 0.0
                    if k == i + h:
                        r -= c[s] / 100.0
                vals.append(r)
            rets.append({"date": calendar[k], "ret": float(np.mean(vals)) if vals else 0.0})
    return pd.DataFrame(rets).groupby("date")["ret"].sum() if rets else pd.Series(dtype=float)


def cgt_after_tax(returns: pd.Series, rate: float = L.CGT_RATE) -> dict:
    """Annual CGT with realised-loss set-off; tax allocated pro-rata to winners."""
    s = pd.Series(returns, dtype=float).dropna()
    if s.empty:
        return {}
    tax = pd.Series(0.0, index=s.index)
    for year, g in s.groupby(s.index.year):
        gains = float(g[g > 0].sum())
        losses = float(g[g < 0].sum())
        due = rate * max(0.0, gains + losses)
        if gains > 0:
            tax.loc[g.index] = np.where(g.values > 0, due * g.values / gains, 0.0)
    after = s - tax
    naive = s.where(s <= 0, s * (1.0 - rate))
    def compounding(x):
        return float((np.prod(1.0 + x) - 1.0) * 100.0)
    return {
        "pre_tax_total_pct": compounding(s),
        "after_tax_total_pct": compounding(after),
        "naive_winner_haircut_total_pct": compounding(naive),
        "total_tax_pct_points": compounding(s) - compounding(after),
        "tax_by_year": {int(y): float(tax[s.index.year == y].sum() * 100.0)
                        for y in sorted(s.index.year.unique())},
    }


def main() -> int:
    print("V2 audit: loading research panel ...")
    raw = L.load_research(columns=L.BASE_COLUMNS + [
        "fwd_ret_60", "fwd_ret_20", "fwd_ret_5", "fwd_ret_1",
        "donch_pos_252", "dist_hi_252", "dist_lo_252", "mom_252"])
    raw = raw.sort_values(["symbol", "date"]).reset_index(drop=True)
    u = L.eligible(raw, drop_unbuyable=True)
    full_cost, full_cost_map = cohort_frame(u, 60, 10)
    full20, full20_cost_map = cohort_frame(u, 60, 20)
    pf = L.read_csv(V2 / "port_results.csv")
    wf_sel = L.read_csv(V2 / "wf_selection.csv")
    wf_cells = L.read_csv(V2 / "wf_cells.csv")
    wf_eq = L.read_csv(V2 / "wf_equity.csv", parse_dates=["date"])
    summary = L.read_json(V2 / "wf_summary.json")

    audit: dict = {}

    # -- 1. 23 vs 20 cohorts -------------------------------------------------
    counts = {}
    for b, g in wf_eq.groupby("block"):
        n_days = int(wf_cells[(wf_cells.block == b) &
                              (wf_cells.strategy == "donch") &
                              (wf_cells.horizon == 60) &
                              (wf_cells["size"] == 10) &
                              (wf_cells.side == 1)]["test_days"].iloc[0])
        counts[int(b)] = {"test_days": n_days, "floor": n_days // 60,
                          "ceil": int(np.ceil(n_days / 60)),
                          "equity_rows": int(len(g)),
                          "first": str(g["date"].min().date()),
                          "last": str(g["date"].max().date())}
    correction_dates = [str(wf_eq[wf_eq.block == b]["date"].max().date())
                        for b in (2, 4, 5)]
    eq20 = wf_eq[~wf_eq["date"].isin(pd.to_datetime(correction_dates))].copy()
    def cohort_metrics(d):
        net = d["net_pct"].to_numpy() / 100.0
        eq = np.cumprod(1.0 + net)
        yrs = (d["date"].max() - d["date"].min()).days / 365.25
        ex = d["excess_advw_pct"].to_numpy() / 100.0
        return {
            "cohorts": int(len(d)),
            "total_pct": float((eq[-1] - 1.0) * 100.0),
            "ann_pct_calendar_span": float((eq[-1] ** (1.0 / yrs) - 1.0) * 100.0),
            "ann_pct_exposure_years": float((eq[-1] ** (1.0 / (len(d) * 60 / 252)) - 1.0) * 100.0),
            "max_dd_pct": float((eq / np.maximum.accumulate(eq) - 1.0).min() * 100.0),
            "mean_net_bps": float(d["net_pct"].mean() * 100.0),
            "mean_excess_advw_bps": float(d["excess_advw_pct"].mean() * 100.0),
            "excess_t_lags0": L.hac_t(ex, 0),
            "excess_t_lags1": L.hac_t(ex, 1),
            "excess_t_lags5": L.hac_t(ex, 5),
            "excess_t_lags60": L.hac_t(ex, 60),
        }
    audit["cohort_count"] = {
        "published": summary["oos_cohorts"],
        "selection_folds_sum": int(wf_sel["test_cohorts"].sum()),
        "block_reconciliation": counts,
        "dropped_partial_cohort_dates": correction_dates,
        "published_equity_metrics": cohort_metrics(wf_eq),
        "floor_corrected_metrics": cohort_metrics(eq20),
        "explanation": ("wf_equity uses per.iloc[::h] (ceil); wf_selection uses "
                        "len(series)//h (floor). The 23 rows are the actual "
                        "non-overlapping books; the 20 is an undercount in the "
                        "selection metadata, not a different portfolio."),
    }

    # -- 2. CAGR and CASH ----------------------------------------------------
    oos_start = pd.Timestamp(wf_sel["test_start"].min())
    oos_end = pd.Timestamp(wf_sel["test_end"].max())
    full_span_years = (oos_end - oos_start).days / 365.25
    final_eq = 1.0 + summary["oos_total_pct"] / 100.0
    traded_span_years = (wf_eq["date"].max() - wf_eq["date"].min()).days / 365.25
    audit["cagr_cash"] = {
        "published_ann_pct": summary["oos_ann_pct"],
        "published_span_years": traded_span_years,
        "full_oos_span_start": str(oos_start.date()),
        "full_oos_span_end": str(oos_end.date()),
        "full_oos_span_years": float(full_span_years),
        "ann_over_full_span_pct": float((final_eq ** (1.0 / full_span_years) - 1.0) * 100.0),
        "exposure_years": 23 * 60 / 252.0,
        "ann_over_exposure_years_pct": float((final_eq ** (1.0 / (23 * 60 / 252.0)) - 1.0) * 100.0),
        "cash_folds": int((~wf_sel.chosen).sum()),
        "note": ("CASH folds contribute zero rows to wf_equity, so the published "
                 "37.5% CAGR annualises only the traded sub-period. A constantly "
                 "invested investor over the full 2018-2026 OOS window would have "
                 "earned the much lower full-span CAGR shown above."),
    }

    # -- 3. turnover / cost double counting --------------------------------
    rt = L.round_trip_cost_bps(100.0)
    drag_rows = []
    for h in (1, 5, 20, 60):
        per_year = 252.0 / h
        realized = pf[(pf.strategy == "donch") & (pf.fold == "full") &
                      (pf.horizon == h)]
        c = float(realized["cost_bps"].mean()) if len(realized) else np.nan
        drag_rows.append({
            "h": h, "cohorts_per_year": per_year,
            "v2_turnover_per_year": 2.0 * per_year,
            "v2_reported_drag_pct": rt * (2.0 * per_year) / 100.0,
            "actual_roundtrip_drag_pct": c * per_year / 100.0,
            "one_way_cost_bps": L.one_way_cost_bps(100.0),
            "one_way_drag_pct": L.one_way_cost_bps(100.0) * (2.0 * per_year) / 100.0,
        })
    audit["turnover_cost"] = {
        "round_trip_bps_at_plateau": rt,
        "one_way_bps_at_plateau": L.one_way_cost_bps(100.0),
        "rows": drag_rows,
        "verdict": ("V2 pairs a two-way round-trip cost with 'turnover = 2 x "
                    "rebalances/year' (one-way legs), doubling the reported "
                    "annual drag. P&L itself is correct because cohort_sim "
                    "charges one full round trip per cohort."),
    }

    # -- 4. daily MTM vs cohort-end drawdown --------------------------------
    mtm_rows = []
    for label, cdf, cmap, n in [
        ("OOS_donch_h60_n10", wf_eq, None, 10),
        ("full_donch_h60_n10", full_cost, full_cost_map, 10),
        ("full_donch_h60_n20", full20, full20_cost_map, 20),
    ]:
        # rebuild cost map for OOS rows using formation-date top-n names
        if cmap is None:
            cmap = {}
            for dt in cdf["date"]:
                day = u[u["date"] == pd.Timestamp(dt)].dropna(
                    subset=["donch_pos_252"]).sort_values(
                        "donch_pos_252", ascending=False)
                day = day[~day.entry_unbuyable.astype(bool)].head(n)
                cmap[pd.Timestamp(dt)] = dict(zip(
                    day["symbol"], [L.round_trip_cost_bps(p) / 200.0
                                    for p in day["Raw Close"]]))
        mtm = daily_mtm(raw, cdf["date"], 60, n, cmap)
        ce = np.cumprod(1.0 + cdf["net_pct"].to_numpy() / 100.0)
        mtm_eq = (1.0 + mtm).cumprod() if not mtm.empty else pd.Series(dtype=float)
        mtm_rows.append({
            "book": label,
            "cohort_end_max_dd_pct": float((ce / np.maximum.accumulate(ce) - 1.0).min() * 100.0),
            "daily_mtm_max_dd_pct": float((mtm_eq / mtm_eq.cummax() - 1.0).min() * 100.0)
            if not mtm_eq.empty else np.nan,
            "daily_observations": int(len(mtm)),
        })
    audit["drawdown"] = {
        "rows": mtm_rows,
        "note": ("V2 reports cohort-end drawdown only. A 60-session hold can "
                 "suffer a deeper intra-cohort daily mark-to-market drawdown; "
                 "the reconstructed daily series is the conservative risk number."),
    }

    # -- 5. benchmark alignment ---------------------------------------------
    bsum = L.read_json(V2 / "benchmark_summary.json")
    d10 = pf[(pf.strategy == "donch") & (pf.fold == "full") &
             (pf.horizon == 60) & (pf.top_n == 10)].iloc[0]
    d20 = pf[(pf.strategy == "donch") & (pf.fold == "full") &
             (pf.horizon == 60) & (pf.top_n == 20)].iloc[0]
    cohort_aw_curve = np.cumprod(1.0 + full20["uni_advw_pct"].to_numpy() / 100.0)
    strat_curve = np.cumprod(1.0 + full20["net_pct"].to_numpy() / 100.0)
    audit["benchmark"] = {
        "benchmark_summary": bsum,
        "cohort_matched_advw_total_pct": float((cohort_aw_curve[-1] - 1.0) * 100.0),
        "cohort_matched_strategy_n20_total_pct": float((strat_curve[-1] - 1.0) * 100.0),
        "geometric_excess_total_pct": float((strat_curve[-1] / cohort_aw_curve[-1] - 1.0) * 100.0),
        "arithmetic_excess_advw_bps_n20": float(d20["excess_advw_bps"]),
        "strategy_n10_ann_pct": float(d10["ann_return_pct"]),
        "strategy_n20_ann_pct": float(d20["ann_return_pct"]),
        "note": ("Cohort excess is net strategy minus a gross, cost-free "
                 "universe over the identical 60-session window; that is "
                 "conservative for a long-only claim. The daily benchmark_equity "
                 "curve is rebalanced daily and annualised over 2,684 sessions, "
                 "so it is not directly comparable with a 44-cohort curve. "
                 "Arithmetic cohort excess and compounded geometric excess differ."),
    }

    # -- 6. price locks / execution -----------------------------------------
    gap = L.read_csv(V2 / "gap_sensitivity.csv")
    locked = int(raw[raw.eligible & raw.entry_unbuyable.astype(bool)].shape[0])
    eligible_rows = int(raw[raw.eligible].shape[0])
    audit["execution"] = {
        "eligible_rows": eligible_rows,
        "locked_rows": locked,
        "locked_share": locked / eligible_rows,
        "rule": "entry blocked when next adj_open >= 1.075 x adj_close or <= 0",
        "gap_sensitivity": gap.to_dict(orient="records") if not gap.empty else [],
        "unmodelled": ["partial fills", "limit-down exits", "halted-day exits",
                       "market impact", "corporate-action cash dividends"],
        "note": ("V2 excludes locked names from books and the benchmark on the "
                 "same date, but retains suspended names inside forward windows "
                 "and assumes full fills at the next open. Gap sensitivity shows "
                 "the retained windows cost ~3-7% of h=60 P&L."),
    }

    # -- 7. CGT --------------------------------------------------------------
    oos_cgt = cgt_after_tax(wf_eq.set_index("date")["net_pct"] / 100.0)
    full20_cgt = cgt_after_tax(full20.set_index("date")["net_pct"] / 100.0)
    audit["cgt"] = {
        "oos_23_cohorts": oos_cgt,
        "full_donch_n20": full20_cgt,
        "v1_cgt_mode_branches": "identical in costs.py lines 74-78; loss set-off is not implemented",
        "note": ("V2's reported haircut taxes winners at 15% with no set-off. "
                 "A proper annual loss set-off is materially smaller because "
                 "losing cohorts offset gains."),
    }

    # -- 8. survivorship -----------------------------------------------------
    first = raw.groupby("symbol")["date"].min()
    last = raw.groupby("symbol")["date"].max()
    surv_rows = []
    for name, defn in [("all", "all"), ("no_2026_listings", "no_2026_listings"),
                       ("continuous", "continuous"), ("pre2015_listed", "pre2015_listed")]:
        uu = L.eligible(raw, universe=defn, drop_unbuyable=True)
        cc = cohort_frame(uu, 60, 10)[0] if not uu.empty else pd.DataFrame()
        if cc.empty:
            continue
        net = cc["net_pct"].to_numpy() / 100.0
        ex = cc["excess_advw_pct"].to_numpy() / 100.0
        surv_rows.append({
            "universe": name, "symbols": int(uu.symbol.nunique()),
            "rows": int(len(uu)),
            "net_bps": float(cc["net_pct"].mean() * 100.0),
            "excess_advw_bps": float(cc["excess_advw_pct"].mean() * 100.0),
            "excess_t": L.hac_t(ex, 0),
        })
    audit["survivorship"] = {
        "symbols": int(raw.symbol.nunique()),
        "dead_before_2026": int((last < pd.Timestamp("2026-01-01")).sum()),
        "first_bar_2026": int((first >= pd.Timestamp("2026-01-01")).sum()),
        "first_bar_after_2015H1": int((first > pd.Timestamp("2015-06-30")).sum()),
        "universe_sensitivity": surv_rows,
        "note": ("The store is a current-symbol snapshot. Dead names are almost "
                 "absent, so absolute returns are upward biased. Excess over a "
                 "same-panel benchmark is less biased but not immune because "
                 "the ranking universe also omits delisted losers."),
    }

    # -- 9. top10 vs top20 ---------------------------------------------------
    audit["top10_vs_top20"] = {
        "full_sample": {
            "n10": {c: float(d10[c]) for c in ["net_bps", "excess_advw_bps",
                                              "excess_advw_t", "sharpe",
                                              "max_dd_pct", "ann_return_pct"]},
            "n20": {c: float(d20[c]) for c in ["net_bps", "excess_advw_bps",
                                              "excess_advw_t", "sharpe",
                                              "max_dd_pct", "ann_return_pct"]},
        },
        "walk_forward_train_test": wf_cells[
            (wf_cells.strategy == "donch") & (wf_cells.horizon == 60) &
            (wf_cells.side == 1) & (wf_cells.block.isin([2, 4, 5]))][
            ["block", "size", "train_excess_advw_bps", "train_excess_advw_t",
             "test_excess_advw_bps", "test_excess_advw_t", "test_net_bps"]
        ].to_dict(orient="records"),
        "note": ("n20 is stronger full-sample on risk-adjusted metrics, but n10 "
                 "had higher training excess in every traded fold and was therefore "
                 "the only cell the pre-registered selector could choose."),
    }

    # -- 10. t-stat frequency / HAC ------------------------------------------
    daily_excess, daily_net = [], []
    for b, g in wf_eq.groupby("block"):
        t0, t1 = g["date"].min(), g["date"].max()
        d = u[(u.date >= t0) & (u.date <= t1)].dropna(
            subset=["donch_pos_252", "fwd_ret_60"]).copy()
        d = d.assign(_rk=d.groupby("date")["donch_pos_252"].rank(
            ascending=False, method="first"))
        top = d[d._rk <= 10]
        cost_pct = top.groupby("date")["Raw Close"].apply(
            lambda x: np.mean([L.round_trip_cost_bps(p) for p in x]) / 100.0)
        net = top.groupby("date")["fwd_ret_60"].mean() - cost_pct
        w = d["adv20_rs_m"].clip(lower=1e-9)
        aw = d.assign(_w=w, _wr=d["fwd_ret_60"] * w).groupby("date").apply(
            lambda z: z["_wr"].sum() / z["_w"].sum(), include_groups=False)
        daily_net.append(net / 100.0)
        daily_excess.append((net - aw.reindex(net.index)) / 100.0)
    daily_net = pd.concat(daily_net).sort_index()
    daily_ex = pd.concat(daily_excess).sort_index()
    cash_days = pd.date_range(oos_start, oos_end, freq="B")
    daily_ex_incl_cash = daily_ex.reindex(cash_days).fillna(0.0)
    audit["t_stat"] = {
        "published_t": summary["oos_mean_excess_advw_t"],
        "published_claims_hac_lag_h": True,
        "published_implementation": "cohort-end series with lags=0",
        "cohort_23_lags0": L.hac_t(wf_eq["excess_advw_pct"] / 100.0, 0),
        "cohort_20_lags0": L.hac_t(eq20["excess_advw_pct"] / 100.0, 0),
        "daily_excess_traded_lags60": L.hac_t(daily_ex, 60),
        "daily_excess_incl_cash_lags60": L.hac_t(daily_ex_incl_cash, 60),
        "daily_excess_traded_lags0_misspecified": L.hac_t(daily_ex, 0),
        "daily_net_traded_lags60": L.hac_t(daily_net, 60),
        "daily_excess_mean_bps": float(daily_ex.mean() * 100.0),
        "daily_observations": int(len(daily_ex)),
        "note": ("For a non-overlapping cohort-end series HAC lag 0 is correct; "
                 "for a daily overlapping book HAC lag h is correct. V2's report "
                 "text says the latter but its headline t uses the former. Both "
                 "variants are shown; none reaches conventional significance."),
    }

    L.write_json(AUDIT_JSON, audit)
    write_report(audit)
    print(f"wrote {AUDIT_JSON}")
    return 0


def write_report(a: dict) -> None:
    lines = [
        "# V2_AUDIT",
        "",
        "**Scope.** Reproducible audit of the V2 slow-trend claim. No V1 or V2 file is modified.",
        "**Script:** `audit_v2.py`  |  **Artefacts:** `results/audit_results.json`.",
        "**Data:** V2 `daily_research.parquet` and V2 output CSV/JSON, read-only.",
        "",
        "---",
        "",
        "## Executive finding",
        "",
        "The V2 slow-trend effect survives as a *hypothesis* but not as a deployable result. "
        "The audit finds one count inconsistency, one doubled cost-drag figure, one "
        "under-stated drawdown, an inconsistent HAC description, a cash-period CAGR "
        "overstatement, and a CGT overlay that is looser than a real taxed account. "
        "None of these corrections makes the t-statistic significant; several make the "
        "risk look worse.",
        "",
        "---",
        "",
        "## 1. 23 reported cohorts vs 20 listed across traded folds",
        "",
        L.md_table([
            [b, v["test_days"], v["floor"], v["ceil"], v["equity_rows"],
             v["first"], v["last"]]
            for b, v in sorted(a["cohort_count"]["block_reconciliation"].items())
        ], ["block", "test days", "floor(n/h)", "ceil(n/h)", "equity rows", "first", "last"]),
        "",
        f"Published pooled cohorts: **{a['cohort_count']['published']}**. "
        f"Sum of `test_cohorts` in the selection table: "
        f"**{a['cohort_count']['selection_folds_sum']}**. "
        + a["cohort_count"]["explanation"],
        "",
        "Corrected pooled metrics after dropping the final partial cohort in each traded block:",
        "",
        L.md_table([
            [k, L.fmt(a["cohort_count"]["published_equity_metrics"][k], 4),
             L.fmt(a["cohort_count"]["floor_corrected_metrics"][k], 4)]
            for k in ["cohorts", "total_pct", "ann_pct_calendar_span", "max_dd_pct",
                      "mean_net_bps", "mean_excess_advw_bps", "excess_t_lags0"]
        ], ["metric", "published (23)", "floor-corrected (20)"]),
        "",
        "## 2. CAGR and CASH treatment",
        "",
        L.md_table([
            ["published annualisation window", f"{a['cagr_cash']['published_span_years']:.2f} y"],
            ["published CAGR", f"{a['cagr_cash']['published_ann_pct']:.1f}%"],
            ["full OOS window", f"{a['cagr_cash']['full_oos_span_years']:.2f} y "
                                f"({a['cagr_cash']['full_oos_span_start']} to "
                                f"{a['cagr_cash']['full_oos_span_end']})"],
            ["CAGR over full OOS window", f"{a['cagr_cash']['ann_over_full_span_pct']:.1f}%"],
            ["actual exposure years (23 x 60/252)", f"{a['cagr_cash']['exposure_years']:.2f} y"],
            ["CAGR over exposure years", f"{a['cagr_cash']['ann_over_exposure_years_pct']:.1f}%"],
            ["CASH folds", str(a["cagr_cash"]["cash_folds"])],
        ], ["item", "value"]),
        "",
        a["cagr_cash"]["note"],
        "",
        "## 3. Transaction-cost drag and double counting",
        "",
        L.md_table([
            [r["h"], L.fmt(r["cohorts_per_year"], 1), L.fmt(r["v2_turnover_per_year"], 1),
             L.fmt(r["v2_reported_drag_pct"], 2), L.fmt(r["actual_roundtrip_drag_pct"], 2),
             L.fmt(r["one_way_drag_pct"], 2)]
            for r in a["turnover_cost"]["rows"]
        ], ["h", "cohorts/y", "V2 turnover/y", "V2 drag %", "actual RT drag %", "one-way drag %"]),
        "",
        a["turnover_cost"]["verdict"],
        "",
        "## 4. Daily mark-to-market vs cohort-end drawdown",
        "",
        L.md_table([
            [r["book"], L.fmt(r["cohort_end_max_dd_pct"], 1),
             L.fmt(r["daily_mtm_max_dd_pct"], 1), r["daily_observations"]]
            for r in a["drawdown"]["rows"]
        ], ["book", "cohort-end DD %", "daily MTM DD %", "daily obs"]),
        "",
        a["drawdown"]["note"],
        "",
        "## 5. Benchmark return and cost alignment",
        "",
        L.md_table([
            ["V2 benchmark summary (EW total / ann)",
             f"{a['benchmark']['benchmark_summary']['ew_total_pct']:.1f}% / "
             f"{a['benchmark']['benchmark_summary']['ew_ann_pct']:.1f}%"],
            ["V2 benchmark summary (ADVW total / ann)",
             f"{a['benchmark']['benchmark_summary']['advw_total_pct']:.1f}% / "
             f"{a['benchmark']['benchmark_summary']['advw_ann_pct']:.1f}%"],
            ["cohort-matched ADVW total (gross)",
             f"{a['benchmark']['cohort_matched_advw_total_pct']:.1f}%"],
            ["donch n20 net total", f"{a['benchmark']['cohort_matched_strategy_n20_total_pct']:.1f}%"],
            ["geometric excess", f"{a['benchmark']['geometric_excess_total_pct']:.1f}%"],
            ["arithmetic excess", f"{a['benchmark']['arithmetic_excess_advw_bps_n20']:.1f} bps"],
        ], ["item", "value"]),
        "",
        a["benchmark"]["note"],
        "",
        "## 6. Historical price-lock and execution rules",
        "",
        f"Rule: {a['execution']['rule']}. Locked eligible rows: "
        f"{a['execution']['locked_rows']:,} / {a['execution']['eligible_rows']:,} "
        f"({a['execution']['locked_share']:.2%}).",
        "",
        a["execution"]["note"],
        "",
        "Unmodelled: " + ", ".join(a["execution"]["unmodelled"]) + ".",
        "",
        "## 7. CGT implementation and loss set-off",
        "",
        L.md_table([
            ["OOS pre-tax total", f"{a['cgt']['oos_23_cohorts']['pre_tax_total_pct']:.1f}%"],
            ["OOS after annual loss set-off",
             f"{a['cgt']['oos_23_cohorts']['after_tax_total_pct']:.1f}%"],
            ["OOS V2-style winner haircut",
             f"{a['cgt']['oos_23_cohorts']['naive_winner_haircut_total_pct']:.1f}%"],
            ["donch n20 pre-tax", f"{a['cgt']['full_donch_n20']['pre_tax_total_pct']:.1f}%"],
            ["donch n20 after set-off", f"{a['cgt']['full_donch_n20']['after_tax_total_pct']:.1f}%"],
        ], ["item", "value"]),
        "",
        f"`costs.py` CGT branches are {a['cgt']['v1_cgt_mode_branches']}. " + a["cgt"]["note"],
        "",
        "## 8. Survivorship bias and universe reconstruction",
        "",
        L.md_table([
            ["symbols", str(a["survivorship"]["symbols"])],
            ["dead before 2026", str(a["survivorship"]["dead_before_2026"])],
            ["first bar in 2026", str(a["survivorship"]["first_bar_2026"])],
            ["first bar after 2015-H1", str(a["survivorship"]["first_bar_after_2015H1"])],
        ], ["item", "value"]),
        "",
        L.md_table([
            [r["universe"], r["symbols"], L.fmt(r["net_bps"], 1),
             L.fmt(r["excess_advw_bps"], 1), L.fmt(r["excess_t"], 2)]
            for r in a["survivorship"]["universe_sensitivity"]
        ], ["universe definition", "symbols", "net bps", "ADV excess bps", "t"]),
        "",
        a["survivorship"]["note"],
        "",
        "## 9. Top-10 vs top-20 Donchian",
        "",
        L.md_table([
            ["top-10", L.fmt(a["top10_vs_top20"]["full_sample"]["n10"]["net_bps"], 1),
             L.fmt(a["top10_vs_top20"]["full_sample"]["n10"]["excess_advw_bps"], 1),
             L.fmt(a["top10_vs_top20"]["full_sample"]["n10"]["excess_advw_t"], 2),
             L.fmt(a["top10_vs_top20"]["full_sample"]["n10"]["sharpe"], 2),
             L.fmt(a["top10_vs_top20"]["full_sample"]["n10"]["max_dd_pct"], 1)],
            ["top-20", L.fmt(a["top10_vs_top20"]["full_sample"]["n20"]["net_bps"], 1),
             L.fmt(a["top10_vs_top20"]["full_sample"]["n20"]["excess_advw_bps"], 1),
             L.fmt(a["top10_vs_top20"]["full_sample"]["n20"]["excess_advw_t"], 2),
             L.fmt(a["top10_vs_top20"]["full_sample"]["n20"]["sharpe"], 2),
             L.fmt(a["top10_vs_top20"]["full_sample"]["n20"]["max_dd_pct"], 1)],
        ], ["book", "net bps", "ADV excess bps", "t", "Sharpe", "maxDD %"]),
        "",
        a["top10_vs_top20"]["note"],
        "",
        "## 10. OOS t-statistic: sampling frequency and HAC lag",
        "",
        L.md_table([
            ["published headline", L.fmt(a["t_stat"]["published_t"], 3)],
            ["23 cohorts, HAC lag 0", L.fmt(a["t_stat"]["cohort_23_lags0"], 3)],
            ["20 cohorts, HAC lag 0", L.fmt(a["t_stat"]["cohort_20_lags0"], 3)],
            ["daily ADV excess, traded, HAC lag 60",
             L.fmt(a["t_stat"]["daily_excess_traded_lags60"], 3)],
            ["daily ADV excess, incl. CASH as zero, HAC lag 60",
             L.fmt(a["t_stat"]["daily_excess_incl_cash_lags60"], 3)],
            ["daily ADV excess, traded, HAC lag 0 (misspecified)",
             L.fmt(a["t_stat"]["daily_excess_traded_lags0_misspecified"], 3)],
            ["daily net return, traded, HAC lag 60",
             L.fmt(a["t_stat"]["daily_net_traded_lags60"], 3)],
        ], ["variant", "t"]),
        "",
        a["t_stat"]["note"],
        "",
        "---",
        "",
        "## Audit verdict",
        "",
        "> The slow-trend point estimate is positive but fragile. Correcting the "
        "cohort metadata, cash-period CAGR, cost-drag arithmetic, drawdown "
        "convention and CGT treatment does not turn t = 0.60 into evidence. "
        "V3 must therefore treat 2015-2026 as development data and test whether "
        "lower turnover and better portfolio construction improve the *economics*, "
        "not merely re-optimise the statistic.",
    ]
    flat: list[str] = []
    for x in lines:
        if isinstance(x, list):
            flat.extend(str(i) for i in x)
        else:
            flat.append(str(x))
    (HERE / "V2_AUDIT.md").write_text("\n".join(flat) + "\n", encoding="utf-8")
    print(f"wrote {HERE / 'V2_AUDIT.md'}")


if __name__ == "__main__":
    raise SystemExit(main())
