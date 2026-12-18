# Frozen Threshold Mapping (V3.6-B.4)

**Status: explicitly authorized for upcoming V3.6-B historical validation (literal frozen configs preserved).**

No portfolio replay performed in this assignment. No threshold selected by historical profitability.

## Authorized literal mappings (for future V3.6-B portfolio research)

| Config | Score column (actual) | Literal configured threshold | Actual comparison | Equivalent uncentered threshold | Notes |
|---|---|---:|---|---:|---|
| A — Research (CONT_W30_X60_MONTHLY) | `donch_pos_252` (centered, [-0.5,0.5]) | 0.00 | `donch_pos_252 < 0.00` | 0.50 (`donch_close_252 < 0.50`) | Literal frozen research config preserved. Not reinterpreted as disabled. |
| B — Historical paper approximation | `donch_pos_252` (centered) | 0.25 | `donch_pos_252 < 0.25` | 0.75 (`donch_close_252 < 0.75`) | Literal frozen paper config preserved. Not bottom-quarter. |
| C — Exact calendar paper protocol | `donch_pos_252` (centered) | 0.25 | `donch_pos_252 < 0.25` | 0.75 (`donch_close_252 < 0.75`) | Same literal threshold as B. |

## Preserved ambiguity (original author intent)
- Research `0.0` on centered scale is an active midpoint exit by literal code/config; whether originally intended as "disabled" is unresolved. Preserved as ambiguity.
- Paper `0.25` on centered scale is a loose exit (uncentered 0.75) by literal code/config; whether originally intended as bottom-quarter is unresolved. Preserved as ambiguity.

## Explicit non-actions
- Did NOT reinterpret research threshold as disabled.
- Did NOT substitute bottom-quarter exit.
- Did NOT select thresholds using historical profitability.
- Did NOT run portfolio replay.
