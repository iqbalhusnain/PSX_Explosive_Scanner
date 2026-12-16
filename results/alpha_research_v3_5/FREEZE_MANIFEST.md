# V3.5 Freeze Manifest / Reproducibility Record

Generated: 2026-12-16 (local workspace inspection)
Workspace: `D:\github\PSX_Explosive_Scanner`
Branch/HEAD: `main @ 64a78559ea0b70af9c6b2aafaaa8c197db28cd5e` (matches `origin/main` at inspection time)
Scope: V3.5 accounting validation + frozen V3.1/V4 reproduction prep. No `D:\github\Q_Trading` files touched.

## Frozen experiment (must not change)

### Candidates (source: `results/alpha_research_v3/configs/frozen_candidates.json`)
Frozen timestamp in file: "before nested walk-forward validation; all 2015-2026 data is development data"

| id | type | key params | notes |
|---|---|---|---|
| BASE_FIXED60_N10 | fixed_cohort | h=60, n=10 | V2 original fixed 60-session top-10 Donchian book |
| BASE_FIXED60_N20 | fixed_cohort | h=60, n=20 | V2 original fixed 60-session top-20 Donchian book |
| CONT_W20_X40_WEEKLY | continuous | entry_n=20, exit_rank=40, rebalance=weekly, min_hold=20, max_hold=252, buffer_days=3, partial_rebalance=1.0, vol_sizing=false, trend_exit_donch=0.0 | rank-buffer exit |
| CONT_W10_X40_MONTHLY | continuous | entry_n=10, exit_rank=40, rebalance=monthly, min_hold=60, max_hold=252, buffer_days=3, partial_rebalance=1.0, vol_sizing=false, trend_exit_donch=0.25 | lower turnover |
| CONT_W20_X60_BIWEEKLY_VOL | continuous | entry_n=20, exit_rank=60, rebalance=biweekly, min_hold=20, max_hold=252, buffer_days=5, partial_rebalance=0.5, vol_sizing=true, trend_exit_donch=0.0 | half replacement, inv-vol sized |
| CONT_W30_X60_MONTHLY | continuous | entry_n=30, exit_rank=60, rebalance=monthly, min_hold=20, max_hold=999, buffer_days=3, partial_rebalance=1.0, vol_sizing=false, trend_exit_donch=0.0 | broad/low turnover; frozen paper-trading candidate |

### Walk-forward diagnostic config (`results/alpha_research_v3/configs/walkforward_v3.json`)
- start: 2018-01-01
- n_outer_blocks: 5, n_inner_blocks: 3, purge_sessions: 5
- min_train_days: 250
- selection_objective: inner_mean_excess_advw_bps
- selection_gate: inner_excess_advw_t > 0
- half_spread_bps: 10.0
- note: "Nested purged chronological walk-forward on development data only. This is not an untouched holdout."

### Paper-trading protocol config (`results/alpha_research_v3/configs/paper_trading.json`)
- status: PRE-REGISTERED - NOT APPROVED FOR LIVE CAPITAL
- candidate: CONT_W30_X60_MONTHLY (frozen)
- duration_sessions: 126; capital: notional paper capital only
- signal: donch_pos_252 cross-sectional rank; enter top 30, exit below rank 60 for 3 consecutive sessions
- rebalance: monthly on first liquid session of each month; max half book replaced per review
- min_hold 20, max_hold 999, trend_exit donch_pos_252 < 0.25
- execution: next session open; no trades on limit-locked/halted names; partial fills logged
- costs: V1 cost model, 10 bps base half-spread; 20/40 bps stress recorded in parallel
- benchmarks: EW eligible, ADVW eligible, factor-adjusted alpha
- stopping rule: continue 126 sessions regardless of P&L

## Benchmarks / timing / universe / costs / tax (frozen assumptions)

- Signal timing: signals/universe formed from close of session t; orders attempted at open of t+1 (V3.1 canonical; V3 original code also uses next-open execution).
- Benchmarks: equal-weight eligible universe and ADV-weighted eligible universe (V3/V4/V3.1). V4 notes KSE-100 TR not available/mapped.
- Universe (V3.1/PIT): `bar_no >= 250`, `Raw Close >= 20`, `adv20_rs_m >= 25m`, `Volume > 0`, not extreme; stale gap handled; `entry_unbuyable` is execution-feasibility only (not selection) per V3.1 audit.
- Costs: V1 `costs.py` is single source of truth. V3.1 charges one-way cost on actual executed turnover at raw execution price; 10 bps base half-spread assumption.
- Tax: V3.1/V4 use annual realized net-gain CGT set-off (15% default). V3 original `cgt_net()` used winner-only haircut (known defect) - not authoritative for corrected reproduction.

## Published metrics to reproduce/compare

