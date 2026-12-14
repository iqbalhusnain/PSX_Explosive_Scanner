# PAPER_TRADING_PROTOCOL

**Status: PRE-REGISTERED — NOT APPROVED FOR LIVE CAPITAL. NO LIVE ORDERS ARE AUTHORISED.**

This document freezes the prospective test before any paper data is observed. Its purpose is to prevent
post-hoc selection, early stopping for profitability, or silent changes to the rule after results arrive.
All 2015–2026 data is development data; the paper-trading period is the first genuinely prospective evidence.

---

## 1. Candidate and scope

- **Single frozen candidate:** `CONT_W30_X60_MONTHLY` from `configs/frozen_candidates.json`.
  It is the least-negative factor-alpha continuous candidate in development data, not a validated strategy.
  The nested walk-forward already disqualifies it (pooled excess t < 0 and factor alpha t < 0); paper trading
  nevertheless proceeds with the same rule for the full 126 sessions, and the disqualification is recorded as
  the expected outcome. This is a prospective falsification test, not a confidence-building exercise.
- **No optimisation during the test.** No parameter, filter, cost assumption or benchmark may be changed.
- **No live orders, no broker automation, no capital deployment** without a separate explicit written authorisation.

## 2. Universe (point-in-time, no survivorship repair)

A symbol is eligible on signal date `t` if all of the following hold:

- at least 250 prior daily bars;
- `adv20_rs_m >= 25` (Rs 25m median daily value traded);
- `Raw Close >= 20` and strictly positive traded volume;
- not flagged `extreme_move`;
- next session's `adj_open` is not locked (not `>= 1.075 x adj_close`, not `<= 0`, not suspended).

Symbols that stop trading during the test remain in the benchmark until their last bar; their absence from the
tradable book is logged, never silently dropped from performance.

## 3. Signal, entry, exit

- Signal observed on completed candle `t`: cross-sectional rank of `donch_pos_252` (higher is stronger).
- **Entry:** top 30 eligible names at the first liquid session of each month, filled at `t+1` open.
- **Exit:** rank falls below 60 for 3 consecutive signal dates, or `donch_pos_252 < 0.25`, with no maximum hold;
  minimum hold 20 sessions before a rank exit. Fills at `t+1` open.
- **Rebalance:** monthly; at most half the book may be replaced at any review; entries that fail the price lock are
  skipped, not replaced by the next-ranked name.
- **Sizing:** equal weight across the target 30 names; no leverage; cash earns 0.

## 4. Costs and execution logging

- V1 `costs.py` model with a 10 bps base half-spread is the primary accounting. Parallel 20 bps and 40 bps
  half-spread versions are computed from the same fills as stress cases.
- One-way cost is charged on every executed buy and sell. No hypothetical round trip on untouched holdings.
- Annual CGT uses realised-loss set-off at 15%; tax is allocated to winners pro-rata.
- For every order record: signal date, rank, intended fill date, actual fill date, symbol, intended price,
  actual price, shares, notional, one-way bps, rejection reason, and partial-fill flag.
- Gaps, halts and limit locks are recorded even when no fill occurs.

## 5. Benchmarks and statistics

Reported every session and at the end:

- net daily return and NAV;
- equal-weight and ADV-weight eligible-universe returns over identical dates;
- daily factor regression on EW market, ADVW market, size, low-volatility, momentum, Donchian and liquidity spreads;
- net expectancy, benchmark excess, factor alpha, Sharpe, Sortino, daily max drawdown, turnover, realised cost,
  break-even cost per leg, 95% block-bootstrap CI, and Newey–West effective sample size.

Factor-adjusted return is not benchmark-relative return; both are reported separately.

## 6. Stopping rule and decision gates

- **Run all 126 sessions regardless of P&L.** No early stopping for profitability, no extension after a loss.
- A single interim check at session 63 is permitted only for data-quality and cost-model reconciliation,
  not for performance-based decisions.
- **Go-live gate (all must hold, and still requires separate written approval):**
  1. prospective net excess t > 2 with a positive 95% CI;
  2. prospective factor-alpha t > 2 with a positive intercept;
  3. daily max drawdown < 20%;
  4. realised one-way costs within 20% of the V1 model;
  5. at least 100 executed round trips for a credible cost estimate;
  6. no unexplained data gaps or survivorship changes in the log.

Failure of any gate means the strategy is retired, not re-optimised on the new data.

## 7. Reproducibility

- Freeze the input snapshot hash, config hash and script commit before session 1.
- Store raw daily bars, signals, orders, fills, NAV and cost logs under `paper_trading/`, never overwriting prior days.
- Regenerate every reported number from those logs using `tests/test_v3_research.py` plus the V3 scripts.

---

**Authorisation statement:** this protocol authorises paper trading only. Live orders require explicit,
separate, written authorisation from the portfolio owner.
