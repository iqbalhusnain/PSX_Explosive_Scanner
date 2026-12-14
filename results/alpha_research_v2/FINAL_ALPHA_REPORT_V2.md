# FINAL_ALPHA_REPORT_V2

**Program:** V2 alpha search (PSX, long-only, next-bar realistic entry)  
**Workspace:** `<V2_RESEARCH_DIR>\` (V1 preserved at `alpha_research_20261214\`)  
**Cost source of truth:** `<V1_RESEARCH_DIR>\costs.py` (imported by `v2lib.py`)  
**Run convention:** Python 3.13 (`-X utf8`), deterministic scripts, no random splits, purged walk-forward.

---

## 1. Verdict (honest)

> **No deployable net alpha was demonstrated.** The PSX cross-section contains real statistical
> structure (slow trend / 52-week breakout, and low-volatility / low-overhang), but it only clears
> round-trip costs at a 60-session holding horizon, and the out-of-sample walk-forward does **not**
> confirm it (daily pooled OOS excess t = **0.60**; weekly pooled OOS excess t = **−0.06**).

- **What is real (statistical):** volatility/overhang is negative and persistent (BH-significant
  across horizons; 11/11 years same sign for the volatility family; decile-monotone in places).
  Slow 252-day structure (`donch_pos_252` / `dist_hi_252`) is the strongest directional signal.
- **What is NOT real (economic/OOS):** no 1–5 day configuration is net-profitable after costs
  (0/32 net>0 at h=1 and h=5). h=20 is net-positive but ≈ benchmark. h=60 is net-positive in-sample
  for 20/32 books but the walk-forward excess is statistically indistinguishable from zero.
- **ML adds nothing:** ridge/LGBM/XGBoost do not beat the simple donch rule and are net-negative at
  h=5; at h=20 best ML excess is negative/near-zero vs donch +64 bps (still not significant). 
- **Multi-timeframe adds no independent alpha:** weekly/monthly signals are the same slow structure
  sampled at lower frequency (daily↔weekly rank corr 0.71–0.95). A weekly 30-week market timer cuts
  exposure ~32% but does not protect drawdowns.

**Recommendation:** do **not** deploy capital. If continued, paper-trade only the single slow
candidate (`donch`/252-day breakout, 60-day hold, top-10, ~8.4 round trips/year) with live cost
& slippage logging; require a pre-registered OOS period that achieves excess t > 2 before any
live consideration.

---

## 2. Data / universe / realism (what was actually used)

| item | value |
|---|---|
| Daily source | `<DAILY_DATA_DIR>` (554 files). `Adj Close` = total-return; `Close/Raw Close` = split-adjusted; `Adj Factor` is pure split factor (verified: `Close == Raw Close*Adj Factor` 100%; `Adj Close==Close` only 42.8%). **Never** use Adj Factor for total-return. |
| Calendar | dates with ≥100 symbols: **2,934** sessions (23 thin dates dropped) |
| Panel | 954,085 rows / 538 symbols; eligible 264,947 rows / 2,684 dates / 335 symbols (median 91 names/date) |
| Universe (point-in-time) | `bar_no>=250`, `adv20>=Rs 10m`, `Raw Close>=Rs 10`, volume>0 |
| Intraday | `<INTRADAY_DATA_DIR>` 15-min store: 154 symbols, 278 sessions (2025-10-20→2026-12-14), 42,316 symbol-days, 907,665 bars, 61% full 24-bar sessions |
| Weekly / monthly | aggregated from daily total-return bars (own OHLCV per timeframe): weekly 232,520 rows/623 weeks (56,234 eligible); monthly 57,202 rows/144 months (10,978 eligible) |
| Survivorship / bias | **material.** Store is a current-symbol snapshot (only 4/538 stop before 2026; 92 first appear 2026). Trust excess-over-benchmark only; absolute long-only returns are upward biased. No local KSE-100 index and no yfinance (network not relied on) — benchmark is internal EW/ADV-weighted eligible universe on the same next-open convention. |
| Execution | signal after completed candle; entry = next session open (daily) / next week/month open (higher TF); `entry_unbuyable` if next open ≥+7.5% or ≤0. Gaps/suspensions inside forward window retained (6.27% of h=60 windows; sensitivity reported). |
| Costs | `costs.py`: brokerage 15 bps/side (>Rs10) or Rs0.03/share (≤Rs10) + 15% sales tax + 1 bps other/side + half-spread. Base half-spread 10 bps ⇒ **~57.5 bps round trip** for ≥Rs20 names (median eligible). Stress 77.5/117.5 bps. CGT overlay (not in-bar): winners ×0.85. `cgt_mode` numerically inert (documented). |

Full data/adjustment/QC details: `DATA_AVAILABILITY.md`.

---

## 3. Per-timeframe comparison (required)

All numbers are *long-only, net of round-trip cost* at 10 bps half-spread unless noted. "Best"
= best excess over ADV-weighted benchmark (the defensible metric) among tested candidates.

| timeframe (signal / entry / hold) | best directional IC | best volatility IC | best gross expectancy | best net expectancy | annualized return | Sharpe | max drawdown | turnover | avg holding period | break-even cost | statistical robustness | execution feasibility |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| **Intraday 15-min** / same-day open / 1 bar–1 day | range→next-day IC **−0.116** (t −13.1) (symbol-day) | rv→next-day IC −0.103 (t −12.6) | n/a as book (signal bps-scale) | **negative** vs 57.5 bps RT | n/a | n/a | n/a | very high (intraday) | minutes–1 day | ≫ observed edge; 1-bar move 106 bps sd but top-decile spread ~17 bps < 57.5 bps | weak OOS relevance (278 sessions); entry realism shows 09:30→close −19.0 bps, 09:45→close −18.1 bps (only 0.8 bps saved) | **poor** (ragged 24-bar coverage 61%, spreads/slippage dominate) |
| **Daily** / next open / h=1 | `dist_hi_252` +0.115 (h=60) is strongest overall; h=1 best usable `range_5_pct` −0.077 (t −17.7) | `vol_60` −0.107 (h=60); `range_5_pct` −0.077 (h=1) | −4.6 bps (`gap_rev`) | **−64.5 bps** (`gap_rev`, n=10) | −80.9% | −7.0 | −100% | 504/yr | 1 day | gross −4.6 bps (**cannot break even**) | IC cells strong (684 cells, 377 BH-sig) but **economically empty**; 0/32 net>0 | **no** (cost 58 bps ≫ edge) |
| **Daily** / next open / h=5 | `wick_tail_10` −0.070 (t −9.0) / `dist_hi_252` +0.047 (t 5.2) | `range_5_pct` −0.076 (t −9.3) | +33.7 bps (`donch`, n=20) | **−25.2 bps** (`donch`, n=20) | −14.6% | −0.51 | −87.4% | 100.8/yr | 5 days | 33.7 bps ( < 58.8 bps cost) | 0/32 net>0; ML also negative (mean excess −17 to −41 bps) | **no** |
| **Daily** / next open / h=20 | `dist_hi_252` +0.075 (t 4.3) | `vol_60` −0.092 (t −5.1) | +228.6 bps (`donch`, n=20) | **+169.8 bps** (`donch`, n=20) | +18.4% | 0.71 | −53.8% | 25.2/yr | 20 days | 228.6 bps | net>0 32/32 but **excess>0 only 2/32**; ML donch excess +64 bps (t_mean 0.91, weak) | marginal (beats cost, barely beats benchmark) |
| **Daily** / next open / h=60 | `dist_hi_252` **+0.115** (t 3.70) | `vol_60` **−0.107** (t 3.20) | +769.7 bps (`mom_20`, n=10) | **+709.6 bps** (`mom_20`, n=10) | +22.8% (mom_20) / +24.7% (donch n=20) | 0.65 (mom_20) / **0.92** (donch n=20) | −52.1% / **−28.7%** | 8.4/yr | 60 days | 769.7 bps (≫ 60 bps) | **in-sample strong, OOS weak:** WF pooled excess +130 bps, **t = 0.60**, 3/5 blocks traded, 2/5 CASH; mean all-cells OOS excess −59 bps | feasible mechanically; **not statistically proven** |
| **Weekly** / next week open / 4–12 wk hold | `dist_high_52` +0.101 (h=12, t 3.44) | `vol_26` −0.094 (h=12, t −2.98) | (gross not tabulated separately) | best net **+583 bps** / 12 wk (`dist_high_52`, n=10) | +33.2% (12-wk book) | ~0.9 (book-level) | ~−25% (12-wk book) | ~4.3/yr (12-wk) | 12 weeks | ~59 bps cost | 58/120 BH-sig IC cells; but **WF OOS excess −11 bps, t = −0.06** (4 blocks, 3/4 positive ex) | feasible; **OOS fails** |
| **Monthly** / next month open / 6–12 mo hold | `vol_12` −0.184 (h=12, t −2.45) / `dist_high_12` +0.149 (h=6, t 3.03) | `vol_12` −0.184 (h=12) | +3623 bps / 12 mo (`range_pct`, n=10) | **+3565 bps** / 12 mo (`range_pct`) | +26.8% (range_pct h=12) | 0.57 | −4.9% (9 cohorts!) | 1/yr | 12 months | 58 bps | 32/95 BH-sig; but **only 9 non-overlapping cohorts** at h=12 (t_excess 1.26) — underpowered, regime-confounded | feasible; evidence too thin |

**Cross-timeframe read:** the same slow structure (low vol / 252-day breakout / 52-week high) appears at daily, weekly, monthly. Faster horizons are dominated by cost and mean reversion (the "reversal kills short-horizon" result). No horizon produces a statistically defensible, net-of-cost, OOS-confirmed alpha.

---

## 4. What the walk-forward actually showed

**Daily (primary):** 5 blocks (2018+), 256 candidates/block, train gate (excess t≥2, net>0, ≥40 cohorts), purge=h. Result: only `donch` h=60 n=10 ever selected (3/5 blocks; 2/5 CASH). Pooled OOS: 23 cohorts, 6.8 yrs, **+775% total / 37.5% ann / maxDD −30.9%**, mean excess **+130 bps**, **excess t = 0.60**, train→test rank corr 0.23, all-cells mean OOS excess **−59 bps**. → *positive point estimate, not significant; cannot deploy.*

**Weekly:** 4 blocks, 3/4 net-positive, pooled OOS **+130% / 11.5% ann / maxDD −50.6%**, mean excess **−11 bps (t −0.06)**. → *fails OOS.*

**Monthly/Intraday:** no walk-forward (monthly underpowered: 108 months; intraday 278 sessions). Reported as in-sample/structural only.

(Full detail: `WALK_FORWARD_REPORT.md`.)

---

## 5. The strongest signals (and why they still fail)

| signal | why it looks good | why it fails as alpha |
|---|---|---|
| `vol_60` / `range_5_pct` (low vol) | strongest, most persistent IC (BH-sig, 11/11 yrs); monotone deciles | edge ~15–25 bps/trade vs 58 bps cost; only works at h=60; is a risk/liquidity premium, not mispricing |
| `wick_tail_10` (low upper-wick overhang) | robust IC up to h=60 (−0.086 t −3.5), monotone | same cost problem at short h; h=60 book excess +133 bps but t 2.34 in-sample only |
| `donch_pos_252` / `dist_hi_252` (slow breakout) | best directional IC (+0.115 at h=60); donch best WF candidate (Sharpe 0.92 in-sample) | OOS t 0.60; 2/5 WF blocks CASH; concentrated in 2019+ / survivor regime |
| `mom_20` h=60 | highest full-sample excess (+337 bps, t 3.74) | fold1 net −144 bps (excess +6 bps) — regime-fragile; WF never selected; survivorship-amplified |
| Weekly/monthly trend | large in-sample ann. | same signal as daily; weekly OOS t −0.06; monthly n=9 cohorts at h=12 |

Survivorship is the dominant caveat: a current-constituent store biases slow winners upward; the
only defensible lens is excess over an equally-survivorship-biased universe benchmark.

---

## 6. Costs, taxes, capacity (binding)

- Round trip (base): **161 bps** (Rs5) / 92 (Rs10) / 69 (Rs15) / **57.5 bps** (≥Rs20). Median name ~Rs70 → 57.5 bps.
- Annual cost drag: 290% (h=1) / 58% (h=5) / 14.5% (h=20) / **4.8% (h=60)**. This alone kills h≤5.
- Stress half-spread 20/40 bps → 77.5 / 117.5 bps RT (20-day edge nearly gone; 60-day halved).
- CGT overlay (15% on winners): donch 626→~533 bps, mom_20 710→~603 bps (direction unchanged).
- Impact/slippage/partial fills NOT modelled beyond half-spread; capacity limited by ADV (10% participation rule). Gap windows retained (h=60 sensitivity −30 to −35 bps net).
- **`cgt_mode` is numerically inert** (flag exists, not branched in cost function) — documented, not a bug fix here.

(Full detail: `TRANSACTION_COST_ANALYSIS.md`.)

---

## 7. Robustness / limitations / leakage controls

**Controls applied:** point-in-time universe; no lookahead (features use trailing bars only; targets use t+1 open); purge = h sessions in WF; expanding window; no random CV; no hyperparameter search across folds; blocked/CASH when no gate pass; BH-FDR across IC cells; HAC t-stats (lag=h); cohort (non-overlapping) P&L for compounding + overlapping for inference; gap-retention sensitivity; costs always netted.

**Limitations (material):**
- **Survivorship / selection bias** (current-symbol store) — inflates slow momentum/breakout; absolute returns not trustworthy.
- **No true untouched holdout** for these features (2015–2026 inspected in aggregate) — WF is the defence, and it is weak.
- **Small effective sample at slow horizons** (23 OOS cohorts at h=60; 9 monthly cohorts at h=12).
- **No borrow/short book** (long-only only; reversal short leg untested).
- **No intraday VWAP/slippage model** beyond half-spread; intraday store ragged (61% full sessions).
- **Internal benchmark** (no investable KSE-100 total-return series with matching conventions); EW/ADV-W benchmarks are survivorship-matched but not tradable.
- **`cgt_mode` inert**; CGT handled as overlay only.
- **Multiple testing:** 16 strategies × 4 horizons × 2 sizes × 5 WF blocks; the "all-cells mean OOS excess −59 bps" is the honest baseline.

---

## 8. Deliverables index

| deliverable | file |
|---|---|
| previous research audit | `PREVIOUS_RESEARCH_AUDIT.md` |
| data availability / QC | `DATA_AVAILABILITY.md`, `daily_coverage.csv`, `daily_quality.json`, `universe_width.csv`, `intraday_*`, `data_availability.json` |
| daily alpha | `DAILY_ALPHA_REPORT.md` |
| volatility / momentum / reversal / relative strength / regime | `VOLATILITY_RESEARCH.md`, `MOMENTUM_RESEARCH.md`, `REVERSAL_RESEARCH.md`, `RELATIVE_STRENGTH_RESEARCH.md`, `MARKET_REGIME_RESEARCH.md` |
| weekly | `WEEKLY_ALPHA_REPORT.md`, `weekly_ic.csv`, `weekly_books.csv`, `weekly_wf.json` |
| intraday | `INTRADAY_ALPHA_REPORT.md`, `intraday_ic.csv`, `intraday_deciles.csv`, `intraday_entry.csv` |
| multi-timeframe | `MULTI_TIMEFRAME_ALPHA_REPORT.md`, `mtf_*.csv` |
| portfolio | `PORTFOLIO_RESEARCH.md`, `port_results.csv`, `portfolio_equity_curves.csv`, `trade_logs/` |
| transaction costs | `TRANSACTION_COST_ANALYSIS.md` |
| walk-forward | `WALK_FORWARD_REPORT.md`, `wf_selection.csv`, `wf_cells.csv`, `wf_equity.csv`, `wf_summary.json` |
| model comparison | `MODEL_COMPARISON.md`, `model_results.csv`, `model_summary.csv`, `model_ic.csv` |
| experiment registry / manifest | `experiment_registry.csv`, `MANIFEST.md` |
| configs / scripts | `configs/portfolio.json`, `configs/walkforward.json`, `build_*.py`, `run_*.py`, `analysis.py`, `v2lib.py` |
| tests | `tests/` |

**Bottom line:** the signal exists; the edge does not (net, OOS, after costs). This is a negative
but well-evidenced result, which is the correct outcome under the programme rules. No live
trading, no automation — paper only.
