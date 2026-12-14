# Backtest — retrained intraday explosiveness model

Run date **2026-12-14**. Model retrained 2026-12-14 09:57.

## Model card

| Field | Value |
|---|---|
| Objective | rank 1h bars by **forward 8-bar maximum absolute excursion** |
| Features | `hurst`, `r2`, `vol_z`, `pct_range`, `trailing_vol`, `price_vs_sma20`, `liq_score`, `ex_score` |
| Models | RandomForest, GradientBoosting, Ridge, XGBoost — unweighted mean ensemble |
| Training samples | 66,253 |
| Step / forward | 4 bars / 8 bars |
| Reported Spearman IC | 0.5537 |
| Training cutoff | **none — trained on all available history** |

Two consequences follow from the objective and explain everything below:

1. The label is **|excursion|** — *how far* price moves, not *which way*. A high prediction is a volatility forecast, not a bullish one.
2. With no cutoff, A and B are **in-sample**. C and D retrain with a hard cutoff at 2026-06-30 and trade only afterwards — the honest out-of-sample reads.

## Data and mechanics

| Item | Value |
|---|---|
| Bars | 1 hour, resampled from 15-minute OHLCV |
| History | 2025-10-20 → 2026-12-14 |
| Universe | 221 symbols above Rs 10m average daily turnover |
| Entry | highest ensemble score first, SHORT bias skipped, at the closed bar's price |
| Concurrency | 2 positions, 50% of equity each |
| Stop | −3%, filled at the bar **close**, so gap-through is shown in full |
| Target | +5% limit, or none (B/D) |
| Time exit | 10 bars |
| Costs | 0.15% per leg (Rs 0.03/share if price ≤ 20) + 15% sales tax + 15% CGT |

## Headline — net of all modelled costs, Rs 1,000,000 start

| Config | Trades | Win % | Avg gross % | Avg cost % | Avg net % | PF | Net PnL (Rs) | Account ruined at |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| A · in-sample · SL3 / TP5 / 10 bars | 728 | 36.54 | -0.428 | 1.127 | -1.555 | 0.52 | -5,660,761 | trade 157 (2026-02-20) |
| B · in-sample · SL3 / no TP / 10 bars | 515 | 27.38 | -0.329 | 1.208 | -1.537 | 0.58 | -3,958,172 | trade 126 (2026-03-03) |
| C · walk-forward OOS · SL3 / TP5 / 10 bars | 325 | 34.15 | -0.878 | 1.028 | -1.906 | 0.45 | -3,097,031 | trade 162 (2026-09-25) |
| D · walk-forward OOS · SL3 / no TP / 10 bars | 234 | 26.50 | -0.873 | 0.966 | -1.839 | 0.52 | -2,151,779 | trade 98 (2026-09-10) |

Every configuration loses money **before costs** as well as after, and every one drives a Rs 1m account to zero. `Avg net %` is net PnL as a percentage of the Rs 500,000 deployed per trade, so it is independent of compounding.

## Why it loses — cost structure and stop behaviour

Two separate leaks, and both matter.

**1. Stops do not stop at −3%.** With the stop filled at the bar close, the realised loss on a stopped trade is far larger than the trigger:

| Config | SL exits | Median SL result | Worst SL result | Median TP result | Median bars held |
|---|---:|---:|---:|---:|---:|
| A · in-sample · SL3 / TP5 / 10 bars | 409 | -3.18% | -18.98% | 5.00% | 3.0 |
| B · in-sample · SL3 / no TP / 10 bars | 319 | -3.13% | -18.98% | —% | 6.0 |
| C · walk-forward OOS · SL3 / TP5 / 10 bars | 183 | -3.32% | -18.34% | 5.00% | 4.0 |
| D · walk-forward OOS · SL3 / no TP / 10 bars | 142 | -3.28% | -18.49% | —% | 7.0 |

A +5% target caps the upside while gap-through leaves the downside open — the classic shape that bleeds even at a 35–40% hit rate.

