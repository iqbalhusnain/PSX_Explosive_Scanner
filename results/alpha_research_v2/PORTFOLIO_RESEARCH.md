# PORTFOLIO_RESEARCH

**Signal timeframe:** daily bars (features computed on completed daily candles)  
**Entry timeframe:** next daily open (total-return adjusted)  
**Holding / rebalance:** 1 / 5 / 20 / 60 sessions (non-overlapping cohort books)  
**Universe:** point-in-time eligible (≥250 bars history, ADV20 ≥ Rs 10m, raw price ≥ Rs 10, volume > 0)  
**Costs:** `costs.py` round trip (brokerage + 15% sales tax + 1 bps other/side + half-spread), default half-spread 10 bps; median realised cost 58–61 bps.  
**Evidence:** `port_results.csv` (512 rows = 16 strategies × 4 horizons × 2 sizes × 4 folds), `portfolio_equity_curves.csv`, `trade_logs/`, `benchmark_equity.csv`, `benchmark_summary.json`, `gap_sensitivity.csv`.  
**Script:** `run_portfolio.py`, config `configs/portfolio.json`.

---

## 1. What was tested

16 rule-based long-only strategies (a-priori fixed signs from `configs/portfolio.json`), each at
`h = 1/5/20/60` sessions and `n = 10/20` names, evaluated on 3 chronological folds + full sample.

| strategy | features (sign) | family |
|---|---|---|
| `rev_1` | `ret1` (-1) | reversal |
| `rev_5` | `ret_5` (-1) | reversal |
| `rev_20` | `ret_20` (-1) | reversal |
| `gap_rev` | `gap_1_pct` (-1) | reversal/microstructure |
| `wick_rev` | `wick_tail_10` (+1), `clv_1` (+1) | reversal (overhang) |
| `mom_20` | `mom_20` (+1) | momentum |
| `mom_60` | `mom_60` (+1) | momentum |
| `mom_252` | `mom_252` (+1) | momentum |
| `rel_60` | `rel_mkt_60` (+1) | relative/momentum (identity to mom_60 cross-sectionally) |
| `lowvol` | `vol_20` (-1) | volatility |
| `lowvol_rev` | `vol_20` (-1), `ret_5` (-1) | volatility + reversal |
| `liq_mom` | `mom_60` (+1), `amihud_20` (-1) | momentum + liquidity |
| `donch` | `donch_pos_252` (+1) | structure/trend |
| `expl` | `expl_60` (+1) | structure/trend |
| `vol_mom` | `vol_20` (-1), `mom_60` (+1) | volatility + momentum |
| `rev_liq` | `ret_5` (-1), `amihud_20` (-1) | reversal + liquidity |

Benchmarks (same next-open entry convention): equal-weight eligible universe **+961.5%** total
/ **24.83% ann.**; ADV-weighted eligible universe **+1050%** / **25.78% ann.** (close-to-close
directional; the open-to-close convention used for books is lower, which is why excess vs
ADV-weighted is the fair comparison).

---

## 2. Headline result: horizon is the whole story

Full-sample, top-10 books (cohort convention, net of costs):

| horizon | net>0 | excess>0 | best net (bps/trade) | best excess (bps) | best excess t | representative |
|---:|---:|---:|---:|---:|---:|---|
| 1 day | 0/32 | 0/32 | −64.5 (`gap_rev`) | −44.9 | −23.3 | every book destroyed |
| 5 days | 0/32 | 0/32 | −25.2 (`donch`) | −34.7 | −3.8 | every book destroyed |
| 20 days | 32/32 | 2/32 | +169.8 (`donch`) | +33.2 | 1.22 | net positive, but ≈ benchmark |
| 60 days | 32/32 | 20/32 | +709.6 (`mom_20`) | +336.7 | 3.74 | only horizon with real excess |

