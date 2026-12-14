# TRANSACTION_COST_ANALYSIS

**Single source of truth:** `<V1_RESEARCH_DIR>\costs.py`
(imported by `v2lib.py` via `importlib`; V2 does not redefine costs).

**Default spread assumption:** 10 bps half-spread (`HALF_SPREAD_BPS = 10.0`), applied to both
entry and exit (round trip = 2 × half-spread + 2 × commission-side). This is the *base* case,
not a best case.

---

## 1. Cost model (per side, bps of notional unless fixed)

| component | value | note |
|---|---:|---|
| brokerage (price > Rs 10) | 15 bps | `brokerage_bps(100)` |
| brokerage (price ≤ Rs 10) | Rs 0.03/share fixed | becomes very large on cheap stocks |
| sales tax on brokerage | 15 % | applied to brokerage only |
| other per-side (exchange/CDC/regulatory) | ~1 bps | modelled as 1 bps |
| half-spread | 10 bps default | sensitivity 10 / 20 / 40 bps |
| impact / slippage | 0 in base | must be added for large tickets; see §5 |

Round trip (bps) = `2 * ((brokerage + sales_tax_on_brokerage) + other + half_spread)`.

The implementation is a step function of raw price (`costs.py:round_trip_bps`). V2 uses the
raw (unadjusted) close as the price input for cost, which is conservative when a split-adjusted
close would be lower.

---

## 2. Round-trip cost by price (base / stress)

| raw price | half-spread 10 | half-spread 20 | half-spread 40 | notes |
|---:|---:|---:|---:|---|
| Rs 5 | **161.0 bps** | 181.0 | 221.0 | fixed Rs 0.03/share dominates |
| Rs 10 | **92.0 bps** | 112.0 | 152.0 | boundary case |
| Rs 15 | **69.0 bps** | 89.0 | 129.0 | |
| Rs 20 | **57.5 bps** | 77.5 | 117.5 | |
| Rs 50 | **57.5 bps** | 77.5 | 117.5 | |
| Rs 100 | **57.5 bps** | 77.5 | 117.5 | |
| Rs 500 | **57.5 bps** | 77.5 | 117.5 | brokerage-rate regime |

The ≥ Rs 20 plateau is **57.5 bps** per round trip at the default spread. Median eligible
daily price is ~Rs 70, median weekly Rs 71, median monthly Rs 71 — so the representative
cost is 57.5 bps, with a fat cheap-stock tail.

**Cost by ADV/liquidity (empirical, from daily cohort books):** median cost_bps in portfolio
books is 58–61 bps (see `port_results.csv` `cost_bps` column). The small dispersion confirms
most selected names sit on the ≥Rs 20 plateau; the ~3 bps uplift over 57.5 reflects occasional
cheaper names entering top-10 books.

---

## 3. Break-even horizons (gross edge required)

A strategy breaks even when `gross_bps_per_trade >= round_trip_bps`. Using 57.5 bps:

| holding / rebalance | gross needed per trade | annualised gross needed (approx., 252/d days) | observed best gross (daily books) | verdict |
|---|---:|---:|---:|---|
| 1 day | 57.5 bps | impossible (compounds to ruin) | **−4.6 bps** (best of 32) | impossible |
| 5 days | 57.5 bps | ~29 % | **+33.7 bps** | fails (and net negative) |
| 20 days | 57.5 bps | ~7.2 % | +228.6 bps | clears cost, but only 2/32 beat benchmark |
| 60 days | 57.5 bps | ~2.4 % | +769.7 bps | clears cost; 20/32 beat benchmark |

The break-even column in `port_results.csv` is exactly the gross bps (it equals the gross
return of the book) and is reported in every portfolio table. No 1-day or 5-day configuration
has a positive break-even margin.

---

## 4. Turnover sensitivity

Annual cost drag ≈ `round_trip_bps × turnovers_per_year / 100` (in % points).