**2. Round-trip cost by entry price**, all configurations pooled (1,802 trades):

| Entry price | Trades | Avg round-trip cost % | Avg gross % | Avg net % |
|---|---:|---:|---:|---:|
| < Rs 5 | 176 | 3.60 | -0.339 | -3.941 |
| Rs 5–10 | 271 | 1.38 | 0.234 | -1.143 |
| Rs 10–20 | 322 | 0.84 | -0.049 | -0.891 |
| Rs 20–50 | 415 | 0.71 | -1.104 | -1.814 |
| > Rs 50 | 618 | 0.70 | -0.810 | -1.506 |

The PSX commission floor is **Rs 0.03 per share** on stocks priced at or below Rs 20. On a Rs 2 stock that is 1.5% per leg before sales tax — roughly **3.5–4% round trip**. Cheap, explosive names are exactly what a maximum-excursion model ranks highest, so the model systematically selects the instruments where a fixed-share commission is most punitive. A +5% target has to clear that before it makes a rupee.

## Direction vs magnitude — what the score actually ranks

Cross-sectional Spearman IC on every completed 1h bar — 323,210 symbol-scans across 1,622 scan times, forward 10 bars:

| Target | Mean IC | Median IC | Scans with positive IC |
|---|---:|---:|---:|
| **Move size** · \|forward return\| | +0.3488 | +0.3578 | 99.2% |
| **Direction** · forward return | -0.0576 | -0.0527 | 34.4% |

The model does exactly what it was trained to do — rank *move size* with 99% consistency — and ranks *direction* slightly worse than a coin flip. The 0.55 headline IC is a volatility IC. It is not a bullish signal and cannot be traded long-only.

## Year by year — net PnL (Rs)

| Config | 2025 | 2026 |
|---|---:|---:|
| A · in-sample · SL3 / TP5 / 10 bars | -170,666 | -5,490,095 |
| B · in-sample · SL3 / no TP / 10 bars | -94,996 | -3,863,177 |
| C · walk-forward OOS · SL3 / TP5 / 10 bars | — | -3,097,031 |
| D · walk-forward OOS · SL3 / no TP / 10 bars | — | -2,151,779 |

## Trade detail

### A · in-sample · SL3 / TP5 / 10 bars

[`A_insample_sl3_tp5_h10_trades.csv`](A_insample_sl3_tp5_h10_trades.csv) — 728 closed trades. Gross Rs -1,558,958, costs Rs 4,101,803, net Rs -5,660,761. Exits: SL 409 / TP 250 / time 68 / end 1.

**Best 5 by net**

| Symbol | Entry price | Entry bar | Exit bar | Gross % | Net Rs | Exit |
|---|---:|---|---|---:|---:|---|
| KOHTM | 159.87 | 2026-06-19T10:00 | 2026-06-30 09:00 | 23.20 | 96,659 | TP |
| PASL | 4.40 | 2026-10-29T16:00 | 2026-10-30 09:00 | 22.73 | 88,750 | TP |
| MACFL | 93.06 | 2026-10-09T15:00 | 2026-10-13 09:00 | 21.00 | 87,363 | TP |
| BUXL | 654.84 | 2026-08-25T13:00 | 2026-08-28 09:00 | 16.81 | 69,576 | TP |
| PASL | 5.96 | 2026-11-04T12:00 | 2026-11-05 09:00 | 16.78 | 65,520 | TP |

**Worst 5 by net**

| Symbol | Entry price | Entry bar | Exit bar | Gross % | Net Rs | Exit |
|---|---:|---|---|---:|---:|---|
| BUXL | 1196.85 | 2026-09-08T11:00 | 2026-09-08 12:00 | -18.15 | -92,305 | SL |
| MACFL | 97.26 | 2026-08-19T12:00 | 2026-08-19 15:00 | -18.18 | -92,443 | SL |
| KOHTM | 146.97 | 2026-06-16T11:00 | 2026-06-16 12:00 | -18.18 | -92,470 | SL |
| UCAPM | 71.68 | 2026-12-01T10:00 | 2026-12-01 10:00 | -18.19 | -92,522 | SL |
| FPJM | 32.92 | 2026-09-23T13:00 | 2026-09-25 09:00 | -18.98 | -96,486 | SL |

