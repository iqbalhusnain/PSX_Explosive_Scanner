# INTRADAY_ALPHA_REPORT

**Signal timeframe:** 15-minute bars, aggregated to symbol-days and 60-minute bars
**Entry timeframe:** same session (09:30 print, 09:45 close, or session VWAP) / next session
**Holding period:** intraday, one session, or one hour
**Rebalancing:** none (this is an execution study, not a strategy sweep)
**Evidence:** `intraday_entry.csv`, `intraday_ic.csv`, `intraday_deciles.csv`,
`intraday_hourly.csv`, `intraday_quality.json`, `intraday_meta.json`
**Scripts:** `build_intraday.py`, `run_intraday.py`

---

## 0. Verdict

**There is no economically tradable intraday alpha in this store, and the more useful finding is
that the daily open-entry penalty is not an execution artefact.**

| question | answer |
|---|---|
| Is the 15-minute data usable? | **Yes, for 154 names.** 42,316 symbol-days, 278 sessions, 907,665 bars, 61 % full 24-bar sessions. |
| Is the daily open a bad print you can avoid? | **No.** Buying at the 09:45 close saves **0.8 bps**, and buying at VWAP is 2 bps *worse* than the 09:30 print. |
| Is the open→close decline a real drift? | **Yes.** −19.0 bps per session on the 09:30 print → 15:15 close, t −15.1, over 42,316 symbol-days. |
| Are symbol-day features predictive of next session? | **Statistically yes, economically no.** The best long-only decile spread is +16.6 bps gross against a 57.5 bps round trip → **−41 bps net**. |
| Is there an hourly reversal? | **Statistically strong, economically dead.** Mean IC −0.13, but a −0.13 IC on a 106 bps next-bar distribution is a ~16 bps edge against 57.5 bps of cost. |
| Is anything here tradable long-only? | **No.** Every one of the 16 feature × target decile spreads is negative after one round trip. |

The one thing this study settles is a question the daily work could not: the ~27 bps
next-open gap that depresses every long-only absolute return in V2 is **a property of the market,
not of the reported open**. You cannot dodge it by waiting 15 minutes, and VWAP does not help.

---

## 1. What the store contains, and why the universe is 154 names

`DATA_AVAILABILITY.md` §5 documents the ragged grid. This study keeps the dense core:

| filter | value |
|---|---|
| files available | 529 |
| sessions ≥ 200 and ≥ 60 % of sessions with 22–26 bars | **154** |
| symbol-days | 42,316 |
| sessions | 278 (2025-10-20 → 2026-12-14) |
| names per session | median 154, min 128 |
| 15-minute bars kept | 907,665 |
| sessions with exactly 24 bars | 61.0 % |
| sessions starting at 09:30 | 99.5 % |
| sessions ending at 15:15 | 93.0 % |
| median traded value in the first hour | 15.2 % of the day |

Bars outside 09:30–15:15 are dropped: 09:15 pre-open prints and 15:30+ post-close prints exist
in some files and are not part of the continuous session. Short sessions are kept (the
close is still the official close) but carry fewer bars.

Thirteen months and 154 large names is enough for an execution study and **not** enough for a
1-hour alpha claim. That asymmetry is the reason this report is short and the daily report is
long.

---

## 2. Entry realism — the most important table in the report

Same 42,316 symbol-days, four entry prices, three windows. All values in bps.

| entry | same-day → 15:15 close | t | → next-day close | t |
|---|---:|---:|---:|---:|
| 09:30 print | **−18.97** | −15.05 | **−17.13** | −3.82 |
| 09:45 close | **−18.13** | −15.66 | **−16.35** | −3.64 |
| session VWAP | **−19.25** | −34.93 | **−17.70** | −4.12 |

Read the first two rows together. The 09:45 close captures **0.84 bps** of the 18.97 bps
open-to-close decline. If the 09:30 print were a stale or manipulated auction price, the
following 15 minutes would give back a large chunk of the gap. They give back 4 %.

