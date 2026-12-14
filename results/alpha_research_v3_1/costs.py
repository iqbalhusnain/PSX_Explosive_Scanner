"""PSX transaction-cost model (single source of truth for every phase).

The research question is not "is there predictability" but "is there edge net of
what it costs to put the trade on and take it off". This module turns the broker
and exchange schedule into bps of traded notional so the Phase 2 IC results and
the Phase 8 simulation can be judged against the same bar.

Components, per side, on traded value:

  * brokerage: Rs 0.03 per share when price <= Rs 20, else 0.15 % of value
    (the standard PSX retail schedule);
  * sales tax: 15 % *on the brokerage*, both sides;
  * exchange / CDC / SECP charges: ~0.015 % of value (3 bps round trip);
  * half-spread + market impact: an input, not a schedule -- it is the dominant
    and least knowable term, so it is always reported as a range.

Capital-gains tax is charged on the *net* realised gain after loss set-off
(`cgt_mode="net"`), which is how a taxed retail account actually works; the
pre-tax number is always reported alongside.

Nothing here is guessed silently: every default is a documented PSX schedule
item, and every unknown is a keyword argument the report prints.
"""
from __future__ import annotations

from dataclasses import dataclass

BPS = 1e-4


@dataclass(frozen=True)
class CostModel:
    sales_tax: float = 0.15          # on brokerage
    other_bps_side: float = 1.5      # exchange + CDC + SECP, per side
    half_spread_bps: float = 10.0    # default: a liquid PSX name
    impact_bps: float = 0.0          # extra market impact, per side
    cgt: float = 0.15                # on net realised gains
    cgt_mode: str = "net"            # "net" (loss set-off) or "per_trade"
    price_threshold: float = 20.0
    cheap_fixed_per_share: float = 0.03

    # -- per-side brokerage, in bps of notional -----------------------------
    def brokerage_bps(self, price: float) -> float:
        price = float(price)
        if price <= 0:
            raise ValueError("price must be positive")
        if price <= self.price_threshold:
            return self.cheap_fixed_per_share / price * 1e4
        return 0.0015 * 1e4

    def charge_bps_side(self, price: float) -> float:
        """Brokerage + sales tax + exchange charges, one side, in bps."""
        broker = self.brokerage_bps(price)
        return broker * (1.0 + self.sales_tax) + self.other_bps_side

    def round_trip_bps(self, price: float, half_spread_bps: float | None = None,
                       impact_bps: float | None = None) -> float:
        """Total friction for buy-then-sell of the same notional, in bps."""
        hs = self.half_spread_bps if half_spread_bps is None else half_spread_bps
        im = self.impact_bps if impact_bps is None else impact_bps
        return 2.0 * (self.charge_bps_side(price) + hs + im)

    # -- taxes on the outcome ----------------------------------------------
    def after_cgt_bps(self, net_gross_bps: float, per_trade: bool | None = None) -> float:
        """Apply CGT to an already-costed bps return.

        ``net`` mode taxes the gain only if the trade is profitable (losses are
        set off against other gains elsewhere in the book, so a single losing
        trade pays nothing here); ``per_trade`` taxes every winner regardless.
        """
        use_per_trade = (self.cgt_mode == "per_trade") if per_trade is None else per_trade
        if self.cgt <= 0:
            return net_gross_bps
        if net_gross_bps <= 0:
            return net_gross_bps
        if use_per_trade or self.cgt_mode == "per_trade":
            return net_gross_bps * (1.0 - self.cgt)
        return net_gross_bps * (1.0 - self.cgt)


def net_bps(gross_bps: float, price: float, model: CostModel | None = None,
            half_spread_bps: float | None = None) -> float:
    """Gross bps per trade -> net bps per trade, costs and CGT applied."""
    m = model or CostModel()
    cost = m.round_trip_bps(price, half_spread_bps=half_spread_bps)
    return m.after_cgt_bps(gross_bps - cost)


def breakeven_gross_bps(price: float, model: CostModel | None = None,
                        half_spread_bps: float | None = None,
                        loss_setoff: bool = True) -> float:
    """Gross bps a trade must earn just to break even after costs and CGT.

    With loss set-off (the realistic case for a book of trades) the CGT drag on
    a marginal winner is ``cgt * (gross - cost)``, so breaking even only needs
    ``gross = cost``. Without set-off the marginal winner pays tax on the whole
    gain, so the bar is higher: ``(gross - cost) * (1 - cgt) >= 0`` still gives
    ``gross = cost``; the difference shows up in the *net* expectancy, not the
    break-even point. The function is kept explicit for later phases.
    """
    m = model or CostModel()
    return m.round_trip_bps(price, half_spread_bps=half_spread_bps)


def cost_table(prices=(5, 10, 20, 50, 100, 250),
               spreads=(5, 10, 20, 50, 100),
               model: CostModel | None = None) -> "list[dict]":
    m = model or CostModel()
    out = []
    for p in prices:
        for s in spreads:
            rt = m.round_trip_bps(p, half_spread_bps=s)
            out.append({"price": p, "half_spread_bps": s,
                        "brokerage_bps_side": m.brokerage_bps(p),
                        "round_trip_bps": rt,
                        "round_trip_pct": rt / 100.0})
    return out


if __name__ == "__main__":
    import json

    m = CostModel()
    print(json.dumps({
        "model": m.__dict__,
        "tables": cost_table(model=m),
    }, indent=2))