### B · in-sample · SL3 / no TP / 10 bars

[`B_insample_sl3_noTP_h10_trades.csv`](B_insample_sl3_noTP_h10_trades.csv) — 515 closed trades. Gross Rs -847,057, costs Rs 3,111,116, net Rs -3,958,172. Exits: SL 319 / TP 0 / time 195 / end 1.

**Best 5 by net**

| Symbol | Entry price | Entry bar | Exit bar | Gross % | Net Rs | Exit |
|---|---:|---|---|---:|---:|---|
| MACFL | 93.06 | 2026-10-09T15:00 | 2026-10-14 09:00 | 33.10 | 138,674 | TIME |
| PASL | 5.96 | 2026-11-04T15:00 | 2026-11-06 10:00 | 33.56 | 136,828 | TIME |
| CLOV | 5.40 | 2026-01-26T16:00 | 2026-01-29 11:00 | 31.10 | 125,775 | TIME |
| BUXL | 595.30 | 2026-08-24T12:00 | 2026-08-28 11:00 | 28.63 | 119,715 | TIME |
| PASL | 7.96 | 2026-11-06T17:00 | 2026-11-11 11:00 | 25.13 | 102,450 | TIME |

**Worst 5 by net**

| Symbol | Entry price | Entry bar | Exit bar | Gross % | Net Rs | Exit |
|---|---:|---|---|---:|---:|---|
| BECO | 4.82 | 2026-03-06T10:00 | 2026-03-09 10:00 | -12.66 | -70,435 | SL |
| UNITY | 8.85 | 2026-03-03T10:00 | 2026-03-04 09:00 | -14.12 | -74,520 | SL |
| CLVL | 34.20 | 2026-09-23T13:00 | 2026-09-25 09:00 | -17.81 | -90,601 | SL |
| KOHTM | 146.97 | 2026-06-16T10:00 | 2026-06-16 12:00 | -18.18 | -92,470 | SL |
| FPJM | 32.92 | 2026-09-23T16:00 | 2026-09-25 09:00 | -18.98 | -96,486 | SL |

### C · walk-forward OOS · SL3 / TP5 / 10 bars

[`C_oos_wf_sl3_tp5_h10_trades.csv`](C_oos_wf_sl3_tp5_h10_trades.csv) — 325 closed trades. Gross Rs -1,426,478, costs Rs 1,670,553, net Rs -3,097,031. Exits: SL 183 / TP 103 / time 38 / end 1.

**Best 5 by net**

| Symbol | Entry price | Entry bar | Exit bar | Gross % | Net Rs | Exit |
|---|---:|---|---|---:|---:|---|
| CLVL | 30.99 | 2026-08-25T16:00 | 2026-08-28 09:00 | 20.78 | 86,413 | TP |
| BUXL | 654.84 | 2026-08-25T10:00 | 2026-08-28 09:00 | 16.81 | 69,576 | TP |
| PASL | 5.96 | 2026-11-04T12:00 | 2026-11-05 09:00 | 16.78 | 65,520 | TP |
| PASL | 7.96 | 2026-11-06T10:00 | 2026-11-10 09:00 | 12.56 | 49,058 | TP |
| PASL | 6.96 | 2026-11-05T11:00 | 2026-11-06 09:00 | 12.07 | 46,336 | TP |

**Worst 5 by net**

| Symbol | Entry price | Entry bar | Exit bar | Gross % | Net Rs | Exit |
|---|---:|---|---|---:|---:|---|
| LSECL | 1.27 | 2026-12-02T12:00 | 2026-12-03 12:00 | -5.08 | -52,543 | SL |
| MACFL | 85.00 | 2026-08-20T11:00 | 2026-08-21 09:00 | -10.48 | -54,043 | SL |
| PASL | 4.57 | 2026-10-30T15:00 | 2026-10-30 15:00 | -10.50 | -60,066 | SL |
| CLVL | 34.20 | 2026-09-23T10:00 | 2026-09-25 09:00 | -17.81 | -90,601 | SL |
| BUXL | 557.51 | 2026-09-23T11:00 | 2026-09-25 09:00 | -18.34 | -93,280 | SL |

