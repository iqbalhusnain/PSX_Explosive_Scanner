# RELATIVE_STRENGTH_RESEARCH

**Signal timeframe:** daily bars
**Entry:** next session's open
**Holding period:** 1, 2, 3, 5, 10, 20, 60 sessions
**Features:** 8
**Evidence:** `daily_ic.csv`, `fam_composite.csv`, `fam_stability.csv`, `fam_regime.csv`,
`port_results.csv`
**Scripts:** `build_features.py`, `daily_ic.py`, `run_daily_families.py`, `run_portfolio.py`

---

## 0. Verdict

**Relative strength is the family that looked most promising on paper and taught the most
important negative lesson of the programme: benchmark-relative momentum is not a signal, it is
a relabelling. The two things in this family that are genuinely new — low beta and sector
relative — are weak.**

| question | answer |
|---|---|
| Does market-relative momentum beat raw momentum? | **No. It is mathematically identical cross-sectionally.** `rel_mkt_60` and `mom_60` have the same IC to three decimals at every horizon, and `rel_60` and `mom_60` have byte-identical portfolio rows. |
| Why? | Subtracting the equal-weight market return is a **within-date constant**. Ranking `rᵢ − m` is the same as ranking `rᵢ`. The subtraction only matters if the benchmark varies by name. |
| Does low beta predict? | **Yes, and it is the real find here.** `beta_120` IC is −0.058 at 1 day (t −10.9) and **−0.099 at 60 days** (t −2.7). |
| Does sector-relative predict? | **Short-horizon reversal only.** `rel_sec_20` IC is −0.022 at h=5 (t −4.8), fading to zero by h=60. |
| Is anything tradable? | **Not standalone.** Best long-only excess in the family is +15 bps at h=5 and +78 bps at h=60, against a 58 bps round trip. |
| Net effect | **A diagnostic family.** Its value is telling the programme that "relative" only means something against a benchmark that differs by name. |

---

## 1. The 8 features

| feature | definition |
|---|---|
| `rel_mkt_20`, `rel_mkt_60`, `rel_mkt_252` | own return minus equal-weight universe return, over 20/60/252 days |
| `rel_sec_20`, `rel_sec_60` | own return minus own-sector equal-weight return |
| `beta_120` | 120-day slope of stock returns on the equal-weight market |
| `resid_mom_20`, `resid_mom_60` | cumulative residual from the single-factor regression, i.e. beta-adjusted momentum |

All are computed per date; the cross-section is ranked each session.

---

## 2. The identity that invalidates half the family

`rel_mkt_h = ret_h(i) − mkt_ret_h`. For a fixed date, `mkt_ret_h` is the same number for every
stock. So for any two stocks `i, j` on the same date:

```
rel_mkt_h(i) > rel_mkt_h(j)  ⇔  ret_h(i) − m > ret_h(j) − m  ⇔  ret_h(i) > ret_h(j)
```

The cross-sectional ordering is preserved exactly. The IC table confirms it numerically:

| horizon | `mom_60` IC | `rel_mkt_60` IC | identical? |
|---:|---:|---:|---|
| 1 | −0.004 (−0.98) | −0.004 (−0.98) | yes |
| 5 | −0.002 (−0.21) | −0.002 (−0.21) | yes |
| 20 | +0.016 (1.23) | +0.016 (1.23) | yes |
| 60 | +0.036 (1.72) | +0.036 (1.72) | yes |

And in `port_results.csv` the `rel_60` and `mom_60` rows are indistinguishable:

| strategy | h | net | excess | ann | Sharpe | maxDD |
|---|---:|---:|---:|---:|---:|---:|
| `mom_60` | 60 | +374.33 | +1.43 | 9.88 % | 0.42 | −53.05 % |
| `rel_60` | 60 | +374.33 | +1.43 | 9.88 % | 0.42 | −53.05 % |

This is not a bug in the code; it is a property of the definition. It is also a warning: any
research programme that reports "relative strength" and "momentum" as independent factors is
double-counting. In V2 they are one factor, and the honest name for it is momentum.

`resid_mom_60` escapes the identity only because the beta regression is fitted per stock, so the
residual is not a within-date constant. Its IC (+0.038 at h=60) is slightly better than raw
momentum (+0.036), which is the one small piece of evidence that beta-adjustment adds
information.

---

## 3. Rank IC

| feature | h=1 | h=5 | h=20 | h=60 |
|---|---:|---:|---:|---:|
| `beta_120` | **−0.058 (−10.9)** | **−0.052 (−4.8)** | −0.065 (−3.1) | **−0.099 (−2.7)** |
| `rel_mkt_252` | +0.008 (2.25) | +0.018 (2.47) | +0.040 (2.60) | +0.057 (2.09) |
| `rel_sec_20` | −0.008 (−3.19) | **−0.022 (−4.8)** | −0.021 (−2.7) | +0.001 (0.10) |
| `rel_sec_60` | −0.005 (−1.9) | −0.015 (−3.2) | −0.015 (−1.9) | +0.001 (0.06) |
| `rel_mkt_20` | −0.009 (−2.58) | −0.015 (−2.29) | −0.001 (−0.06) | +0.027 (1.90) |
| `resid_mom_20` | −0.009 (−2.35) | −0.017 (−2.60) | −0.005 (−0.38) | +0.026 (1.73) |
| `resid_mom_60` | −0.003 (−0.80) | −0.002 (−0.25) | +0.016 (1.15) | +0.038 (1.72) |

