# MODEL_COMPARISON

**Goal:** test whether ML models (ridge / gradient boosting) extract more cross-sectional signal
than simple rule-based composites, under the *same* purged walk-forward, costs, and universe.

**Script:** `run_models.py`  |  **Outputs:** `model_results.csv`, `model_summary.csv`, `model_ic.csv`, `models_run.log`.

---

## 1. Protocol (identical to rule-based discipline)

- **Data:** eligible daily panel, 264,947 rows / 2,684 dates / 76 features (`feature_list.json`).
- **Targets:** cross-sectionally demeaned forward return (relative return), horizons **h = 5 and h = 20**.
- **Features to models:** within-date percentile ranks in [-0.5, 0.5], NaN → 0 (per-row, no leakage).
- **Split:** expanding window, 5 test blocks from 2018-01-01 (~439 dates/block). Purge = `h` sessions
  (strict: train dates < block_start − h).
- **No hyperparameter search across folds** (one a-priori setting per model).
- **Models:** `linear` (equal-weight signed-rank composite, sign from training only), `ridge` (alpha=100),
  `lgbm` (300 trees, lr 0.05, num_leaves 31, min_child_samples 200, subsample/colsample 0.8, reg_lambda 1),
  `xgb` (300 trees, depth 5, min_child_weight 50, same sampling/reg), `donch` (single rule benchmark = donch_pos_252, no fit).
- **Book:** top-10 by predicted score, equal-weight, next-open entry, h-day hold, round-trip cost at 10 bps
  half-spread (`costs.py`), entry_unbuyable excluded. Excess vs ADV-weighted eligible universe (HAC lag = h).
- **Note:** h=60 not run in this ML pass (cost/time; daily/portfolio evidence already shows h<=20 not tradable
  and h=60 is the only marginal horizon — covered by rule-based walk-forward). Runtime ~24.6 min.

---

## 2. Pooled out-of-sample summary

| model | h | blocks | mean IC | mean IC t | net bps | excess bps (ADV) | excess t (mean) | +excess blocks | ann % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| donch | 5 | 5 | 0.032 | 1.51 | −9.6 | −17.5 | −0.74 | 2/5 | −8.9 |
| lgbm  | 5 | 5 | 0.053 | 4.99 | −19.3 | −27.1 | −1.41 | 2/5 | −9.5 |
| ridge | 5 | 5 | 0.059 | 4.73 | −20.0 | −27.9 | −1.51 | 0/5 | −11.8 |
| xgb   | 5 | 5 | 0.054 | 4.95 | −19.9 | −27.8 | −1.35 | 0/5 | −8.1 |
| linear| 5 | 5 | 0.030 | 1.47 | −32.6 | −40.5 | −1.84 | 0/5 | −14.3 |
| **donch** | **20** | 5 | **0.062** | 1.74 | **178.9** | **+64.4** | **0.91** | **3/5** | **26.9** |
| linear | 20 | 5 | 0.008 | 0.05 | 140.4 | +25.8 | 0.44 | 3/5 | 18.6 |
| lgbm  | 20 | 5 | 0.041 | 2.32 | 112.0 | −2.6 | −0.35 | 3/5 | 13.7 |
| xgb   | 20 | 5 | 0.046 | 2.32 | 101.0 | −13.5 | −0.40 | 3/5 | 19.8 |
| ridge | 20 | 5 | 0.030 | 1.20 | 85.7 | −28.9 | −0.51 | 2/5 | 9.1 |

---

## 3. Block-level detail (excess bps, ADV)

### h = 5
| model | b1 2018-19 | b2 2019-21 | b3 2021-23 | b4 2023-25 | b5 2025-26 | mean |
|---|---:|---:|---:|---:|---:|---:|
| linear | −39.7 | −83.9 | −11.8 | −13.2 | −53.8 | −40.5 |
| ridge  | −25.0 | −55.1 | −5.9  | −25.2 | −28.1 | −27.9 |
| lgbm   | −59.5 | −39.9 | +1.0  | +7.8  | −45.1 | −27.1 |
| xgb    | −39.8 | −34.9 | −3.1  | −7.6  | −53.4 | −27.8 |
| donch  | −15.2 | −47.1 | +3.8  | −45.9 | +17.1 | −17.5 |

### h = 20
| model | b1 2018-19 | b2 2019-21 | b3 2021-23 | b4 2023-25 | b5 2025-26 | mean |
|---|---:|---:|---:|---:|---:|---:|
| linear | +9.6  | −35.1 | +66.2 | +112.5 | −23.9 | +25.8 |
| ridge  | −57.0 | −128.6| −20.5 | +45.3  | +16.5 | −28.9 |
| lgbm   | −96.1 | −32.3 | +18.1 | +62.8  | +34.6 | −2.6 |
| xgb    | −75.3 | +9.1  | +5.9  | +31.0  | −38.4 | −13.5 |
| donch  | +114.5| −18.9 | +181.0| −16.5  | +61.7 | **+64.4** |

---

## 4. Interpretation

1. **ML does NOT beat the simple rule.** At h=20 the single-feature `donch` rule has the best mean
   excess (+64 bps) and the highest ann. return (26.9%). Ridge/lgbm/xgb all have negative mean excess.
2. **Higher IC ≠ higher P&L.** Ridge/lgbm/xgb achieve higher IC t-stats at h=5 (t ~4.7–5.0) than donch
   (1.5), yet every model is net-negative after costs at h=5. Predictive rank information is too small
   / too unstable to overcome 58 bps round trip + turnover.
3. **Overfit / instability signature.** Ridge is worst on economic outcome despite strong IC (negative
   excess in 5/5 blocks at h=5, mean −29 bps at h=20). The models learn cross-sectional relationships
   that do not translate into tradable top-decile spreads net of costs.
4. **No model clears a deployability bar.** Best case (donch h=20) mean excess +64 bps with excess t_mean
   0.91 across 5 blocks — directionally positive, statistically weak, and consistent with the walk-forward
   finding (only h=60 donch was borderline).
5. **Cost is the binding constraint, not model power.** All models show some IC; none convert it to net
   alpha at h=5, and only the lowest-turnover/slowest signal survives at h=20.

---

## 5. Verdict

> **ML VERDICT: NO ADVANTAGE.** Gradient boosting and ridge do not produce a defensible net-of-cost
> alpha and do not outperform the simple 252-day Donchian rule. The limiting factor is economic
> (cost/turnover/horizon), not model capacity. ML results are reported as a negative finding.

**Limitations of this ML pass (reported, not hidden):** no hyperparameter tuning (by design, to avoid
selection bias), only h=5/20 tested (h=60 rule-based walk-forward already covered), rank-normalised
features only, no regime features, no portfolio optimisation. Given the h=5/h=20 economics are
negative even with positive IC, these omissions are unlikely to flip the conclusion.