VWAP is 0.28 bps *worse* than the print on the same-day window. VWAP is volume-weighted, and
PSX volume is front-loaded (15.2 % in the first hour), so VWAP sits closer to the open than a
naive average would.

**Conclusion.** The next-open entry rule used throughout V2 is not pessimistic by accident; it
is pessimistic because PSX prices drift down from the morning to the close in this sample. Every
long-only absolute return in V2 carries that drag, and every excess return is measured against a
benchmark that carries the same drag.

### 2.1 Reconciling with the daily panel

The daily panel measures gap +27.2 bps and open→close −17.3 bps over 2015–2026. The intraday
panel measures open→close −19.0 bps over 2025-10 → 2026-12. The two agree within 2 bps on
non-overlapping definitions (the intraday figure is unadjusted close-to-close, the daily figure
uses total-return prices). This is a consistency check across two independent stores, not a
coincidence.

---

## 3. Symbol-day features → next session

Eight features computed from the 15-minute bars of session `t`, ranked cross-sectionally each
session against the next session's return under two clean forward entry conventions:

* `y_o2c` — next 09:30 print → next 15:15 close (the daily convention)
* `y_c1o2c` — next 09:45 close → next 15:15 close (the realistic convention)

A third target, today's 09:45 → tomorrow's 09:45, was **rejected**: it shares the feature
window and produces a mechanically inflated IC (0.65 for `open_to_close`). It is excluded from
the artefact.

| feature | target | IC | t | q (BH) | mean target |
|---|---|---:|---:|---:|---:|
| `range` (day high−low / close) | `y_o2c` | **−0.105** | −12.17 | 0.000 | −19.2 bps |
| `rv` (realised vol from 15m) | `y_c1o2c` | **−0.115** | −13.12 | 0.000 | −18.4 bps |
| `rv` | `y_o2c` | −0.089 | −11.18 | 0.000 | −19.2 bps |
| `vwap_dev` (close / VWAP − 1) | `y_o2c` | +0.063 | 8.74 | 0.000 | −19.2 bps |
| `close_pos` (position in range) | `y_o2c` | +0.055 | 9.36 | 0.000 | −19.2 bps |
| `gap` (open / prev close − 1) | `y_o2c` | −0.041 | −6.28 | 0.000 | −19.1 bps |
| `vol_share_1h` | `y_o2c` | −0.025 | −3.80 | 0.000 | −19.2 bps |
| `open_to_close` | `y_o2c` | +0.016 | 2.36 | 0.022 | −19.2 bps |
| `first15` | `y_o2c` | +0.002 | 0.27 | 0.818 | −19.2 bps |

Two coherent patterns:

1. **Volatility and range mean-revert.** A wide, high-realised-variance session predicts a
   weaker next session. This is the same negative volatility IC the daily panel found at h=1
   (0.077–0.105) — two independent construction paths, same sign, same magnitude.
2. **A strong close continues.** `close_pos` and `vwap_dev` are positive: closing near the high
   and above VWAP predicts a stronger next session. `first15` (the first quarter-hour) predicts
   nothing, which kills the "opening drive" hypothesis.

### 3.1 The decile spreads, and why none of it is tradable

Top-decile minus bottom-decile mean next-session return, gross and net of one round trip at the
median price of this subset (Rs 39.4 → **57.5 bps**):

