# V3.4 Engine Assumptions

## Execution and accounting

- Signals are formed after the close of session `t`; orders execute at the open
  of `t+1`. The book starts in cash, so no pre-entry overnight gap is taken.
- Holdings are tracked in shares. NAV changes with actual price marks; turnover
  is the absolute notional move from actual pre-trade holdings to the target.
- `normalise=True` (benchmarks): target weights from `t-1` are normalized over
  tradable/free budget; locked holdings are carried; cash is the residual.
- `normalise=False` (factor/long-short): signed target weights are explicit
  notional exposures with no normalization.
- Lock limits are +/-7.5% relative to the previous calendar-row close. Stale
  (`Gap Sessions > 1`) or unpriced names cannot trade. Locked names are marked
  at the last valid close; a valid reopening price captures the full move.
- Costs are charged on executed notional at execution-day raw open. Schedule:
  brokerage Rs 0.03/share at price <= Rs 20 else 0.15% of value; sales tax 15%
  of brokerage each side; exchange/CDC/SECP 1.5 bps each side; half-spread and
  impact are explicit inputs. With costs enabled, buys are scaled so
  buy notional + cost fits available cash after net sale proceeds.
- `costs_enabled=False` disables all costs, including spread and impact.
- CGT uses annual net realized gain with loss set-off, order-independent within
  a tax year. Cash settles pre-tax proceeds; tax is a separate after-tax drag.

## Fixed-mode rollover

- `legacy`: original fixed-cohort behavior, including the historical cash gap.
- `replacement`: on a review boundary, exit horizon positions and re-enter the
  independently selected target set, including same-symbol re-entry.
- `netted`: compute the full target set, keep overlapping holdings, exit dropped
  names and enter only genuinely new names.
- Horizon exits are evaluated only on scheduled review boundaries.

## Validation scope

- Numerical tolerance: abs `1e-10`, rel `1e-9` (scale-aware currency checks use
  the same basis in the reference comparison).
- All V3.4 accounting tests use deterministic synthetic data. No alpha search,
  parameter optimization, signal discovery or ML was performed.
- Real-data reconciliation is **NOT RUN** because no private PSX Parquet is
  present locally. No private data was committed.
