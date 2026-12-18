# Historical Decision Impact (V3.6-B.3)

## Scope
PIT-eligible signal observations from verified panel (`.private_v351_tmp/v31_research_rebuilt.parquet`, SHA256 `24d2a1f7caf9864fb8b029f2d45c67cf4955875b6a05cfd249bc2be1fd2865d0`).
Eligibility filter: `eligible & Raw Close>=10 & adv20_rs_m>=10 & not extreme_move & signal not null`.
Total PIT signal observations: **264,988**.

## Threshold crossing counts (mathematical, not realized exits)
| Condition | Count | % of PIT signal obs |
|---|---:|---:|
| centered < 0.0 (== uncentered < 0.5) | 94,820 | 35.782% |
| uncentered < 0.0 | 0 | 0.000% |
| centered < 0.25 (== uncentered < 0.75) | 155,881 | 58.826% |
| uncentered < 0.25 (== centered < -0.25) | 47,637 | 17.977% |
| centered < -0.25 | 47,636 | 17.976% |

## Equivalence checks
- centered < 0.25 count == uncentered < 0.75 count: 155,881 == 155,881 (PASS)
- centered < 0.0 count == uncentered < 0.5 count: 94,820 == 94,820 (PASS)

## Interpretation
- Research CONT_W30_X60_MONTHLY literal rule (`donch_pos_252 < 0.0`): triggers on 35.8% of PIT signal obs (midpoint). If someone mistakenly thought 0.0 meant disabled on centered scale, that is wrong.
- Paper literal rule (`donch_pos_252 < 0.25`): triggers on 58.8% of PIT signal obs (loose). Bottom-quarter (`< -0.25` centered / `< 0.25` uncentered) would trigger on 18.0%.
- Difference between paper literal and bottom-quarter: 155,881 - 47,637 = 108,244 observation-level threshold differences.

## Limitations
- Observation-level threshold crossings only, not realized portfolio trend exits.
- Realized exits depend on holdings, rank exit, min_hold, buffer, rebalance schedule, and path.
- Existing trade logs / held-position decision records were not replayed here (no portfolio replay performed per assignment).
- "Previously executed trend exits / rank exits / exits whose primary reason would change" cannot be fully established from static counts alone; requires authorized portfolio replay.