### D · walk-forward OOS · SL3 / no TP / 10 bars

[`D_oos_wf_sl3_noTP_h10_trades.csv`](D_oos_wf_sl3_noTP_h10_trades.csv) — 234 closed trades. Gross Rs -1,021,411, costs Rs 1,130,368, net Rs -2,151,779. Exits: SL 142 / TP 0 / time 90 / end 2.

**Best 5 by net**

| Symbol | Entry price | Entry bar | Exit bar | Gross % | Net Rs | Exit |
|---|---:|---|---|---:|---:|---|
| CLVL | 30.99 | 2026-08-25T16:00 | 2026-08-31 12:00 | 32.85 | 137,599 | TIME |
| PASL | 4.49 | 2026-11-03T10:00 | 2026-11-04 12:00 | 32.74 | 131,458 | TIME |
| FPJM | 9.15 | 2026-07-24T11:00 | 2026-07-27 14:00 | 21.75 | 88,660 | TIME |
| UCAPM | 36.77 | 2026-11-20T17:00 | 2026-11-24 11:00 | 21.02 | 87,439 | TIME |
| OML | 104.63 | 2026-12-07T14:00 | 2026-12-09 09:00 | 20.99 | 87,321 | TIME |

**Worst 5 by net**

| Symbol | Entry price | Entry bar | Exit bar | Gross % | Net Rs | Exit |
|---|---:|---|---|---:|---:|---|
| DBCI | 18.36 | 2026-08-03T10:00 | 2026-08-04 09:00 | -10.02 | -51,988 | SL |
| PASL | 3.96 | 2026-10-30T17:00 | 2026-11-02 09:00 | -9.09 | -54,166 | SL |
| MDTL | 8.02 | 2026-09-08T11:00 | 2026-09-08 12:00 | -12.84 | -68,516 | SL |
| CLVL | 34.20 | 2026-09-23T11:00 | 2026-09-25 09:00 | -17.81 | -90,601 | SL |
| BUXL | 558.47 | 2026-09-23T16:00 | 2026-09-25 09:00 | -18.49 | -94,036 | SL |

## Reading the result honestly

- **The score is a volatility ranker, not a directional signal.** IC ≈ +0.35 on |return| (positive in 99% of scans) versus IC ≈ −0.06 on signed return (positive in 34%). Direction comes only from the `close > SMA20 and Hurst > 0.5` bias filter, which is far weaker than 0.55 implies.
- **Costs turn a coin flip into a rout.** The average trade is roughly flat before costs and −1.5% of deployed capital after, because the model's top names are low-priced and pay Rs 0.03/share.
- **Out-of-sample is worse than in-sample**, as expected when the only learned signal is volatility: unseen data does not repeat the same volatility episodes.
- **The stop fills at the bar close**, so gap-through is real, but the intrabar path inside an hourly bar is still an approximation.
- The account is ruined in every config; the Rs net figures beyond that point are arithmetic on a zero balance and should be read as "total loss", not as a precise number.

## Not modelled

- Slippage and bid/ask spread; bar-close entry is optimistic on a 1h grid.
- Stale prints: several selected names are illiquid enough that 15-minute bars repeat the last traded price, which can create apparent one-bar moves that could not actually be traded.
- The 10-bar time exit counts *available* bars, so a symbol with sparse hourly bars can stay open for weeks of calendar time before its tenth bar prints.
- Stock-level locks and index circuit breakers.
- Point-in-time universe membership (survivorship bias).

## Reproduce

`explosive_scanner/` is the strategy code in this repo. The connector that produces the 1-hour bars is deliberately not included; point the scanner at any local parquet store of OHLCV bars with the same schema.