### V3 continuous portfolio summary (`results/alpha_research_v3/results/continuous_portfolio_summary.csv`)
| id | ann% | Sharpe | maxDD% | mean bps | t | excess bps | excess t | alpha bps | alpha t | turnover x/yr | cost drag %/yr | trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BASE_FIXED60_N10 | 26.566295 | 1.122907 | -39.495214 | 0.104441 | 2.950695 | -0.009304 | -0.343279 | -0.041307 | -1.408117 | 0.0 | 0.0 | 350 |
| BASE_FIXED60_N20 | 24.575627 | 1.085606 | -48.389825 | 0.097391 | 2.920755 | -0.016353 | -0.759453 | -0.058435 | -2.317115 | 0.0 | 0.0 | 700 |
| CONT_W20_X40_WEEKLY | 24.160156 | 1.118520 | -52.923113 | 0.095024 | 2.983945 | -0.015988 | -0.622279 | -0.123890 | -4.522242 | 16.077677 | 4.766304 | 1452 |
| CONT_W10_X40_MONTHLY | 20.331985 | 1.065190 | -32.968983 | 0.080666 | 2.791234 | -0.030346 | -1.166442 | -0.117741 | -4.318686 | 4.237174 | 1.289286 | 365 |
| CONT_W20_X60_BIWEEKLY_VOL | 15.782334 | 0.936147 | -34.632551 | 0.064967 | 2.449903 | -0.046044 | -2.220445 | -0.154336 | -6.474262 | 4.586364 | 1.841596 | 404 |
| CONT_W30_X60_MONTHLY | 20.473691 | 1.148339 | -31.045812 | 0.080024 | 2.870572 | -0.030987 | -1.783627 | -0.113233 | -3.536376 | 2.704837 | 0.820048 | 403 |

### V3 walk-forward diagnostic (`results/alpha_research_v3/results/walkforward_v3_summary.json`)
- Folds present: 2-5 only (fold 1 absent in saved artifact).
- Selection: fold2 CONT_W20_X40_WEEKLY, fold3 CONT_W20_X60_BIWEEKLY_VOL, fold4 CONT_W20_X60_BIWEEKLY_VOL, fold5 CONT_W20_X60_BIWEEKLY_VOL.
- Pooled selected: n=2684, ann_pct=25.838916, sharpe=1.060626, max_dd_pct=-54.826981, mean_bps=0.107905, t=2.886302, excess_bps=-0.003107, excess_t=-0.100224, alpha_bps=-0.084403, alpha_t=-2.744566.
- Labeled diagnostic-only / development data.

### V4 published verdict (`results/alpha_research_v4/FINAL_ALPHA_REPORT_V4.md`, `WALK_FORWARD_REPORT_V4.md`)
- Classification: **B — Predictive signal exists but is economically untradeable**.
- V4 states all 2015-2026 data is development data; walk-forward is diagnostic, not fresh holdout.
- V4 reports corrected walk-forward pooled selected excess t = -1.88, factor alpha t = -2.96, daily max DD -41.8%, selection gate pass rate 2/5.
- CONT_W30_X60_MONTHLY frozen for 126-session prospective paper-trading falsification test (not approval).

## Source-of-truth / entry-point map

| Artifact | Path(s) | Engine used | Repro status |
|---|---|---|---|
| V3 original portfolio/turnover/robustness/survivorship | `results/alpha_research_v3/run_portfolio_v3.py` imports `portfolio_v3.py`, `v3lib.py` | Original V3 engine (NOT v31_engine) | Code present; required local data missing => cannot rerun |
| V3 original walk-forward | `results/alpha_research_v3/run_walkforward_v3.py` imports `portfolio_v3.py`, `v3lib.py` | Original V3 engine | Code present; required local data missing => cannot rerun |
| V3.1 corrected engine | `results/alpha_research_v3_1/v31_engine.py` | Corrected share+cash/PIT/timing/cost/CGT engine | Present; synthetic tests pass; no historical private data run |
| V4 reports | `results/alpha_research_v4/*.md` | Claims V3.1-corrected engine results; no single rerunnable V4 generation script found | Reports present; referenced V4 raw curves/trade-log dirs empty in workspace; cannot regenerate from raw data |
| V4 configs referenced by manifest | `results/alpha_research_v4/configs/*` | N/A | **MISSING** (actual configs under `results/alpha_research_v3/configs/`) |

## Known ambiguities / missing reproducibility inputs

1. **Private PSX historical inputs absent locally** (`*.parquet` none; expected V2/V3 panel/factors missing). Historical reconciliation and V3/V4 reruns are **NOT RUN**.
2. **No V4 generation script** found; V4 markdown appears manually compiled and contains some internally inconsistent narrative numbers vs saved V3 artifacts (e.g. fold/date table). Treat V4 markdown as published claim, not executable source of truth.
3. **Fixed-cohort rollover rule ambiguous** for corrected-engine reproduction: V3 fixed-cohort evaluator has no V3.1 `rollover_mode`; V3.1 supports `legacy`/`replacement`/`netted` (default `legacy`). For BASE_FIXED60 candidates, corrected-engine reruns must report `replacement` and `netted` side-by-side unless documented intent is found. No performance-based choice.
4. **BASE_FIXED60_* V3 summary rows show zero turnover/cost from old fixed evaluator**; not directly comparable to V3.1 share+cash execution accounting without explicit mapping.
5. **Env/data path vars unset**: `V2_DIR`,`V1_DIR`,`V3_RESEARCH`,`V2_PANEL`,`V3_OUT`.
6. **Walk-forward fold 1 missing** from saved V3 summary/folds artifact; cannot reconcile without original run context/data.

## Historical run status (this V3.5 pass)
- Historical data located/verified: **NO**.
- Historical independent reconciliation: **NOT RUN** (no private data).
- Historical V3/V4 candidate reproduction: **NOT RUN** (no private data).
- Alpha verdict impact: remains **PROVISIONAL** pending real-data reconciliation/reproduction.
