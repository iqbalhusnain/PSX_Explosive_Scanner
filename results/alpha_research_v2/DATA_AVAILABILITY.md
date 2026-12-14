# DATA_AVAILABILITY

**Programme:** PSX alpha research V2
**Audit date:** 2026-12-14
**Sources:** `<DAILY_DATA_DIR>` (daily), `<INTRADAY_DATA_DIR>`
(15-minute), `<SECTOR_JSON>` (sector map)
**Artefacts:** `data_availability.json`, `daily_quality.json`, `daily_quality.csv`,
`daily_calendar.csv`, `universe_width.csv`, `intraday_completeness.csv`,
`intraday_files.csv`, `daily_unadjusted_events.csv`
**Scripts:** `ab_data_availability.py`, `build_daily.py`, `build_features.py`

Every number below is computed from the store, not quoted from a vendor.

---

## 0. Executive summary

| question | answer |
|---|---|
| Is there enough daily history? | **Yes.** 538 symbols, 954,085 rows, 2,934 sessions, 2015-01-01 → 2026-12-11. |
| Is it clean enough to measure daily alpha? | **Yes, with a documented list of defects** (§4). |
| Is it free of survivorship bias? | **No.** Only 4 of 538 symbols stop trading before 2026 (§3.4). This is the largest single caveat in the programme. |
| Is there a usable index benchmark? | **No.** No KSE-100, no sector indices, no index membership history. Benchmarks are built from the panel itself (§6). |
| Is the intraday store usable for alpha research? | **Marginally.** 15-minute bars for ~154 liquid names over ~13 months, with a ragged session grid (§5). It supports an execution/entry study, not a powered alpha test. |
| Does the reported open behave like an executable price? | **Not consistently.** The next open is systematically rich by ~27 bps, and the open→close drift is −17 bps (§7). This depresses every long-only absolute return in V2. |
| Are dividends available? | **Only inside `Adj Close`.** No separate cash-dividend table, so dividend timing and withholding cannot be modelled per event (§4.6). |

The rest of this document justifies each line.

---

## 1. The daily store

### 1.1 Inventory

| item | value |
|---|---:|
| parquet files in store | 554 |
| files usable after validation | **538** |
| total rows | **954,085** |
| duplicate `(symbol, date)` rows | **0** |
| trading sessions (dates with ≥ 100 symbols) | **2,934** |
| first date | 2015-01-01 |
| last date | 2026-12-11 |
| thin dates dropped (< 100 symbols) | 23 |
| median bars per symbol | 2,069 |
| mean / min / max bars per symbol | 1,773 / 6 / 2,931 |

The 16 unusable files are empty or contain no session with a positive price. They are listed in
`daily_quality.csv` with a reason code and are not silently dropped.

### 1.2 Schema and what each column actually is

This matters because the store has four different price notions and it is easy to pick the
wrong one.

| column | definition, verified | use in V2 |
|---|---|---|
| `Raw Close/Open/High/Low` | the actual traded price on the day | cost model (price level, tick size), circuit-limit checks, liquidity floors |
| `Close/Open/High/Low` | **split-adjusted** price, continuous across splits | intermediate only |
| `Adj Close` | split **and dividend** adjusted (total return) | **all return targets** |
| `Adj Factor` | `Raw Close / Close` ratio, i.e. the split factor | reconstructing the adjustment basis |
| `Volume` | share volume, **not** split-adjusted | ADV, participation limits after multiplying by `Adj Factor` |
| `Gap Sessions` | sessions since the previous bar for that symbol | suspension detection |

Verified identities on all 954,085 rows:

* `Close == Raw Close × Adj Factor` — exact to float precision on **100.00 %** of rows
  (max relative error < 1e-6). `Adj Factor` is a split factor, nothing else.
* `Adj Close == Close` on **42.76 %** of rows. The remaining rows carry a cumulative dividend
  adjustment, median absolute gap Rs 1.5, p99 Rs 354.
