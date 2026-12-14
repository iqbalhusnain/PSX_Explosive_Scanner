"""Daily features, point-in-time universe and forward targets.

Every feature is computed from a **completed** daily candle. A signal formed at
the close of day *t* is executed at the open of day *t+1*; that is the only
entry price used by any target or backtest in V2.

Feature families (all causal, computed per symbol over its own history):

    momentum      ret_2 .. ret_252, momentum skipping the last week,
                  risk-adjusted and beta-residual momentum
    reversal      own returns, distance from moving averages, gaps, wicks
    volatility    realised vol, ATR and ATR ratios, Bollinger width,
                  volatility-of-volatility, variance ratios
    price-volume  abnormal volume, relative volume, Amihud illiquidity,
                  price-volume correlation
    structure     Donchian position, distance from 52-week high/low, new-high
                  flags, trend consistency, efficiency, explosive score
    relative      return vs equal-weight market and vs sector, rolling beta,
                  residual return
    regime        equal-weight index return/vol/drawdown, breadth, dispersion

Targets (percent, next-open entry, close of t+h exit):

    fwd_ret_h     total return, h = 1,2,3,5,10,15,20,40,60 sessions
    fwd_abs_h     |fwd_ret_h|
    fwd_rv_h      realised daily volatility over the same window
    fwd_mfe_h     maximum favourable excursion from the entry price
    fwd_mae_h     maximum adverse excursion from the entry price
    fwd_net_h     fwd_ret_h minus the modelled round trip at the raw price
    fwd_win_h     1 if fwd_net_h > 0

Outputs
-------
daily_research.parquet   panel + features + targets (eligible flag included)
daily_market.parquet     one row per session (benchmark and regime)
feature_list.json        feature families and lookbacks used downstream
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd
import polars as pl

import v2lib as L

HERE = os.path.dirname(os.path.abspath(__file__))
HORIZONS = [1, 2, 3, 5, 10, 15, 20, 40, 60]
EXCURSION_H = [5, 10, 20]
BY = "symbol"


def cost_bps_expr(price: pl.Expr) -> pl.Expr:
    """Vectorised round-trip cost in bps, identical to v2lib.costs."""
    broker = pl.when(price <= L.COST.price_threshold) \
               .then(L.COST.cheap_fixed_per_share / price * 1e4) \
               .otherwise(L.COST.brokerage_bps(100.0))
    side = broker * (1.0 + L.COST.sales_tax) + L.COST.other_bps_side + \
        L.COST.half_spread_bps
    return 2.0 * side


def add_prices(p: pl.DataFrame) -> pl.DataFrame:
    factor = pl.when(pl.col("Close") > 0).then(pl.col("adj_close") / pl.col("Close")) \
              .otherwise(pl.lit(1.0))
    return p.with_columns([
        (pl.col("Open") * factor).alias("adj_open"),
        (pl.col("High") * factor).alias("adj_high"),
        (pl.col("Low") * factor).alias("adj_low"),
    ])


def add_features(p: pl.DataFrame) -> pl.DataFrame:
    ret = pl.col("ret1_w")
    close = pl.col("adj_close")

    # ---- intermediate columns referenced by several features -------------
    tr = pl.max_horizontal(
        pl.col("adj_high") - pl.col("adj_low"),
        (pl.col("adj_high") - close.shift(1).over(BY)).abs(),
        (pl.col("adj_low") - close.shift(1).over(BY)).abs(),
    )
    rng = (pl.col("adj_high") - pl.col("adj_low")) / pl.col("adj_close")
    upper = (pl.col("adj_high") - pl.max_horizontal(pl.col("adj_open"),
                                                    pl.col("adj_close"))) / pl.col("adj_close")
    lower = (pl.min_horizontal(pl.col("adj_open"), pl.col("adj_close")) -
             pl.col("adj_low")) / pl.col("adj_close")
    lv = (pl.col("value_rs") + 1.0).log()
    p = p.with_columns([
        tr.alias("_tr"),
        rng.alias("_rng"),
        (upper + lower).alias("_tail"),
        lv.alias("_lv"),
        (pl.col("adj_close").log()).alias("_lc"),
        pl.int_range(pl.len()).over(BY).cast(pl.Float64).alias("_t"),
    ])

    ex = []

    # ---------------- returns and momentum ------------------------------
    for k in (2, 3, 5, 10, 20, 60, 120, 252):
        ex.append(((close / close.shift(k).over(BY) - 1.0) * 100).alias(f"ret_{k}"))
    for k in (5, 10, 20, 60, 120, 252):
        ex.append((close / close.shift(k).over(BY) - 1.0).alias(f"mom_{k}"))
    for k, skip in ((20, 5), (60, 5), (120, 20)):
        ex.append((close.shift(skip).over(BY) / close.shift(k).over(BY) - 1.0)
                  .alias(f"mom_{k}_ex{skip}"))
    ex.append(((close / close.shift(5).over(BY) - 1.0) -
               (close / close.shift(20).over(BY) - 1.0) / 4.0).alias("mom_accel_20"))
    ex.append(((close / close.shift(20).over(BY) - 1.0) -
               (close / close.shift(60).over(BY) - 1.0)).alias("mom_diff_20_60"))

    # ---------------- moving averages and distance ----------------------
    for k in (5, 10, 20, 50, 60, 200):
        ma = close.rolling_mean(k).over(BY)
        ex.append(((close / ma - 1.0) * 100).alias(f"dist_ma_{k}"))
    ex.append((close.rolling_std(20).over(BY) / close.rolling_mean(20).over(BY)
               * 100).alias("ma20_cv"))

    # ---------------- volatility ---------------------------------------
    for k in (10, 20, 60):
        ex.append((ret.rolling_std(k).over(BY) * 100).alias(f"vol_{k}"))
    for k in (5, 14):
        ex.append((pl.col("_tr").rolling_mean(k).over(BY) / close * 100)
                  .alias(f"atr_{k}_pct"))
    ex.append((close.rolling_std(20).over(BY) * 4 / close.rolling_mean(20).over(BY)
               * 100).alias("bbw_20"))
    ex.append((ret.rolling_std(20).over(BY) / ret.rolling_std(60).over(BY))
              .alias("vol_ratio_20_60"))
    ex.append((ret.rolling_std(5).over(BY).rolling_std(20).over(BY) * 100)
              .alias("vol_of_vol_20"))
    ex.append((ret.rolling_std(20).over(BY).pow(2) /
               (ret.pow(2).rolling_mean(20).over(BY) * 20)).alias("vr_20"))
    ex.append((ret.rolling_std(60).over(BY).pow(2) /
               (ret.pow(2).rolling_mean(60).over(BY) * 60)).alias("vr_60"))

    # ---------------- range, wicks, close location ----------------------
    ex.extend([
        (pl.col("_rng").rolling_mean(5).over(BY) * 100).alias("range_5_pct"),
        (pl.col("_rng").rolling_mean(20).over(BY) * 100).alias("range_20_pct"),
        (pl.col("_rng").rolling_mean(5).over(BY) /
         pl.col("_rng").rolling_mean(20).over(BY)).alias("range_ratio_5_20"),
        (pl.col("_tail").rolling_mean(10).over(BY) * 100).alias("wick_tail_10"),
        ((pl.col("_tail").rolling_mean(10).over(BY) -
          pl.col("_tail").rolling_mean(60).over(BY)) /
         pl.col("_tail").rolling_std(60).over(BY)).alias("wick_z_60"),
        ((pl.col("_tail").rolling_mean(5).over(BY) -
          pl.col("_tail").rolling_mean(60).over(BY)) /
         pl.col("_tail").rolling_std(60).over(BY)).alias("wick_z_5_60"),
        ((pl.col("adj_close") - pl.col("adj_low")) /
         (pl.col("adj_high") - pl.col("adj_low")).replace(0.0, None) - 0.5)
        .alias("clv_1"),
        (pl.col("gap1") * 100).alias("gap_1_pct"),
    ])

    # ---------------- volume --------------------------------------------
    ex.extend([
        pl.col("_lv").alias("log_value"),
        ((pl.col("_lv") - pl.col("_lv").rolling_mean(20).over(BY)) /
         pl.col("_lv").rolling_std(20).over(BY)).alias("vol_z_20"),
        ((pl.col("_lv") - pl.col("_lv").rolling_mean(60).over(BY)) /
         pl.col("_lv").rolling_std(60).over(BY)).alias("vol_z_60"),
        (pl.col("value_rs") / pl.col("value_rs").rolling_mean(20).over(BY))
        .alias("rvol_20"),
        (pl.col("value_rs").rolling_mean(5).over(BY) /
         pl.col("value_rs").rolling_mean(60).over(BY) - 1.0).alias("vol_trend_5_60"),
        (pl.col("ret1").abs() * 100 /
         (pl.col("value_rs") / 1e6).replace(0.0, None)).alias("amihud_1"),
    ])
    amihud = (pl.col("ret1").abs() * 100 /
              (pl.col("value_rs") / 1e6).replace(0.0, None))
    ex.append(amihud.rolling_mean(20).over(BY).alias("amihud_20"))
    ex.append(pl.rolling_corr(pl.col("ret1"),
                              pl.col("_lv") - pl.col("_lv").shift(1).over(BY),
                              window_size=20).over(BY).alias("pv_corr_20"))

    # ---------------- price structure -----------------------------------
    for k in (20, 60, 252):
        hi = close.rolling_max(k).over(BY)
        lo = close.rolling_min(k).over(BY)
        ex.extend([
            (((close - lo) / (hi - lo).replace(0.0, None)) - 0.5)
            .alias(f"donch_pos_{k}"),
            (close / hi - 1.0).alias(f"dist_hi_{k}"),
            (close / lo - 1.0).alias(f"dist_lo_{k}"),
            (close >= hi - 1e-9).cast(pl.Float64).alias(f"new_hi_{k}"),
        ])
    ex.append((ret > 0).cast(pl.Float64).rolling_mean(60).over(BY)
              .alias("up_day_share_60"))
    ex.append((ret.clip(0, None).rolling_sum(60).over(BY) /
               ret.abs().rolling_sum(60).over(BY)).alias("up_path_60"))
    path20 = ret.abs().rolling_sum(20).over(BY)
    ex.append(((close / close.shift(20).over(BY) - 1.0) / path20).alias("dir_eff_20"))
    ex.append(((close / close.shift(20).over(BY) - 1.0).abs() / path20)
              .alias("eff_20"))
    ex.append(((close / close.shift(60).over(BY) - 1.0).abs() /
               ret.abs().rolling_sum(60).over(BY)).alias("eff_60"))

    # trend regression of log price on time: r2 and t-stat of the slope
    r2_60 = pl.rolling_corr(pl.col("_lc"), pl.col("_t"), window_size=60) \
              .over(BY).pow(2)
    ex.append(r2_60.alias("trend_r2_60"))
    ex.append((pl.rolling_corr(pl.col("_lc"), pl.col("_t"), window_size=60)
               .over(BY) * (58.0 / (1.0 - r2_60).clip(1e-9, None)).sqrt())
              .alias("trend_t_60"))
    slope = (pl.rolling_corr(pl.col("_lc"), pl.col("_t"), window_size=60).over(BY) *
             pl.col("_lc").rolling_std(60).over(BY) /
             pl.col("_t").rolling_std(60).over(BY))
    ex.append((slope * r2_60 * 100).alias("expl_60"))

    out = p.with_columns(ex)
    drop = [c for c in ("_tr", "_rng", "_tail", "_lc", "_t") if c in out.columns]
    return out.drop(drop)


def add_cross_sectional(p: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    el = p.filter(pl.col("eligible"))
    for k in (20, 60, 252):
        mk = el.group_by("date").agg(pl.col(f"ret_{k}").mean().alias(f"_mkt_{k}"))
        p = p.join(mk, on="date", how="left")
        p = p.with_columns((pl.col(f"ret_{k}") - pl.col(f"_mkt_{k}"))
                           .alias(f"rel_mkt_{k}")).drop(f"_mkt_{k}")
    for k in (20, 60):
        sk = el.group_by(["date", "sector"]).agg(pl.col(f"ret_{k}").mean()
                                                .alias(f"_sec_{k}"))
        p = p.join(sk, on=["date", "sector"], how="left")
        p = p.with_columns((pl.col(f"ret_{k}") - pl.col(f"_sec_{k}"))
                           .alias(f"rel_sec_{k}")).drop(f"_sec_{k}")

    m = el.group_by("date").agg(
        ew_ret=pl.col("ret1").mean(),
        med_ret=pl.col("ret1").median(),
        pct_up=(pl.col("ret1") > 0).mean(),
        breadth_50=(pl.col("dist_ma_50") > 0).mean(),
        breadth_200=(pl.col("dist_ma_200") > 0).mean(),
        disp_20=pl.col("ret_20").std(),
        disp_5=pl.col("ret_5").std(),
        n_names=pl.len(),
        adv_dec=(pl.col("ret1") > 0).sum() / (pl.col("ret1") < 0).sum(),
    ).sort("date")
    m = m.with_columns(
        (1.0 + pl.col("ew_ret")).cum_prod().alias("ew_index"),
        pl.col("ew_ret").rolling_std(20).alias("mkt_vol_20"),
        pl.col("ew_ret").rolling_std(60).alias("mkt_vol_60"),
        pl.col("ew_ret").rolling_mean(20).alias("mkt_ret_20"),
        pl.col("ew_ret").rolling_mean(60).alias("mkt_ret_60"),
    ).with_columns(
        (pl.col("ew_index") / pl.col("ew_index").rolling_max(252) - 1.0)
        .alias("mkt_dd_252"),
        (pl.col("ew_index") > pl.col("ew_index").rolling_mean(50))
        .cast(pl.Int8).alias("mkt_above_ma50"),
        (pl.col("ew_index") > pl.col("ew_index").rolling_mean(200))
        .cast(pl.Int8).alias("mkt_above_ma200"),
    )
    keep = ["date", "ew_ret", "med_ret", "pct_up", "breadth_50", "breadth_200",
            "disp_20", "disp_5", "n_names", "adv_dec", "ew_index",
            "mkt_vol_20", "mkt_vol_60", "mkt_ret_20", "mkt_ret_60",
            "mkt_dd_252", "mkt_above_ma50", "mkt_above_ma200"]
    m = m.select(keep)

    p = p.join(m.select(["date", "ew_ret", "mkt_ret_20", "mkt_ret_60"]),
               on="date", how="left")
    p = p.with_columns(
        (pl.col("ret1") * pl.col("ew_ret")).rolling_mean(120).over(BY).alias("_xy"),
        pl.col("ret1").rolling_mean(120).over(BY).alias("_mx"),
        pl.col("ew_ret").rolling_mean(120).over(BY).alias("_my"),
        pl.col("ew_ret").pow(2).rolling_mean(120).over(BY).alias("_yy"),
    ).with_columns(
        ((pl.col("_xy") - pl.col("_mx") * pl.col("_my")) /
         (pl.col("_yy") - pl.col("_my").pow(2)).replace(0.0, None))
        .alias("beta_120")
    ).with_columns(
        (pl.col("ret_20") - pl.col("beta_120") * pl.col("mkt_ret_20") * 100)
        .alias("resid_mom_20"),
        (pl.col("ret_60") - pl.col("beta_120") * pl.col("mkt_ret_60") * 100)
        .alias("resid_mom_60"),
    ).drop(["_xy", "_mx", "_my", "_yy", "ew_ret", "mkt_ret_20", "mkt_ret_60"])
    return p, m


def add_targets(p: pl.DataFrame) -> pl.DataFrame:
    entry = pl.col("adj_open").shift(-1).over(BY)
    ex = [
        (entry / pl.col("adj_close") - 1.0).alias("entry_gap"),
        ((entry >= pl.col("adj_close") * 1.075) | (entry <= 0))
        .alias("entry_unbuyable"),
    ]
    for h in HORIZONS:
        ex.append(((pl.col("adj_close").shift(-h).over(BY) / entry - 1.0) * 100)
                  .alias(f"fwd_ret_{h}"))
    for h in EXCURSION_H:
        hi = pl.max_horizontal([pl.col("adj_high").shift(-k).over(BY)
                                for k in range(1, h + 1)])
        lo = pl.min_horizontal([pl.col("adj_low").shift(-k).over(BY)
                                for k in range(1, h + 1)])
        ex.append(((hi / entry - 1.0) * 100).alias(f"fwd_mfe_{h}"))
        ex.append(((lo / entry - 1.0) * 100).alias(f"fwd_mae_{h}"))
    p = p.with_columns(ex)

    for h in EXCURSION_H:
        rs = [pl.col("ret1_w").shift(-k).over(BY) for k in range(1, h + 1)]
        p = p.with_columns((pl.concat_list(rs).list.std() * 100)
                           .alias(f"fwd_rv_{h}"))

    p = p.with_columns([
        (pl.col(f"fwd_ret_{h}") -
         cost_bps_expr(pl.col("Raw Close")) / 100.0).alias(f"fwd_net_{h}")
        for h in HORIZONS
    ])
    p = p.with_columns([
        pl.col(f"fwd_ret_{h}").abs().alias(f"fwd_abs_{h}") for h in HORIZONS
    ] + [
        (pl.col(f"fwd_net_{h}") > 0).cast(pl.Int8).alias(f"fwd_win_{h}")
        for h in HORIZONS
    ])
    return p


def main() -> int:
    sec = L.sectors()
    panel = pl.read_parquet(os.path.join(HERE, "daily_panel.parquet"))
    panel = panel.rename({"Adj Close": "adj_close"}).sort([BY, "date"])
    panel = panel.with_columns(
        pl.col("date").cast(pl.Date),
        pl.col("symbol").replace_strict(sec, default="UNKNOWN").alias("sector"),
        pl.col("value_rs").rolling_mean(20).over(BY).alias("adv20"),
    )
    panel = add_prices(panel)
    panel = add_features(panel)
    eligible = ((pl.col("bar_no") >= L.MIN_HISTORY) &
                (pl.col("adv20") >= L.MIN_ADV_RS) &
                (pl.col("Raw Close") >= L.MIN_PRICE) &
                (~pl.col("zero_vol")))
    panel = panel.with_columns(
        eligible.alias("eligible"),
        (pl.col("adv20") / 1e6).alias("adv20_rs_m"),
    )
    panel, market = add_cross_sectional(panel)
    panel = add_targets(panel)

    keep_str = ("symbol", "date", "sector", "eligible", "extreme_move",
                "zero_vol", "adj_event", "entry_unbuyable")
    num_cols = [c for c in panel.columns if c not in keep_str]
    panel = panel.with_columns([pl.col(c).cast(pl.Float32) for c in num_cols])
    panel.write_parquet(os.path.join(HERE, "daily_research.parquet"),
                        compression="zstd")
    market.write_parquet(os.path.join(HERE, "daily_market.parquet"))

    families = {
        "momentum": [c for c in panel.columns if c.startswith("mom_")] +
                    ["ret_10", "ret_20", "ret_60", "ret_120", "ret_252"],
        "reversal": ["ret1", "ret_2", "ret_3", "ret_5", "ret_10", "gap_1_pct",
                     "clv_1", "wick_tail_10", "wick_z_60", "wick_z_5_60"],
        "trend_shape": ["dist_ma_5", "dist_ma_10", "dist_ma_20", "dist_ma_50",
                        "dist_ma_60", "dist_ma_200", "eff_20", "eff_60",
                        "dir_eff_20", "up_day_share_60", "up_path_60",
                        "trend_r2_60", "trend_t_60", "expl_60", "mom_accel_20"],
        "volatility": ["vol_10", "vol_20", "vol_60", "atr_5_pct", "atr_14_pct",
                       "bbw_20", "vol_ratio_20_60", "vol_of_vol_20", "vr_20",
                       "vr_60", "range_5_pct", "range_20_pct", "range_ratio_5_20"],
        "volume": ["log_value", "vol_z_20", "vol_z_60", "rvol_20",
                   "vol_trend_5_60", "amihud_20", "pv_corr_20"],
        "structure": ["donch_pos_20", "donch_pos_60", "donch_pos_252",
                      "dist_hi_20", "dist_hi_60", "dist_hi_252",
                      "dist_lo_20", "dist_lo_60", "dist_lo_252"],
        "relative": ["rel_mkt_20", "rel_mkt_60", "rel_mkt_252",
                     "rel_sec_20", "rel_sec_60", "beta_120", "resid_mom_20",
                     "resid_mom_60"],
    }
    families = {k: [c for c in v if c in panel.columns] for k, v in families.items()}
    targets = sorted(c for c in panel.columns if c.startswith("fwd_"))
    with open(os.path.join(HERE, "feature_list.json"), "w", encoding="utf-8") as fh:
        json.dump({"families": families, "targets": targets,
                   "all_features": sorted({c for v in families.values() for c in v})},
                  fh, indent=2)

    el = panel.filter(pl.col("eligible"))
    print(f"rows {panel.height:,}  eligible rows {el.height:,}  "
          f"eligible dates {el['date'].n_unique():,}")
    print(f"features {sum(len(v) for v in families.values())}  "
          f"targets {len(targets)}")
    print(f"median eligible ADV Rs {el['adv20_rs_m'].median():.1f}m  "
          f"median eligible price Rs {el['Raw Close'].median():.0f}")
    print(f"entry_unbuyable share (eligible): {el['entry_unbuyable'].mean():.2%}")
    print(f"|ret|>25% share in eligible rows: {el['extreme_move'].mean():.3%}")
    print(el.group_by(pl.col("date").dt.year().alias("year"))
            .agg(n=pl.len(), syms=pl.col("symbol").n_unique())
            .sort("year").to_pandas().to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
