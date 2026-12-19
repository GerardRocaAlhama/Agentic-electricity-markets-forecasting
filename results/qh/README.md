# Native 15-minute models: walk-forward backtest (15-min data only)

Generated with `python -m aem.evaluation.run_qh --jobs 4` (~2 min on 4 cores). Target
`price_es` (OMIE Spain, EUR/MWh), 96 quarter-hours per day (92/100 on DST days).

## Protocol

- **Data:** only 15-minute OMIE prices, from **2025-10-01** (start of the 15-min
  day-ahead market). No hourly history is used. Exogenous inputs: REE/ESIOS D+1
  forecasts of peninsular demand, wind and solar PV (indicators 1775/1777/1779).
- **As of the gate.** For delivery day D a model sees prices up to D-1 (published 13:00 on
  D-2) and ESIOS forecasts of a day only if every row of that day was published before
  12:00 Madrid on D-1 (rule: 11:00 Madrid on D-1, see `docs/decisions.md`).
  Tests: `tests/features/test_qh_design.py`, `tests/models/test_qh.py`.
- **Walk-forward, expanding window:** every model is refitted daily on all 15-min days
  before D (LightGBM every 7 days). Training-only months: 2025-10 to 2026-02.
  **Test: 2026-03-01 to 2026-12-17, 292 days, 28,032 quarter-hours.**
- **No tuning on the test:** settings fixed before the run, single run (plus two extra
  LightGBM seeds to check stability: MAE 13.94 and 13.95).
- rMAE = MAE / MAE of the similar-day naive; DM = one-sided Diebold-Mariano on daily
  MAE, Newey-West 7 lags (negative favours the model).

## Models (`aem.models.qh`)

Inputs shared by all: same clock quarter on D-1, D-2, D-7 (lags 96, 192, 672), D-1
mean/min/max/last quarter, weekday dummies (national holidays count as Sunday). With
ESIOS: demand, wind, solar for the quarter (hourly values interpolated to quarter
centres), their daily means, residual load and its change vs D-1.

| Name | What it is |
|---|---|
| `arx_prices_qh` | ARX without exogenous inputs: 96 OLS regressions, one per clock quarter |
| `arx_qh` | Same 96 OLS regressions + ESIOS inputs (classic ARX) |
| `bayes_arx_qh` | Bayesian ARX: same inputs, `BayesianRidge` (Gaussian prior, evidence maximisation), Gaussian predictive q10/q90 |
| `lear_qh` | LEAR-style: Lasso (AIC) per quarter on asinh prices, + the 24 hourly means of D-1 |
| `lgbm_qh` | One LightGBM for all 96 quarters (quarter as a feature), L1 loss, 600 trees |
| `ensemble_qh` | Median of `bayes_arx_qh`, `lear_qh`, `lgbm_qh` (chosen before the run) |

## Results · test 2026-03-01 to 2026-12-17

| Model | MAE | RMSE | rMAE | Shape MAE | DM vs similar day | DM vs `arx_qh` |
|---|---:|---:|---:|---:|---:|---:|
| **lgbm_qh** | **13.91** | **20.38** | **0.528** | **3.31** | −7.4 | −6.5 |
| ensemble_qh | 16.41 | 23.19 | 0.623 | 3.46 | −6.5 | −4.4 |
| bayes_arx_qh | 16.84 | 23.92 | 0.639 | 3.41 | −6.3 | −1.3 (p = 0.10, n.s.) |
| arx_qh | 16.94 | 23.88 | 0.643 | 3.50 | −6.2 | — |
| lear_qh | 18.98 | 26.15 | 0.720 | 4.07 | −4.8 | +5.9 (worse) |
| arx_prices_qh | 20.73 | 30.11 | 0.787 | 3.74 | −4.3 | +9.2 (worse) |
| naive_d1 | 24.25 | 39.53 | 0.920 | 4.04 | | |
| naive_similar_day | 26.35 | 41.83 | 1.000 | 4.16 | | |
| naive_d7 | 34.25 | 50.94 | 1.300 | 4.49 | | |

All DM statistics vs the naives have p < 0.002. `lgbm_qh` has the lowest rMAE in **every**
month of the test (`metrics_by_month.csv`, range 0.39 to 0.73; partial December 0.88).

**Bayesian intervals** (`intervals.csv`): the central 80 % interval of `bayes_arx_qh`
covers **72.2 %** (mean width 42 EUR/MWh): too narrow, Gaussian errors underestimate the
spike tails. Do not present them as 80 % intervals without a conformal correction.

**Against the retired hourly stack** (`legacy_overlap.csv`, 2026-03-01 to 2026-11-30,
the days both cover): `lgbm_qh` 14.08 vs `legacy_ensemble_qh` 20.24 MAE and
`legacy_lear_load_qh` 20.67. Even the plain `arx_qh` (17.21) beats the legacy ensemble.

## Reading (and what it does not prove)

- **The ESIOS forecasts are the main gain.** Same ARX with and without them: 16.94 vs
  20.73 MAE (−18 %). The legacy stack never used wind/solar forecasts. So the comparison
  with the legacy models mixes two changes (15-min-only training *and* new inputs); it
  does **not** show that dropping the 2019-2025 history is harmless. ESIOS is available
  back to 2019, so that ablation (hourly history + ESIOS) is possible and still open.
- **Pooling beats per-quarter models.** One LightGBM over all quarters (~28k-40k rows)
  beats 96 separate regressions (~150-440 rows each). With ~14 months of data that is the
  expected direction: per-quarter models with 20-40 inputs have little data each.
- **Bayesian ARX ≈ OLS ARX** (DM p = 0.10): with this many rows per input the prior
  barely shrinks. Its value is the predictive distribution, which is miscalibrated.
- **`lear_qh` is worse than plain ARX.** Likely the asinh transform around Spain's many
  0 EUR/MWh quarters plus the 24 extra inputs per regression; not tuned, by design.
- **The median ensemble hurts:** two of its three members are clearly weaker than
  `lgbm_qh`. It was fixed before the run, so this is reported, not hidden.
- **Limits of 14 months.** The test covers each season once; the model has seen one
  spring and is tested on the next. Nothing here says how it will do across years.
- **Leakage caveat (ESIOS vintage).** ESIOS returns the latest version of each value. The
  6 days with a pre-/post-gate snapshot (2026-12-10 to 12-17) match the stored values
  exactly, and the stored forecasts have realistic errors vs ENTSO-E actual generation
  (wind nMAE 17 %, solar 21 %), so they are forecasts, not actuals. A post-gate re-run on
  some past days cannot be fully ruled out.

## Files

`forecasts.parquet` (long, with `published_at_utc` = cutoff and q10/q90 for the Bayesian
model), `metrics_test.csv`, `metrics_by_month.csv`, `dm.csv` (vs both naives, `arx_qh`,
`bayes_arx_qh`), `intervals.csv`, `legacy_overlap.csv`, `metadata.json`, two PNG charts.
