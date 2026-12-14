"""Build the V3 research panel with additional slow-trend and control features.

Never modifies V1/V2.  Cached outputs are written under V3 results/ only.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import v3lib as L

OUT_PANEL = L.RESULTS / "v3_panel.parquet"
OUT_FACTORS = L.RESULTS / "v3_factors.parquet"


def main() -> int:
    print("loading V2 research panel ...")
    raw = L.load_research(columns=L.BASE_COLUMNS)
    raw = raw.sort_values(["symbol", "date"]).reset_index(drop=True)
    print(f"loaded {len(raw):,} rows, {raw.symbol.nunique()} symbols")
    panel = L.add_v3_features(raw)
    panel = panel.sort_values(["symbol", "date"]).reset_index(drop=True)
    panel.to_parquet(OUT_PANEL, index=False)

    u = L.eligible(panel, drop_unbuyable=False)
    factors = L.factor_spreads(u)
    factors.to_parquet(OUT_FACTORS)
    print(f"wrote {OUT_PANEL} ({panel.shape})")
    print(f"wrote {OUT_FACTORS} ({factors.shape})")
    print("new slow-trend features:",
          [c for c in panel.columns if c.startswith(("donch_pos_1", "trend_r2_2", "eff_252"))])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