**Interpretation:** at 1–5 days the 58 bps round trip exceeds the gross edge for *every* strategy.
At 20 days books earn money but so does the benchmark (survivorship/market beta). At 60 days
the slow trend/low-vol/momentum books finally separate from the benchmark.

---

## 3. Best books (full sample, by horizon)

### h = 1 (all bad)
| strategy | n | gross | cost | net | excess (ADV) | t | ann | Sharpe | maxDD | turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gap_rev` | 10 | −4.6 | 59.8 | −64.5 | −44.9 | −23.3 | −80.9% | −7.0 | −100% | 504 |
| `vol_mom` | 10 | −6.4 | 58.2 | −64.5 | −45.0 | −23.1 | −80.7% | −10.4 | −100% | 504 |
| `lowvol` | 10 | −7.9 | 58.1 | −66.1 | −46.5 | −22.9 | −81.4% | −12.3 | −100% | 504 |

### h = 5 (all bad)
| strategy | n | gross | cost | net | excess (ADV) | t | ann | Sharpe | maxDD | turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `donch` | 20 | +33.7 | 58.8 | −25.2 | −34.7 | −3.79 | −14.6% | −0.51 | −87.4% | 101 |
| `donch` | 10 | +32.9 | 58.8 | −25.9 | −35.5 | −2.72 | −15.5% | −0.48 | −89.5% | 101 |

### h = 20 (net positive, benchmark-like)
| strategy | n | gross | cost | net | excess (ADV) | t | ann | Sharpe | maxDD | turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `donch` | 20 | +228.6 | 58.9 | +169.8 | **+33.2** | 1.22 | 18.4% | 0.71 | −53.8% | 25.2 |
| `donch` | 10 | +203.3 | 58.9 | +144.3 | +7.8 | 0.22 | 14.4% | 0.58 | −60.5% | 25.2 |
| `rev_liq` | 10 | +186.9 | 58.5 | +128.4 | −8.2 | −0.39 | 10.0% | 0.44 | −61.4% | 25.2 |

### h = 60 (the only real candidates)
| strategy | n | gross | cost | net | excess (ADV) | t | ann | Sharpe | maxDD | turnover/yr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mom_20` | 10 | 769.7 | 60.0 | **+709.6** | **+336.7** | 3.74 | 22.8% | 0.65 | −52.1% | 8.4 |
| `donch` | 20 | 685.3 | 58.9 | +626.4 | **+253.5** | **5.51** | 24.7% | **0.92** | **−28.7%** | 8.4 |
| `gap_rev` | 10 | 601.1 | 59.5 | +541.7 | +168.7 | 2.32 | 18.5% | 0.66 | −45.6% | 8.4 |
| `donch` | 10 | 583.5 | 58.8 | +524.7 | +151.8 | 2.50 | 20.0% | 0.79 | −26.9% | 8.4 |
| `lowvol` | 10 | 567.3 | 58.1 | +509.2 | +136.3 | 2.83 | 19.8% | 0.84 | −37.6% | 8.4 |
| `wick_rev` | 10 | 566.7 | 61.2 | +505.5 | +132.6 | 2.34 | 15.5% | 0.56 | −51.7% | 8.4 |
| `mom_252` | 20 | 477.9 | 59.0 | +418.9 | +46.0 | 0.64 | 13.4% | 0.51 | −44.2% | 8.4 |
| `rel_60` | 10 | 434.4 | 60.0 | +374.3 | +1.4 | 0.02 | 9.9% | 0.42 | −53.0% | 8.4 |
| `mom_60` | 10 | 434.4 | 60.0 | +374.3 | +1.4 | 0.02 | 9.9% | 0.42 | −53.0% | 8.4 |

`donch` (52-week/252-day position, n=20) is the best risk-adjusted candidate (Sharpe 0.92,
maxDD −28.7%, excess t 5.51). `mom_20` has the highest raw excess but is unstable (see §4).

---

## 4. Stability / walk-forward honesty (the decisive check)

`mom_20` h=60 n=10 by chronological fold (full-sample = average of very different regimes):

