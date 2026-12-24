# Phase A.1: interpreting the published quintiles

The checked-in `phase_a1/quantile_analysis.csv` and the quintile tables in
`phase_a1/FINAL_PREDICTIVE_VALIDATION.md` are historical outputs. They regrouped
stocks after excluding missing future prices. The missing-outcome audit formed
groups earlier, so the two tables describe different sets of stocks.

The corrected runner forms quintiles from each configuration's signal universe
before excluding unavailable returns. A date needs at least 40 signals and five
distinct values. Missing observations leave gaps in their original groups;
the top-minus-bottom spread uses only dates with returns in both groups.
The rank IC and predictive gate use a separate calculation.

To refresh the tables with the SHA-verified private panel, run from the repository
root and compare the output separately from the archived results:

```bash
python results/alpha_research_v3_6/run_phase_a1_predictive.py \
  --panel /path/to/v31_research_rebuilt.parquet --out outputs/phase_a1
```