Three genuine effects:

1. **Low beta.** A negative IC on `beta_120` means high-beta names underperform — and the
   effect strengthens with horizon (−0.058 → −0.099). This is the classic betting-against-beta
   result arriving through a different door. It is not the same as low volatility: `beta_120`
   and `vol_20` have a within-date rank correlation of roughly 0.6, so they overlap but are not
   identical, and beta's IC at h=60 is nearly as large as volatility's.
2. **Sector-relative reversal.** `rel_sec_20` at −0.022 (t −4.8) is the strongest *short-horizon*
   signal in the family and it is genuinely different from raw reversal, because the sector
   mean is removed. It means: within a sector, the name that has outperformed its peers over
   the last month gives some of it back over the next week.
3. **One-year relative strength.** `rel_mkt_252` is the momentum identity again, and it inherits
   momentum's weak long-horizon significance.

---

## 4. Family composite

Equal-weight average of the eight features, one sign fitted on the first half at h=5 (positive),
excess over the equal-weight universe:

| h | test IC | test t | top-decile excess | excess t | cost | net |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.016 | 3.58 | −1.7 | −0.73 | 57.6 | −59.3 |
| 5 | 0.022 | 2.70 | −0.1 | −0.01 | 57.6 | −57.7 |
| 20 | 0.017 | 1.16 | +7.3 | 0.18 | 57.6 | −50.3 |
| 60 | −0.009 | −0.41 | −110.3 | −1.13 | 57.6 | −167.9 |

The composite is a wash. That is expected: two of its three market-relative members are
duplicates of momentum, and one of them (`rel_mkt_20`) is a reversal signal with the opposite
sign. The average cancels.

The best *individual* a-priori long book per horizon, from the same artefact:

| h | feature | top-decile excess | t |
|---:|---|---:|---:|
| 1 | `beta_120` (short high beta) | +9.7 | **5.02** |
| 5 | `rel_sec_20` (short sector winners) | +15.2 | **2.17** |
| 20 | `rel_mkt_252` | +39.8 | 0.92 |
| 60 | `rel_mkt_252` | +77.5 | 0.72 |

Only the two short-horizon rows are statistically meaningful, and both are worth less than a
third of the round-trip cost.

---

## 5. Yearly stability

`fam_stability.csv`, composite IC at h=5:

| year | IC | t |
|---|---:|---:|
| 2016 | +0.083 | 2.05 |
| 2017 | +0.017 | 1.07 |
| 2018 | +0.003 | 0.12 |
| 2019 | **−0.008** | −0.26 |
| 2020 | +0.044 | 2.48 |
| 2021 | +0.031 | 1.69 |
| 2022 | +0.004 | 0.18 |
| 2023 | +0.008 | 0.40 |
| 2024 | +0.020 | 1.51 |
| 2025 | +0.032 | 2.23 |
| 2026 | +0.046 | 2.52 |

Ten of eleven positive, but only five years clear t = 2, and the effect is smaller than
reversal or volatility in every year except 2016. The 2016 value is inflated by the short
43-date sample.

---

## 6. Regimes

Composite IC at h=5:

| split | level | IC | t |
|---|---|---:|---:|
| trend | bull | **0.029** | **4.79** |
| trend | bear | 0.013 | 0.98 |
| vol | high | **0.050** | **4.40** |
| vol | mid | 0.012 | 1.26 |
| vol | low | 0.003 | 0.27 |
| breadth | high | **0.042** | **4.68** |
| breadth | mid | 0.022 | 2.57 |
| breadth | low | 0.010 | 0.84 |

Relative strength only works when volatility is high. That is the beta effect again — in
high-vol regimes the spread between high- and low-beta names is widest, so a beta-sorted
ranking has the most to say.

---

## 7. What this means

1. **"Relative strength" is not a factor in this panel.** Against an equal-weight benchmark it
   is momentum; against a sector benchmark it is short-horizon reversal. Neither is new.
2. **The identity is a design constraint for future work.** Any future relative-strength feature
   must be relative to a benchmark that varies by name — sector, size bucket, or beta-matched
   peer group. `rel_sec_20` and `resid_mom_60` are the only two in the panel that satisfy this.
3. **Beta is worth one dedicated test.** The −0.099 IC at 60 days is large. A long-only
   low-beta book was not built in `run_portfolio.py`; `lowvol` is the closest proxy and it is
   reported in `VOLATILITY_RESEARCH.md` §7. If a follow-up programme is run, a `lowbeta` book
   alongside `lowvol` is the single highest-value addition.
4. **No capital should be allocated on this family alone.** Nothing in it clears cost, and the
   one portfolio book that represents it (`rel_60`) is literally the momentum book.

---

## 8. Reproduction

```
python build_features.py      # rel_*, beta_120, resid_mom_*
python daily_ic.py            # feature-level IC
python run_daily_families.py  # composite, yearly stability, regimes
python run_portfolio.py       # rel_60 (identical to mom_60 by construction)
```

A one-line check that the identity holds on your machine:

```
python -c "import pandas as pd; d=pd.read_parquet('daily_ic.csv'); \
print(d[d.feature.isin(['mom_60','rel_mkt_60'])].pivot(index='horizon',columns='feature',values='ic_mean'))"
```