* `Adj Close/Raw Close` is therefore *not* `Adj Factor`; it is the total-return factor.

**Consequence.** `Adj Factor` must not be used to build dividend-adjusted returns, and
`Close` must not be used when a dividend falls inside the holding window. V2 derives
`ret = Adj Close_t / Adj Close_{t-1} − 1` and reconstructs an adjusted open with

```
adj_open = Raw Open × (Adj Close / Close)
```

so that entry and exit share one basis. The adjustment factor is time-varying but is applied
identically to open, high, low and close on each date, which preserves the intraday geometry.

### 1.3 The split that motivated the choice

LUCK, 5:1 split effective 2025-04-10:

| date | `Raw Close` | `Close` | `Adj Close` | `Adj Factor` |
|---|---:|---:|---:|---:|
| 2025-04-08 | 1,574.15 | 314.83 | 312.19 | 0.20 |
| 2025-04-09 | 1,560.98 | 312.20 | 309.58 | 0.20 |
| 2025-04-10 | 320.37 | 320.37 | 317.68 | 1.00 |
| 2025-04-11 | 320.59 | 320.59 | 317.90 | 1.00 |

A return computed on `Raw Close` records **−79.5 %**; on `Adj Close` it records **+1.0 %**.
Any feature or target built on raw prices would treat this as the single largest crash in the
sample. This is why the whole programme runs on `Adj Close`.

### 1.4 Split-adjustment audit

| item | value |
|---|---:|
| rows with `Adj Factor ≠ 1` | 84,188 (8.82 %) |
| symbols containing at least one split | 65 |
| unadjusted extreme events (> 25 % overnight, pre-adjustment) | 286 |
| symbols containing those events | 88 |
| events consistent with a simple split fraction (`1/2`, `1/3`, `1/5`, `2/3`, …) | 6 |
| symbols with chronic extreme behaviour (≥ 2 such events) | 82 |

Only 6 of 286 extreme raw moves look like clean split ratios. The other 280 are either genuine
price moves on Rs 1–2 names or data errors. After the Rs 10 price floor and the 25 % extreme-row
flag, **0.003 %** of eligible rows carry an absolute return above 25 %. The residual risk is
therefore concentrated in names V2 excludes.

### 1.5 Suspensions and gaps

`Gap Sessions` counts calendar sessions missing between consecutive bars for a symbol.

| item | value |
|---|---:|
| rows preceded by a gap > 1 session | 36,857 (3.86 %) |
| maximum gap | 2,333 sessions (≈ 9 years; a dormant ticker) |

Forward returns computed across a suspension are not tradable — you cannot sell into a halt.
Measured on the eligible panel, the share of rows whose **forward** window contains a gap is:

| horizon | rows with a gap inside the window |
|---|---:|
| `h=1` | 0.13 % |
| `h=5` | 0.60 % |
| `h=20` | 2.24 % |
| `h=60` | 6.27 % |

V2's primary books **retain** these rows, because the gap is not knowable at signal time and
dropping it after the fact would condition the sample on survival. Instead the exposure is
quantified: `check_gap_windows.py` re-runs the headline `h=60` books with gap-affected rows
removed (`gap_sensitivity.csv`). The effect is small and does not flip a conclusion:

| book (`h=60`) | cohort net as published | with gap rows removed |
|---|---:|---:|
| `donch`, top 10 | 524.7 bps | 495.3 bps |
| `mom_20`, top 20 | 539.8 bps | 519.7 bps |
| `lowvol`, top 10 | 509.2 bps | 474.9 bps |

So suspension-contaminated exits account for ~3–7 % of the headline `h=60` P&L. The number is
printed rather than hidden.

---

## 2. The calendar

| item | value |
|---|---:|
| sessions in calendar (≥ 100 symbols) | 2,934 |
| sessions 2015 / 2016 / 2017 | 246 / 246 / 247 |
| sessions 2018 / 2019 / 2020 | 246 / 245 / 251 |
| sessions 2021 / 2022 / 2023 | 246 / 248 / 244 |
| sessions 2024 / 2025 / 2026 (to 12-11) | 244 / 246 / 225 |

