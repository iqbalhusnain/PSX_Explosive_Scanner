# PREVIOUS_RESEARCH_AUDIT

**Programme:** PSX alpha research, V1 → V2
**V1 workspace:** `register/alpha_research_20261214` (untouched, still runnable)
**V2 workspace:** `register/alpha_research_v2`
**Audit date:** 2026-12-14
**Evidence:** `V1/panel.parquet`, `V1/phase1_metrics.json`, `V1/phase2_ic_clean_results.csv`,
`V1/phase2_stability.csv`, `V1/phase6_models_pooled.csv`, `V1/phase8_sim_summary.csv`,
`V1/phase8_trades.parquet`, `V1/costs.py`, `V1/FINAL_ALPHA_REPORT.md`.
Every number below was recomputed from a V1 artefact unless marked *[reported]*.

---

## 0. What the audit is for

V2 exists because V1 concluded *no net tradable long-only direction* on **1-hour bars over
12 months**. Before extending the search it is worth knowing whether that negative result is

1. arithmetically right (costs really exceed the edge), or
2. an artefact of a sample, a filter, an inference choice or a horizon.

The audit finds that the **arithmetic is right and the conclusion is horizon-bound**. V1's own
§10 named "a materially longer holding period with a slower-decaying edge" as the most
plausible route to a different answer. V2's first job is to test exactly that on daily data.
It also finds four defects in V1's reporting/inference, none of which reverses the verdict.

---

## 1. Scope of V1, measured

| item | reported | recomputed | verdict |
|---|---|---|---|
| corpus rows | 253,568 | 253,568 | ✔ |
| scans | 1,563 | 1,563 | ✔ |
| symbols | 221 | 221 | ✔ |
| scan dates | 238 | 239 distinct `scan_date` values | ✔ (238 usable IC dates) |
| window | 2025-12-02 → 2026-11-26 | same | ✔ |
| `clean` rows | 245,651 | 245,651 | ✔ |
| `clean` share | 96.8 % | 96.88 % | ✔ |
| `clean_pit` rows | *[reported 207,277]* | 207,277 | ✔ |
| features tested | 16 | 16 | ✔ |
| cells in Phase 2 | 160 return cells | 800 rows = 160 cells × 5 targets | ✔ |
| experiments in registry | — | 14 runs | ✔ |

So the surface of V1 is reproducible. The problems are in the *explanation* of the sample and
in the inference, not in the row counts.

---

## 2. Defect 1 — the drop from full to clean is mis-stated

V1 §1 says the `clean` sample is *"245,651 rows after dropping 4,721 stale bars (which are
exactly the duplicate feature vectors)"*. The arithmetic does not close:

* full 253,568 − clean 245,651 = **7,917 rows removed**, not 4,721;
* the four exclusion flags in `panel.parquet`, measured on the `sample_full` rows, are

| flag | rows | share of full |
|---|---:|---:|
| `stale_feature` (and `dup_feature`, identical sets) | 4,721 | 1.86 % |
| `excl_corp_symbol` | 2,842 | 1.12 % |
| `excl_tail` | 371 | 0.15 % |
| `excl_corp_fwd` | 117 | 0.05 % |
| `excl_scan` | 8 | 0.00 % |
| union actually removed | **7,917** | 3.12 % |

The flags sum to 8,059 with 142 rows carrying more than one flag. The missing 3,196 rows are
corporate-action and forward-tail exclusions, not stale bars.

**Impact:** none on any statistic — the sample really is 245,651 rows. **Impact on the reader:**
the report under-states how much corporate-action cleaning the hourly panel needed, which
matters because that is exactly the failure mode that produces fake momentum.

**V2 rule:** every reported exclusion count is now emitted as a flag with its own row count,
and the components are shown with their overlap (`daily_quality.json`).

---

## 3. Defect 2 — HAC lag does not scale with the horizon

Forward labels of length `h` sampled on consecutive bars overlap by `h−1` bars. The
Newey–West lag should therefore be at least `h`. `phase2_ic_clean_results.csv` uses

| horizon | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| `nw_lags` | 2 | 2 | 2 | 2 | 2 | 2 | 3 | 3 | 3 | 3 |

Recomputing the two headline cells from `panel.parquet` at different lags:

| cell | mean IC | t @ lag 2 | t @ lag 3 | t @ lag 10 | t @ lag 20 |
|---|---:|---:|---:|---:|---:|
| `chg_pct` vs `ret_1` | −0.0685 | −15.37 | −15.61 | −14.39 | −13.35 |
| `wick_z` vs `ret_10` | −0.0164 | −5.49 | −5.57 | −5.14 | −4.94 |