| rebalance | turnovers/year | drag @ 57.5 bps | drag @ 77.5 bps | drag @ 117.5 bps |
|---|---:|---:|---:|---:|
| daily (h=1) | 504 | **290 %** | 391 % | 592 % |
| weekly (h=5) | 100.8 | **58 %** | 78 % | 118 % |
| monthly (h=20) | 25.2 | **14.5 %** | 19.5 % | 29.6 % |
| quarterly (h=60) | 8.4 | **4.8 %** | 6.5 % | 9.9 % |
| monthly calendar | 12 | 6.9 % | 9.3 % | 14.1 % |

This is why the whole daily programme collapses at short horizons: at h=1 the cost drag alone
is 290 %/year before the signal is even wrong. Even a perfect 20 bps/day edge is annihilated.

---

## 5. Slippage, impact, and capacity

The base model assumes **zero market impact** beyond the half-spread. That is only defensible
for small tickets in liquid names. Realistic add-ons:

| effect | assumption | when it matters |
|---|---:|---|
| spread crossing | 10 bps half-spread (base) | always; 20–40 bps in stress |
| market impact | not modelled | orders > ~5–10 % of ADV |
| participation limit | not enforced in backtest | capacity ceiling |
| partial fill / unfilled | not modelled | illiquid names, limit moves |
| price-limit lock | entry blocked when next open ≥ +7.5 % / ≤ 0 | enforced (`entry_unbuyable`) |
| gap through stop | not applicable (no stops modelled) | — |
| suspension / halt | forward window may include halted days | retained; 6.27 % of h=60 windows (`gap_sensitivity.csv`) |

Capacity (rule-of-thumb): at 10 % participation of ADV, a Rs 10m-ADV name supports ~Rs 1m
per day; a 10-name book with median ADV ~Rs 22m and daily rebalance implies ~Rs 22m gross
capacity before impact dominates. At h=60 rebalancing this is far less binding.

`gap_sensitivity.csv` (honest execution attrition): gap-affected forward windows are 0.13 %
(h=1), 0.60 % (h=5), 2.24 % (h=20), 6.27 % (h=60). Dropping them moves h=60 cohort net from
524.7 → 495.3 bps (donch) and 509.2 → 474.9 bps (lowvol) — material but not decisive.

---

## 6. Taxes and the `cgt_mode` note

- **Sales tax on brokerage** is included (15 % of brokerage, every trade). This is a
  transaction tax, not capital-gains tax.
- **Capital gains tax (CGT) overlay**: modelled as `net = gross * 0.85` on winners (15 % CGT
  approximation). Applied as a post-hoc overlay, not inside `costs.py`.
  - `mom_20` h=60 n=10: 709.6 bps net-of-costs → **~603.2 bps** after CGT overlay.
  - `donch` h=60 n=20: 626.4 → **~532.5 bps**.
- **`cgt_mode` is numerically inert in V1/V2 code paths.** The field exists in config but the
  cost function does not branch on it; CGT is handled only by the explicit overlay above.
  This is recorded so the result is not misread as "CGT-modelled inside the backtest".

Dividends: `Adj Close` is total-return (dividend-adjusted) while `Close`/`Raw Close` are
split-adjusted only (see `DATA_AVAILABILITY.md` §2). Total-return targets therefore include
dividend reinvestment mechanically; the cash dividend tax treatment is *not* modelled
separately (the 15 % overlay is the coarse proxy).

---

## 7. Net-of-realistic-costs conclusion

| horizon | representative round trip | best gross | best net | best net after 15% CGT overlay | clear? |
|---:|---:|---:|---:|---:|---|
| 1 day | 57.5 bps | −4.6 bps | −64.5 bps | n/a (negative) | **no** |
| 5 days | 57.5 bps | +33.7 bps | −25.2 bps | n/a | **no** |
| 20 days | 57.5 bps | +228.6 bps | +169.8 bps | ~144 bps | gross yes, excess barely |
| 60 days | 57.5 bps | +769.7 bps | +709.6 bps | ~603 bps | **yes, but slow & unproven OOS** |

At the realistic 20 bps half-spread stress (77.5 bps RT) the 20-day edge nearly vanishes; at
40 bps half-spread (117.5 bps RT) even the 60-day edge is halved. The only horizon that
survives realistic cost stress is 60 days — which is exactly where the walk-forward evidence
is weakest.