| fold | period | ann | Sharpe | maxDD | net bps | excess bps | t |
|---|---|---:|---:|---:|---:|---:|---:|
| fold1 | 2016–2019 | **−9.8%** | −0.21 | −52.1% | −144.0 | **+6.2** | 0.11 |
| fold2 | 2019–2023 | +23.9% | 0.62 | −29.3% | +758.8 | +437.8 | 6.79 |
| fold3 | 2023–2026 | +69.0% | 1.35 | −27.2% | +1571.5 | +582.6 | 3.10 |

The "alpha" is entirely fold2/fold3 (2019+ bull/survivor regime). Fold1 is net negative.

`donch` h=60 n=20 is materially more stable:

| fold | period | ann | Sharpe | maxDD | net bps | excess bps | t |
|---|---|---:|---:|---:|---:|---:|---:|
| fold1 | 2016–2019 | +1.9% | 0.19 | −28.7% | +96.5 | +246.7 | 3.98 |
| fold2 | 2019–2023 | +19.3% | 0.84 | −13.2% | +487.7 | +166.7 | 2.32 |
| fold3 | 2023–2026 | +62.4% | 1.65 | −22.4% | +1342.8 | +353.9 | 3.88 |

Donch is positive in all three folds — the only candidate with consistent fold-level excess.
This is why the purged walk-forward selected it (see `WALK_FORWARD_REPORT.md`).

---

## 5. Concentration, turnover, capacity

- **Turnover:** 504/year (h=1), 100.8 (h=5), 25.2 (h=20), 8.4 (h=60). Only h=60 has survivable
  cost drag (~4.8%/yr at 57.5 bps).
- **Positions:** top 10 or 20; average positions ≈ 10/20 by construction (min_names=5).
- **Concentration:** top-10 books are concentrated; `mom_252`/`rel_60` collapse to ≈ `mom_60`
  because the market-relative re-rank is identical cross-sectionally (constant market return
  per date). `rel_60` and `mom_60` are numerically identical (net 374.33, excess 1.43).
- **Capacity:** median ADV of selected names ~Rs 20m+ (costs sit on the 57.5 bps plateau).
  At 10% participation, h=60 rebalancing is feasible for small size; h=1/h=5 are not.

---

## 6. Economic vs statistical significance

- Many h=60 excess t-stats look strong (donch 5.51, mom_20 3.74) but they are **in-sample
  full-period** statistics on overlapping daily-book construction (HAC lag = h used in the
  summary; cohort compounding is non-overlapping). 
- The walk-forward pooled OOS excess is **+130 bps/trade, t = 0.60** (NOT significant). The
  full-sample Sharpe/t overstates confidence because of regime concentration and survivorship.
- **Economic significance:** donch h=60 nets ~626 bps per 60-day holding after 59 bps costs,
  ~24.7% ann. before CGT overlay (~21% after 15% CGT on winners). That is economically large
  *if real* — but the OOS test does not confirm it.

---

## 7. Net-of-cost verdict

| candidate | net | excess | t | OOS support | verdict |
|---|---:|---:|---:|---|---|
| `donch` h=60 n=20 | +626 | +254 | 5.51 | positive in 3/3 traded WF folds but pooled excess t 0.60 | **most defensible; unproven** |
| `mom_20` h=60 n=10 | +710 | +337 | 3.74 | fold1 negative; WF never selected it | **regime-fragile, reject** |
| `lowvol` h=60 n=10 | +509 | +136 | 2.83 | not WF-selected | weak |
| anything h≤20 | ≤+170 net but ≤+33 excess | ≤+33 | ≤1.22 | no | **reject (not tradable alpha)** |

**Portfolio conclusion:** the only honest candidate is a slow (60-day) 252-day breakout/low-vol
tilt, rebalanced ~8×/year. It survives costs on paper but fails to clear a defensible OOS
significance bar. No daily/weekly-rebalanced long-only book is net-profitable after costs.