A PSX year has ~245 sessions; every full year is within ±6 of that. 2020 has 251 because of the
COVID-era floor and the removal of some holidays. 2026 is partial by construction.

The calendar is *derived from the panel* (dates with ≥ 100 symbols), not from an exchange
holiday file. This is deliberate: a date on which only 30 symbols have a bar is either a
holiday-like half session or a data outage, and in both cases it should not anchor a 1-day
horizon. Dropping 23 such dates changes the session count by 0.8 % and shrinks the measured
one-day variance; it does not change any conclusion.

**Convention used throughout:** a signal formed at the close of session `t` is executed at the
open of session `t+1`. "1-day horizon" means `t+1` open → `t+1` close (`h=1`), and
"`h`-session horizon" means `t+1` open → close of `t+h`. Nothing uses the signal close as an
entry.

---

## 3. Coverage, universe and the survivorship problem

### 3.1 Panel width

| year | distinct symbols | rows |
|---|---:|---:|
| 2015 | 399 | 70,420 |
| 2016 | 387 | 72,064 |
| 2017 | 390 | 73,809 |
| 2018 | 394 | 70,609 |
| 2019 | 395 | 66,402 |
| 2020 | 401 | 75,511 |
| 2021 | 408 | 79,174 |
| 2022 | 413 | 75,515 |
| 2023 | 410 | 73,402 |
| 2024 | 440 | 90,262 |
| 2025 | 444 | 103,950 |
| 2026 | 534 | 102,967 |

### 3.2 Point-in-time investable universe

Eligibility is recomputed **every day**, not once:

| rule | value |
|---|---|
| history | ≥ 250 bars (`bar_no ≥ 250`) |
| liquidity | 20-session average daily value ≥ Rs 10 m |
| price | `Raw Close ≥ Rs 10` |
| trading | volume > 0 |

Resulting width (ADV ≥ Rs 10 m, price ≥ Rs 10), by year:

| 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 156 | 176 | 141 | 127 | 153 | 176 | 127 | 152 | 186 | 262 | 282 |

The eligible panel used for research contains **264,947 rows across 2,684 dates and 335
symbols**, with a median of **91 names per date** (min 20, max 194). The 2025–2026 expansion is
not a market expansion: it is the store's current-symbol snapshot reaching backwards (§3.4).

### 3.3 Quality of the eligible panel

| item | eligible panel | all rows |
|---|---:|---:|
| median price | Rs 72 | Rs 33 |
| median ADV | Rs 53.2 m | Rs 1.51 m |
| rows priced ≤ Rs 20 | 15.2 % | 37.7 % |
| zero-volume rows | 0.00 % | 0.035 % |
| next open not buyable (`≥ +7.5 %` or `≤ 0`) | 0.42 % | — |
| eligible `|ret|` > 25 % | 0.003 % | — |

The Rs 10 floor does most of the data cleaning. 21.9 % of all raw rows are below Rs 10, and the
unadjusted-move problem is concentrated there: the limit is 7.5 % or Rs 1, whichever is
greater, so a Rs 1.50 stock can legally move 66 % in a day. The ADV floor then removes the
remaining thin names: 15.2 % of eligible rows are still priced at or below Rs 20, which is why
the cost model's fixed Rs 0.03/share brokerage matters (see `TRANSACTION_COST_ANALYSIS.md`).

### 3.4 Survivorship bias — the honest version

This is the one place where V2's data falls short of the brief.

| item | value |
|---|---:|
| symbols whose last bar is before 2026 | **4** (2 in 2024, 2 in 2025) |
| symbols whose first bar is in 2026 | 92 |
| symbols whose first bar is after 2015-06 | 139 |
| symbols still trading into 2026-Q4 | 516 |

