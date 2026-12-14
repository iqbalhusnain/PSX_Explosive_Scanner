# WALK_FORWARD_REPORT

**Purpose:** out-of-sample validation of the daily rule-based candidates under a purged,
expanding-window walk-forward. This is the primary evidence for whether any daily signal is
real (the 2015–2026 panel has already been inspected in aggregate, so no pristine holdout
exists for these features).

**Script:** `run_walkforward.py`  |  **Config:** `configs/walkforward.json`  |  **Cost model:** `costs.py` (10 bps half-spread).

---

## 1. Protocol (no leakage)

- **Split:** 5 chronological blocks, test windows starting 2018-01-01 (~439 sessions/block). Expanding training window (all data before the test block, minus purge).
- **Purge:** the last `h` sessions are dropped from training before each test block so the h-day forward label cannot overlap the test window.
- **Selection (training only):** for every (strategy, horizon, size) cell, compute the training net/excess (ADV-weighted) and a train t-stat. Select the single best cell by training excess subject to gates: `train_excess_advw_t >= 2.0`, `train_net_bps > 0`, `>= 40` training cohorts. **If no cell passes, the block goes to CASH (no trade).** Signs are fixed a priori in config; the walk-forward does not re-fit signs.
- **Execution realism:** next-day-open entry, close-of-t+h exit, round-trip cost from `costs.py` (price-dependent; median ~58–61 bps), entry blocked when next open ≥ +7.5% or ≤ 0 (`entry_unbuyable`). Gap-affected forward windows are retained (sensitivity in `gap_sensitivity.csv`).
- **Evaluation:** non-overlapping cohort book (every h-th formation date) for P&L/equity; daily overlapping series carries the label but metrics use the cohort view + HAC lag = h. 
- **No lookahead:** features are as-of completed candle t; entry is t+1 open; the 252-day/60-day features use only trailing history. Market/sector means use same-date eligible universe (cross-sectional, not forward).

---

## 2. Selected cells by block

| block | test window | chosen | h | n | side | train excess (bps) | train t | train net (bps) | test net (bps) | test excess (bps, ADV) | test excess t | cohorts |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2018-01-01 → 2019-10-17 | **CASH** | 0 | 0 | 0 | — | — | — | 0.0 | 0.0 | — | 0 |
| 2 | 2019-10-18 → 2021-07-27 | `donch` | 60 | 10 | +1 | 320.2 | 2.54 | 225.1 | 885.8 | 74.4 | 0.36 | 7 |
| 3 | 2021-07-28 → 2023-05-02 | **CASH** | 0 | 0 | 0 | — | — | — | 0.0 | 0.0 | — | 0 |
| 4 | 2023-05-03 → 2025-02-17 | `donch` | 60 | 10 | +1 | 290.6 | 2.51 | 408.8 | 1644.9 | 125.4 | 0.89 | 7 |
| 5 | 2025-02-18 → 2026-12-11 | `donch` | 60 | 10 | +1 | 265.2 | 2.73 | 664.3 | 508.4 | 56.2 | 0.30 | 6 |

Candidates evaluated per block: 192 (block 1, shorter train) / 256 (blocks 2–5). `donch` (252-day
Donchian position, top-10, h=60) was the **only** strategy ever selected, and it only passed the
training gate in 3 of 5 blocks.

---

## 3. Pooled out-of-sample (the number that matters)

| metric | value |
|---|---:|
| OOS cohorts (non-overlapping, 60d) | 23 |
| OOS years | 6.81 |
| OOS total net | **+775.2%** |
| OOS annualised net | **37.5%** |
| OOS max drawdown | −30.9% |
| mean net per cohort | 1115.5 bps |
| mean excess per cohort (ADV) | **+130.3 bps** |
| mean excess t (HAC) | **0.60** |
| folds traded | 3 / 5 |
| folds positive (net) | 3 / 3 traded |
| folds positive (excess) | 3 / 3 traded |
| mean test excess (ADV), traded folds | +85.3 bps |
| mean train→test rank correlation (within fold) | 0.23 |
| **mean test excess across ALL candidate cells** | **−59.0 bps** |

**Read this honestly:**
- The point estimate is positive (+130 bps/cohort excess, 37.5% ann.). 
- The evidence is weak: **t = 0.60** on 23 cohorts over 6.8 years, with 2 of 5 blocks in CASH.
- The average candidate loses 59 bps OOS — selection helps, but selection over 256 candidates
  with a weak gate is itself a multiple-testing risk.
- Train→test rank correlation is 0.23 (low): the training ranking only weakly predicts test ranking.
- Two blocks went to CASH because *no* candidate cleared a train t≥2 / net>0 gate — including
  the periods where the full-sample backtest looks best.

---

## 4. Interpretation

1. **No daily 1–20 day strategy survives walk-forward.** Every selected cell is h=60. Short-horizon
   candidates fail on net (cost) or fail the train gate.
2. **The single survivor is `donch` (slow 252-day breakout), not momentum.** This matches the
   full-sample evidence: donch is the most stable h=60 book (positive all 3 folds, Sharpe 0.92).
3. **The OOS result is "promising but not proven."** A t of 0.60 cannot support a production claim.
   With 23 cohorts the 95% CI on mean excess is wide and comfortably spans zero.
4. **Regime dependence is visible.** CASH in 2018–2019 and 2021–2023; traded in 2019–2021 and
   2023–2026. The strategy sits out the regimes where it would have been hurt (consistent with the
   fold analysis: mom_20 collapsed in fold1, donch merely went flat/weak).
5. **Selection bias is bounded but real.** The "all cells mean test excess = −59 bps" line shows the
   universe is mostly noise/cost; the chosen cell is above average, but we cannot rule out that this
   is luck across 256 cells × 5 blocks.

---

## 5. Fold-level robustness checks

- `donch` h=60 n=20 (the full-sample best risk-adjusted) was positive in all 3 full-period folds
  (excess +247 / +167 / +354 bps, t 3.98 / 2.32 / 3.88) — the only candidate with that property.
- `mom_20` h=60 n=10 had the highest full-sample excess (+337 bps, t 3.74) but fold1 excess was +6 bps
  and fold1 net was −144 bps; the walk-forward correctly never selected it.
- Gap sensitivity (retained, not dropped): h=60 donch net 524.7 → 495.3 bps when gap-affected windows
  removed; lowvol 509.2 → 474.9 bps. Direction unchanged.
- CGT overlay (15% on winners, not modelled in-bar): donch 626.4 → ~532 bps; mom_20 709.6 → ~603 bps.

---

## 6. Verdict

> **WALK-FORWARD VERDICT: FAILS TO CONFIRM (statistically).** One slow candidate (`donch`, 60-day,
> top-10) shows positive OOS point estimates in every traded fold, but pooled OOS excess t = 0.60 on
> 23 cohorts with 2/5 folds in CASH. This is not deployable alpha evidence; it is, at best, a weak
> hypothesis for paper-trading only, with strict cost/slippage monitoring.

No other daily rule-based strategy passes walk-forward.