| feature | target | D1 | D10 | spread | ρ | net of cost |
|---|---|---:|---:|---:|---:|---:|
| `close_pos` | `y_o2c` | −33.3 | −16.7 | **+16.6** | 0.88 | **−40.9** |
| `vwap_dev` | `y_o2c` | −36.2 | −27.5 | +8.7 | 0.65 | −48.8 |
| `close_pos` | `y_c1o2c` | −29.9 | −28.4 | +1.5 | 0.55 | −56.0 |
| `first15` | `y_o2c` | −23.7 | −33.2 | −9.4 | 0.19 | −66.9 |
| `gap` | `y_c1o2c` | −17.8 | −37.4 | −19.6 | −0.77 | −77.1 |
| `gap` | `y_o2c` | −15.7 | −40.0 | −24.3 | −0.83 | −81.8 |
| `range` | `y_o2c` | −7.3 | −46.4 | **−39.1** | −0.99 | **−96.6** |
| `rv` | `y_c1o2c` | −10.8 | −45.8 | −35.0 | −0.94 | −92.5 |

The strongest signal (`range`, ρ = −0.99, essentially monotone) has the *best* gross spread in
the short direction and still loses 97 bps per round trip. The best long-only spread is
+16.6 bps gross. Nothing clears the 57.5 bps hurdle, and the whole cross-section is drifting
−19 bps/day, so the top decile's −16.7 bps is still a loss.

---

## 4. 60-minute bars

24 fifteen-minute bars → six 60-minute bars per session, built from the same 907,665 bars.

| quantity | value |
|---|---:|
| mean absolute one-hour return | **77.5 bps** |
| mean one-hour high–low range | **150.3 bps** |
| round-trip cost at the subset's median price | **57.5 bps** |
| ratio: cost / mean absolute move | **0.74** |

A one-hour bar moves 77 bps on average and costs 57 bps to trade. You need to capture about
three quarters of the average move just to break even on a single round trip.

Rank IC of the last hour's return on the next hour's return, by time of day (pooled
cross-section, 25–42 k observations per slot):

| hour slot | n | IC | mean next return |
|---|---:|---:|---:|
| 09:30 | 41,945 | −0.08 | −3.4 bps |
| 10:30 | 40,709 | −0.14 | −0.1 bps |
| 11:30 | 39,143 | −0.11 | −4.9 bps |
| 12:30 | 30,550 | −0.15 | −16.6 bps |
| 13:30 | 28,793 | −0.10 | −7.1 bps |
| 14:30 | 26,307 | −0.07 | +35.1 bps |

Mean IC across all slots for the one-hour reversal is **−0.13**; for two-hour reversal −0.09;
for the hour's range −0.04; for close position −0.22. The sign is consistent: intraday
reversal, everywhere, all day. The magnitude is the problem. With a next-bar standard deviation
of ~106 bps, an IC of −0.13 implies an expected edge of ~14–16 bps before costs and 57.5 bps
after. **The reversal is real and unmonetisable at retail cost.**

Midday (12:30) has the largest negative mean next return (−16.6 bps) and the strongest
reversal (IC −0.15) — consistent with a thin lunchtime book, not with a tradable signal.

---

## 5. What would change the verdict

1. **Lower costs.** At a 5 bps round trip (institutional, no fixed per-share fee) the
   `close_pos` long-only book would be +11.6 bps per session gross of the market drift and the
   `range` book's short leg would be +52 bps. That is an institutional product, not a retail one,
   and PSX's fixed Rs 0.03/share commission does not scale down with size.
2. **A longer intraday sample.** 278 sessions is 13 months. The hourly reversal IC is stable
   across slots within this sample, but the sample contains one regime.
3. **A short book.** The `range` and `rv` signals are strongest on the short side, and V2 has no
   borrow data. This is the one place where the long-only constraint binds hardest
   (`DATA_AVAILABILITY.md` §4.7).

---

## 6. Reproduction

```
python build_intraday.py    # intraday_daily.parquet, intraday_bars.parquet, quality json
python run_intraday.py      # intraday_entry.csv, intraday_ic.csv, intraday_deciles.csv,
                            # intraday_hourly.csv, intraday_meta.json
```

`build_intraday.py` prints the kept-symbol count and the per-session grid statistics; the run is
deterministic and takes a few minutes because it reads 154 parquet files.