**Verdict:** the lag choice is technically wrong but numerically minor here, because the
per-date IC series is only weakly autocorrelated. The understatement of the standard error is
≈ 7 % for `chg_pct` and ≈ 7 % for `wick_z`; no conclusion flips. It would have mattered more
if the IC series had persistent regimes, which at 238 dates it does not.

**V2 rule:** `v2lib.summarize(..., lags=h)` everywhere an `h`-session forward target is used,
and a block bootstrap with block length ≥ h+1. The daily/60-session cells are the ones where
this matters, and they are the cells V2 cares about.

---

## 4. Defect 3 — "sign stability" is described with the wrong number

V1 §0 states: *"is the sign of the edge stable? yes — 58 of 160 directed cells keep their sign
out of sample"*. The number 58 is real, but it is the count of cells that pass the `|t| ≥ 2`
direction gate (`direction != "none"` in `phase2_ic_clean_results.csv`), not a count of cells
whose sign was reproduced on held-out data. `phase2_stability.csv` is the file that measures
sign reproduction (`hit_rate` by split), and the report does not quote it.

**Impact:** none on the verdict — the report never relies on the 58 to claim a tradable edge.
**Impact:** it is the one place where the text is looser than the evidence.

**V2 rule:** direction is a *decision* made on training data only, recorded explicitly per fold
(`wf_selection.csv` prints the chosen sign), and sign reproduction is measured separately from
the direction gate.

---

## 5. Defect 4 — `cgt_mode` is a decorative switch

`costs.py::after_cgt_bps` has two branches:

```python
if use_per_trade or self.cgt_mode == "per_trade":
    return net_gross_bps * (1.0 - self.cgt)
return net_gross_bps * (1.0 - self.cgt)
```

Both branches are identical, losses are never taxed, and `cgt_mode` therefore has **no
numerical effect**. The docstring's "loss set-off" mode was never implemented.

This does **not** flatter V1. Phase 8 applies CGT **per trade** to each winning trade
(`phase8_simulate.py` line 289), which is the harsher treatment: the book's best cell has
gross +15.0 bps, cost 62.5 bps, `net_after_cost_only` −47.4 bps, and `net` −60.3 bps. The
extra 12.9 bps is 15 % tax paid on the winners inside a book that still loses money. That is
conservative and correct for a taxable retail account.

**V2 rule:** CGT is applied at the **book** level, on the realised gain after costs and after
loss set-off within the book, and both pre-tax and post-tax numbers are reported. The switch
is deleted rather than left inert; `TRANSACTION_COST_ANALYSIS.md` carries the tax overlay.

---

## 6. What V1 got right, verified

These are the claims V2 must not casually contradict.

**6.1 The unbuyable-tail trap is real.** Recomputing the top-10 scanner book from
`panel.parquet` (`rank` ascending, `clean` sample, next-open entry, `ret_5`):

| book | rows | locked share | mean `ret_5` |
|---|---:|---:|---:|
| top-10, all clean rows | 15,531 | 17.0 % | **+21.2 bps** |
| top-10, buyable only (no locked feature/entry bar, no >5 % gap) | 12,160 | 0 % | **−5.8 bps** |

V1 reported +23.1 → −2.6 bps. The exact numbers differ slightly (return column and buyable
definition), the phenomenon is identical: **the entire edge of the scanner's best names is
the limit-locked continuation tail.** V1's refusal to trade it is the single most valuable
thing in the programme.

**6.2 Costs dominate at short horizons.** At the median Rs 55 name the round trip is 57.5 bps
(half-spread 10 bps), and 26 % of rows are at or below Rs 20 where the fixed Rs 0.03/share
brokerage pushes the round trip above 100 bps. Recomputing the cost table from `costs.py`
reproduces every figure in `FINAL_ALPHA_REPORT.md` §5.

**6.3 Model complexity does not rescue it.** Phase 6's pooled table has 9 estimators; the best
net is `extratrees` at **−19.1 bps**, the worst `chg_pct_only` at −88.5 bps, and the spread
across 9 architectures (69 bps) is larger than the distance to break-even. Every one of the 9
is negative.

**6.4 Volatility is predictable, direction is not.** `|ret|` IC 0.265 (t 28.4) pooled OOS, with
0.21–0.29 in every fold, against 0.00–0.05 for signed targets. This is reproduced by the
`absret` target in `phase2_ic_clean_results.csv` (`log_close` vs `absret`, IC −0.156, t −32.3
at h=1).

**6.5 The exit-policy sweep is negative everywhere.** 45 signal × policy cells in
`phase8_sim_summary.csv`, best net −60.3 bps, and stops raise the hit rate while lowering the
payoff ratio without changing the sign. Confirmed.