A current-symbol snapshot backfilled to 2015 will show almost no deaths, and that is exactly
what is observed. The real PSX lost dozens of listings over this window to delisting,
suspension and merger. Those names are mostly absent here.

**What this does to the results:**

* Cross-sectional *rankings* (which names are in the top decile today) are much less affected
  than absolute returns, because a missing dead name rarely changes the ordering of the
  survivors that are present.
* Absolute and long-only return levels are **upward biased**, most severely for the
  buy-and-hold style strategies (`mom_60`, `donch`) whose winners are the names that survived.
* Benchmarks built from the same panel inherit the same bias, so **excess** return over the
  internal benchmark is the least-contaminated quantity in the programme.
* Any strategy that trades small, distressed or newly listed names is the most exposed.

V2 therefore reports every headline number three ways — absolute net, excess over the
equal-weight universe, excess over the ADV-weighted universe — and treats only the two excess
columns as evidence about skill. Where the three disagree, the excess columns win. This is
stated again in `FINAL_ALPHA_REPORT_V2.md`; it is not a footnote.

---

## 4. Documented defects

### 4.1 Unadjusted extreme moves — 286 events in 88 symbols
Handled by: split adjustment on `Close`/`Adj Close`, `extreme_move` flag at 25 %, Rs 10 floor,
exclusion from the tradable universe. Residual: 0.003 % of eligible rows.

### 4.2 Limit locks — the unbuyable tail
A signal formed at the close cannot be bought if the next open gaps to the +7.5 % circuit.
Measured on eligible rows, `entry_unbuyable` is **0.42 %** of rows. That sounds small, but it is
concentrated exactly where momentum scores rank highest, which is why V1's scanner edge
collapsed from +23.1 to −2.6 bps when the locked names were removed. V2 keeps the flag and
drops those rows from every book.

### 4.3 Zero-volume and flat bars
Zero-volume rows are **excluded** by the eligibility rule; on all rows they are 0.035 %, and in
the eligible panel they are 0.00 %. Separately, **0.47 %** of eligible rows have
`Open == High == Low == Close` (a bar with no intraday range). These are not zero-volume, so
they are not removed by the eligibility rule, and they are **not excluded** from the research
panel: the official close is still a valid valuation price, and excluding a no-range day would
select against quiet names. The cost of keeping them is confined to *entry realism* (you cannot
buy a range-less bar at a better price than its single print), and that is handled by the
intraday study rather than by deletion.

### 4.4 Duplicate bars
Zero duplicate `(symbol, date)` rows. The store was already deduplicated upstream; V2 asserts
this on every build and fails loudly if it changes.

### 4.5 Half sessions and holiday effects
23 dates with < 100 symbols were dropped from the calendar. No further thin-date flag is applied:
what remains is a normal exchange calendar (§2), and strategies that rebalance on the first or
last session of a week should be aware that PSX holiday clustering is not uniform across years.

### 4.6 Dividends
There is **no cash-dividend table**. Dividends exist only as the difference between `Adj Close`
and `Close`, which is enough to make total returns correct but not enough to:

* date the ex-dividend cash flow for a taxable account,
* apply the 15 % dividend withholding separately from capital gains,
* build a dividend-yield or dividend-growth factor.

`TRANSACTION_COST_ANALYSIS.md` therefore treats withholding as an overlay on the total-return
series rather than a per-event cash flow. This is a modelling approximation, not a data error.

### 4.7 No short-sale data
No borrow availability, no borrow cost, no short interest. Long-short books in this programme
are therefore **diagnostic only** and are never presented as tradable. The walk-forward is
long-only, with the inverse sign tested as a *long-only* bottom-decile book, not as a short.

---

## 5. The intraday store

### 5.1 Inventory

