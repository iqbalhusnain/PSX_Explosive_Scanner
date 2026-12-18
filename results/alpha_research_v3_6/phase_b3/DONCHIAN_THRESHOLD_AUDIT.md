# Donchian Threshold Audit (V3.6-B.3)

## Signal scales (confirmed)
- `donch_pos_252` (legacy/centered): `((adj_close - rolling_min_adj_close_252) / (rolling_max_adj_close_252 - rolling_min_adj_close_252)) - 0.5`, range [-0.5, +0.5]. (v2 `build_features.py`)
- `donch_close_252` (uncentered): same ratio, range [0,1] (clipped in v31_engine). 
- Relationship: `donch_close_252 = donch_pos_252 + 0.5` (ranking equivalent).

## Engine behavior
`results/alpha_research_v3_1/v31_engine.py`:
- default `score_col = donch_{variant}_{window}` => `donch_close_252` when not overridden.
- default `trend_exit = -1.0`.
- exit rule: `trend = np.isfinite(sc) and sc < cfg.trend_exit` (applies to active score_col). No scale normalization/mapping.

## cfg_for_candidate (historical reconciliation path)
`results/alpha_research_v3_5/run_historical_reconciliation.py`:
- `score_col = c.get('score_col', 'donch_pos_252')` (DEFAULT = centered `donch_pos_252`)
- `trend_exit = float(c.get('trend_exit_donch', -1.0))`

## Case A — Research configuration (CONT_W30_X60_MONTHLY)
- Frozen candidate (`results/alpha_research_v3/configs/frozen_candidates.json`): `trend_exit_donch: 0.0`.
- Actual score_col via `cfg_for_candidate`: `donch_pos_252` (centered).
- Actual executed comparison: `donch_pos_252 < 0.0`.
- Equivalent uncentered: `donch_close_252 < 0.5` (midpoint exit, ACTIVE).
- If interpreted as "disabled" (as 0.0 would be on 0-1 scale), that is wrong because 0.0 is inside centered range and activates a midpoint exit.
- Original intent: **AMBIGUOUS**. Literal code/config is midpoint exit on centered scale. Docs do not explicitly state "midpoint exit" vs "disabled"; engine default `-1.0` shows disabled was representable. Preserve literal frozen config; do not relabel without authorization.

## Case B — Paper configuration
- `results/alpha_research_v3/configs/paper_trading.json`: `"trend_exit": "donch_pos_252 < 0.25"`.
- `results/alpha_research_v3/PAPER_TRADING_PROTOCOL.md`: "Exit: ... or `donch_pos_252 < 0.25`..."
- `results/alpha_research_v3_5/run_cont_w30_spec_compare.py`: sets `paper['trend_exit']=0.25` (keeps score_col from research = `donch_pos_252`).
- Actual executed comparison: `donch_pos_252 < 0.25` (centered).
- Equivalent uncentered: `donch_close_252 < 0.75` (loose exit, 75th percentile of channel).
- Bottom-quarter would be `uncentered < 0.25` == `centered < -0.25`.
- Original intent: **AMBIGUOUS but literally documented**. Code/docs/JSON are internally consistent (`donch_pos_252 < 0.25`). It is NOT bottom-quarter; it is a loose exit. Whether "0.25" was intended as bottom-quarter on 0-1 scale is unresolved by available evidence. Preserve literal frozen config.

## Other frozen candidates
- CONT_W20_X40_WEEKLY: `trend_exit_donch 0.0` on centered score => active midpoint exit (`centered<0.0` == `uncentered<0.5`).
- CONT_W20_X60_BIWEEKLY_VOL: `trend_exit_donch 0.0` on centered score => active midpoint exit.
- CONT_W10_X40_MONTHLY: `trend_exit_donch 0.25` on centered score => `uncentered<0.75`.
- BASE_FIXED60_*: no trend_exit_donch specified; engine default `-1.0` disables.

## Required semantic fix (not applied to frozen configs)
Use explicit `trend_exit_enabled` + score-scale/threshold mapping; never use `0.0` as implicit disable when `0.0` is in-range. Any remap requires authorization. No frozen config silently altered.