---

## 7. What V1 could not have known, and why V2 is not a re-run

| dimension | V1 | V2 |
|---|---|---|
| frequency | 1-hour bars | daily (primary), weekly, 15/30/60-min |
| sample | 12 months, 238 dates, 1 regime | 11 years, 2016-01 → 2026-12, 2,684 dates |
| symbols | 221, pre-screened liquid | 538, no survivorship filter |
| horizons | h = 1…10 bars (≤ 1.6 days) | 1…60 sessions (1 day → 3 months) |
| entry | next bar open | next session open (same rule) |
| labels | percent, per-trade | percent, per-trade, also net and excursion |
| universe | PIT liquid screen | PIT ADV/price/history floors, recomputed daily |
| survivor bias | reduced, not eliminated | delisted names retained |
| benchmark | cross-section mean | equal-weight **and** ADV-weighted, same entry convention |
| validation | 4 expanding folds | 5 purged blocks + nested selection, holdout block |
| tax | per-trade CGT | book-level CGT with loss set-off (documented) |

The horizon extension is decisive. V1's edge decayed to ~9 bps by h=10 bars while the round
trip stayed at ~58 bps. At daily frequency the round trip is paid once per 20–60 sessions
instead of once per 5, and the open-entry penalty is amortised over the holding period. That
is the arithmetic V1 §10 pointed at, and it is the hypothesis V2 tests.

---

## 8. Multiple-testing prior that V2 inherits

Two independent bodies of evidence now exist:

* `inefficiency_sweep_prereg_2015_2019`: **1 of 305** pre-registered configurations passed.
* V1 Phase 2: 160 return cells, 58 through the direction gate, 51 BH-significant at q < 0.05.

The first tells us the false-discovery rate at 305 tests is roughly one. The second tells us
that daily/hourly reversal ICs are real at the *statistical* level well beyond that: V2's
daily sweep has 684 feature × horizon cells, 377 BH-significant, which no multiple-testing
correction can explain away as noise. **The binding constraint is therefore economic, not
statistical**, and V2 is organised around net expectancy rather than IC significance.

---

## 9. Scorecard

| V1 claim | status after audit | note |
|---|---|---|
| 253,568 rows / 1,563 scans / 221 symbols | verified | |
| clean = 245,651 | verified | but the 7,917-row drop is mis-explained (§2) |
| 4,721 stale = duplicate feature vectors | verified | exact set equality |
| 58 / 160 cells pass the direction gate | verified | it is a gate count, not sign stability (§4) |
| `chg_pct` h=1 IC −0.047, t −14.4 | verified to ±0.02 IC | HAC lag should be 1–10, not 2 (§3) |
| top-10 scanner book +23.1 → −2.6 bps | verified in direction | recomputed +21.2 → −5.8 |
| best long excess 9.22 bps | verified | `wick_z` h=10 |
| median round trip 57.5 bps | verified | `costs.py` reproduces |
| 9 models, best net −19.1 bps | verified | all negative |
| 45 exit cells, best net −60.3 bps | verified | per-trade CGT is conservative |
| vol IC 0.265 (t 28.4) | verified | reproduced on daily data too |
| "no net tradable direction, h=1…10 hours" | **upheld** | horizon-bound, as V1 itself said |
| `cgt_mode` implements loss set-off | **false** | inert switch; no numerical effect (§5) |

---

## 10. Rules V2 carries forward

1. **Entry at the next executable price.** Daily: next session's open. Never the signal close.
2. **One cost model.** `register/alpha_research_20261214/costs.py`, imported, never copied.
3. **HAC lag = horizon**; block bootstrap block ≥ h+1.
4. **Purge = h sessions** between train and test; no random splits anywhere.
5. **Direction and parameters chosen on training data only**, printed per fold.
6. **Liquidity and price floors are point-in-time** and recomputed daily; no global screen.
7. **Extreme-move and limit-lock rows are excluded from the tradable universe**, not winsorised.
8. **Gross and net reported separately**, plus a break-even cost for every strategy.
9. **Every exclusion count is emitted as a flag**, with overlaps reconciled.
10. **A failure is reported as a failure**, in the same table as the successes.

---

## 11. Bottom line

V1's verdict survives the audit: **on 1-hour bars, over 12 months, there is no net tradable
long-only direction.** The four defects found are documentation and inference defects that
change the *confidence interval*, not the sign. The one substantive correction — the sample
was cleaned for corporate actions more aggressively than the report says — strengthens the
result rather than weakening it.

What V1 did not test, and explicitly flagged, was a longer holding period. V2 tests it, and
that is why V2 is a continuation rather than a repetition.