| item | value |
|---|---:|
| parquet files | 529 |
| total bars | 2,112,026 |
| bar interval | **15 minutes** (5,677 of 5,933 LUCK deltas are exactly 15 min) |
| session clock | 09:30 → 15:30 PKT, start-stamped (`09:30`, `09:45`, …) |
| first bar | 2025-10-20 09:30 |
| last bar | 2026-12-14 15:15 |
| sessions per symbol (median / min / max) | 279 / 1 / 281 |
| files starting at 09:30 | 523 of 529 |

### 5.2 The grid is ragged, not fixed

A 15-minute bar should exist for all 24 slots of a 6-hour session. It does not:

| item | value |
|---|---:|
| sessions with exactly 24 bars | 19.8 % |
| median share of sessions with 22–26 bars, per file | 24.9 % |
| files with ≥ 60 % of sessions in 22–26 bars and ≥ 200 sessions | **154** |
| bars in those 154 files | 940,605 |
| best individual symbol (FFC) | 73.7 % full sessions |

Two distinct causes, both visible in LUCK:

1. **Genuine low liquidity.** Illiquid names have no trade in many 15-minute buckets, so the bar
   is simply absent. LUCK has 27 sessions with 14 bars and 10 with 18–21, and 44 with 26
   (extra 09:15 pre-open and 15:30 bars).
2. **Short sessions.** Early closes and the first days of the sample produce 13–15 bar sessions.

**Consequence for research.** The intraday panel must be built as a *filtered* panel: restrict
to the ~154 names with dense grids, forward-fill nothing, and treat a missing bar as "no
tradable price" rather than imputing. The resulting study covers ~940 k bars, ~13 months, and
~150 names — enough to measure execution slippage and entry convention, **not** enough to
establish a 1-hour alpha with the same rigour as the daily work. This is stated in
`INTRADAY_ALPHA_REPORT.md` before any result is shown.

### 5.3 What the intraday store can and cannot answer

| question | feasible? |
|---|---|
| Does the reported open fill at a tradable price? | **yes** — first 15-minute bar gives a realistic open proxy |
| Is the open→close drift real intraday, or an artifact? | **yes** |
| Do daily signals survive to an intraday execution? | **yes**, for the 154 dense names |
| Is there a 15/30/60-minute momentum or reversal edge? | **weakly** — 13 months is 2–3 regimes |
| Can a 1-hour V1-style strategy be validated out of sample? | **no** — V1 already consumed the overlap |

---

## 6. Missing data and how the programme works around it

| missing item | consequence | V2 workaround |
|---|---|---|
| KSE-100 / KMI-30 index history | no official benchmark | equal-weight and ADV-weighted universe benchmarks, built on the **same entry convention** |
| sector index history | sector rotation cannot be tested against an index | sector-neutral books built from `sym_sector.json` (574 entries, 100 % coverage of the 538 kept symbols) |
| index membership history | cannot reconstruct KSE-100 constituents point-in-time | none; sector and size buckets are used instead |
| free float | market-cap weights cannot be computed | ADV weights used as a liquidity proxy |
| borrow / short data | no tradable short book | long-only; short side is a diagnostic bottom book |
| order book / tick data | no queue position, no spread measurement per name | half-spread fixed at 10 bps, varied 5–40 bps in sensitivity |
| dividend cash table | withholding cannot be applied per event | 15 % overlay on total return |
| corporate-action announcement dates | cannot separate "known" from "announced" | `Adj Factor` change dates are detected and the surrounding rows excluded |
| trading-halt calendar | cannot exclude halt days precisely | `Gap Sessions` inside the forward window is used instead |

### 6.1 The benchmark is built, not borrowed

Two series are produced from the eligible cross-section each date, both using the identical
`t+1` open → `t+h` close window as the strategies:

* **equal-weight universe** — mean forward return of every eligible name that day;
* **ADV-weighted universe** — same, weighted by 20-session ADV.

Over the full sample the equal-weight book compounds **961.5 %** (24.83 % p.a.) and the
ADV-weighted book **1,050 %** (25.78 % p.a.) on a close-to-close basis. On the *entry
convention used by the strategies* (next open) they are far lower (see §7), which is precisely
why excess return is the only fair comparison.

---

## 7. The entry-convention finding

Measured on 264,939 eligible rows:

| quantity | mean |
|---|---:|
| close(`t`) → open(`t+1`) gap | **+27.18 bps** |
| open(`t+1`) → close(`t+1`) | **−17.25 bps** |
| close(`t`) → close(`t+1`) | +11.28 bps |

The identity holds: +27.18 − 17.25 ≈ +11.28 (small cross-product term). The pattern is present in
every ADV quartile:

| ADV quartile | median ADV | gap | open→close | close→close |
|---|---:|---:|---:|---:|
| q1 (low) | Rs 14.9 m | +25.1 | −14.5 | +10.7 |
| q2 | Rs 34.1 m | +26.4 | −17.4 | +10.7 |
| q3 | Rs 87.1 m | +27.2 | −18.4 | +10.1 |
| q4 (high) | Rs 285.0 m | +30.0 | −18.7 | +13.7 |

Supporting evidence that the reported open is not a clean auction price:

| event | probability |
|---|---:|
| `Open == High` | 14.1 % |
| `Open == Low` | 10.9 % |
| `Close == High` | 3.7 % |
| `Close == Low` | 2.0 % |

An open that is the session high or low one time in eight is behaving like the first *print*
rather than the result of a call auction.

**Why this matters more than any single alpha.** A long-only strategy that buys at the next open
pays a ~27 bps entry tax every time it trades. Annualised over the sample, the same-convention
universe benchmark is ≈ **−37 %/yr** at `h=1`, +1.4 % at `h=5`, +13.6 % at `h=20`, +14.4 % at
`h=60`. High-turnover strategies are therefore penalised twice: once by the round-trip cost and
once by the entry gap. Every V2 result is reported on this convention, and every excess figure
is measured against a benchmark that pays the same tax.

`INTRADAY_ALPHA_REPORT.md` tests the assumption directly on 15-minute bars: buy at the first
15-minute close instead of the daily open, and measure how much of the 27 bps survives.

---

## 8. Reproduction and file manifest

| artefact | contents |
|---|---|
| `data_availability.json` | store-level inventory, first/last dates, symbol counts |
| `daily_quality.json` | every defect count in §4, plus overlap reconciliation |
| `daily_quality.csv` | per-symbol rows, first/last date, zero-volume count, extreme count |
| `daily_calendar.csv` | the 2,934-session calendar with symbol count per date |
| `daily_unadjusted_events.csv` | the 286 extreme events with symbol, date, raw and adjusted move |
| `universe_width.csv` | universe width by year × ADV floor × price floor |
| `intraday_files.csv` | per-symbol bars, start, end, sessions |
| `intraday_completeness.csv` | per-symbol session grid completeness (`share22_26`, `full24`) |

Rebuild from scratch:

```
python ab_data_availability.py     # store inventory
python build_daily.py              # daily_panel.parquet + quality + calendar
python build_features.py           # daily_research.parquet + feature_list.json
```

All three are deterministic, print their row counts, and write a JSON sidecar so a later run can
be diffed against this document.

---

## 9. What this data can and cannot support

**Can support**

* Point-in-time cross-sectional daily research on 127–282 liquid names per day, 2016–2026.
* Long-only portfolio simulation with realistic costs, entry at the next open, and a same-basis
  benchmark.
* Volatility and range prediction, which is the one signal family where the data is rich.
* A 13-month, ~154-name intraday execution study.

**Cannot support**

* Unbiased estimates of absolute long-only return, because dead names are missing.
* Any claim about shorting.
* Index-relative or sector-relative claims against an official index.
* Tick-level or intraday-microstructure claims beyond the 15-minute grid.
* Dividend-tax modelling per event.

Everything downstream in V2 is written knowing these limits, and the final report states them
next to the numbers rather than in an appendix.
