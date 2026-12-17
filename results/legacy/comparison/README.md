# Model comparison: walk-forward backtest against the naive benchmarks

Generated with `python -m aem.legacy.evaluation.run_compare --jobs 4` (~1 h on 4 cores, code at
commit `959e3e5`; later commits only renamed `models/intrahour.py` to
`models/quarter_hour.py` and added tests, with no change to the numbers). Config
`configs/es.yaml`, target `price_es` (OMIE, Spain, EUR/MWh).

## How the test works

- **Walk-forward, one day at a time.** To predict delivery day D, each model only sees
  what was published before **12:00 Madrid on D-1** (the auction gate closure). OMIE prices
  of D count as published at 13:00 on D-1, so the last known prices are those of D-1. The
  ENTSO-E load forecast for D counts as published at 10:00 on D-1 (legal deadline, checked
  against the daily probe), so it can be used.
- **No tuning on the test.** Windows, lags, network size and boosting settings are fixed
  in advance from the literature (`docs/research/literature-review.md`). 2022 is a stress
  test, 2023 is kept for validation, the **official test runs from 2024-01-01 to
  2026-11-30** (1,065 days). The 15-minute test runs from 2025-12-01 to 2026-11-30 (365 days).
- **Same periods for every model.** Metrics only use the periods where all models have a
  forecast (here, all of them: 0 missing forecasts).
- **Metrics.** MAE and RMSE in EUR/MWh; **rMAE** = MAE / MAE of the similar-day naive
  (main metric, below 1 beats the naive); sMAPE in % (unstable near 0 EUR/MWh, frequent at
  Spanish solar noon: reported only as a complement); at 15 min, **shape MAE** = error of
  each quarter's deviation from its hourly mean. Diebold-Mariano (DM) on daily MAE with
  Newey-West variance (7 lags), one-sided: a negative statistic favours the model. This
  is the univariate DM on the daily average loss, not the multivariate DM of Lago et al.
  (2021). Many pairs are tested (14 per resolution) with no multiple-comparison
  correction, so treat p-values near 0.05 as inconclusive.

> **Caveat on the load forecast.** ENTSO-E only returns the latest version of the load
> forecast, so the stored history can include revisions made after the 12:00 cutoff. The
> Critic review measured them at 0.24 to 0.82 % mean absolute against the first probe
> snapshot of each day, and tested how much that can matter (LEAR, 2025-12 to 2026-11):
> price-only MAE 18.96, stored forecast 18.58, stored forecast plus revision-sized noise
> 18.56, perfect knowledge of the **actual** load 18.42. Even perfect foresight gains only
> 0.16 EUR/MWh, so the revisions cannot explain the load models' gain over `lear_prices`.

## The models

| Name | What it is | Inputs | Retraining |
|---|---|---|---|
| `naive_similar_day` | Price of D-7 for Monday, Saturday and Sunday, D-1 otherwise, same Madrid clock time | prices | none |
| `naive_d1`, `naive_d7` | Price of D-1 / D-7 at the same clock time | prices | none |
| `lear_prices` | LEAR (Lago et al., 2021): 24 Lasso regressions, one per hour, on asinh-transformed prices; λ by AIC; average of 4 calibration windows (56, 84, 728, 1,456 days) | prices of D-1, D-2, D-3, D-7 (24 h each) + weekday | daily |
| `lear_load` | Same LEAR, plus the ENTSO-E day-ahead load forecast | + load forecast for D and D-1 (24 h each) | daily |
| `lgbm` | LightGBM gradient boosting, one global model with the hour as a feature, **quantile loss** (10 %, 50 %, 90 %); the point forecast is the median | lags of the same hour, the full D-1 profile and its stats, load forecast for D and D-1 at that hour and its daily mean/min/max, calendar | every 7 days, 728-day window |
| `mlp` | Feed-forward neural network (256-128 neurons, 24 outputs), average of 4 seeds; a light version of the epftoolbox DNN without hyperparameter search | same as `lear_load` | every 7 days, 728-day window |
| `ensemble` | Median of `lear_load`, `lgbm` and `mlp` (members chosen in advance) | — | — |
| `<name>_qh` | 15-min only: the hourly forecast plus the mean intra-hour profile of the last 28 days (how each quarter deviates from its hour's mean) | 15-min prices of the last 28 days | daily |

Without `_qh`, an hourly forecast is repeated in the 4 quarters of its hour.

## Hourly · official test 2024-01-01 to 2026-11-30

| Model | MAE | RMSE | sMAPE % | rMAE | DM vs similar day | DM vs D-1 | DM vs `lear_prices` |
|---|---:|---:|---:|---:|---:|---:|---:|
| **ensemble** | **15.75** | **22.61** | 53.2 | **0.677** | −11.4 | −10.3 | −5.8 |
| lgbm | 16.23 | 23.75 | **53.0** | 0.698 | −11.2 | −10.1 | −1.6 (p = 0.05, not significant) |
| lear_load | 16.27 | 22.79 | 54.7 | 0.700 | −10.2 | −8.3 | −3.3 |
| lear_prices | 16.62 | 23.38 | 54.9 | 0.715 | −10.0 | −8.5 | — |
| mlp | 17.75 | 24.78 | 57.1 | 0.763 | −7.7 | −5.0 | +4.5 (worse) |
| naive_d1 | 20.35 | 31.49 | 61.7 | 0.875 | | | |
| naive_similar_day | 23.26 | 35.51 | 65.5 | 1.000 | | | |
| naive_d7 | 29.77 | 42.76 | 75.9 | 1.280 | | | |

All DM p-values are below 0.001 unless shown. rMAE by year (`hourly/metrics_by_year.csv`):

| Model | 2022 (stress) | 2023 (validation) | 2024 | 2025 | 2026 |
|---|---:|---:|---:|---:|---:|
| ensemble | 0.695 | 0.707 | 0.650 | 0.672 | 0.708 |
| lear_load | 0.696 | 0.707 | 0.662 | 0.701 | 0.732 |
| lgbm | 0.736 | 0.751 | 0.666 | 0.684 | 0.740 |
| lear_prices | 0.710 | 0.712 | 0.673 | 0.722 | 0.746 |
| mlp | 0.805 | 0.768 | 0.735 | 0.738 | 0.813 |
| naive_d1 | 0.875 | 0.917 | 0.841 | 0.898 | 0.884 |

`lear_prices` reproduces exactly the earlier run in `results/lear_prices/` (MAE 16.62,
rMAE 0.715), a check that the new pipeline did not change the protocol.

![Daily MAE, hourly](hourly/daily_mae.png)
![Last week, hourly](hourly/forecast_vs_actual_last_week.png)

## 15 minutes · test 2025-12-01 to 2026-11-30

| Model | MAE | RMSE | rMAE | Shape MAE | DM vs similar day | DM vs D-1 |
|---|---:|---:|---:|---:|---:|---:|
| **ensemble_qh** | **18.46** | **27.23** | **0.704** | **3.29** | −7.0 | −5.2 |
| lear_load_qh | 19.00 | 27.31 | 0.724 | 3.29 | −6.0 | −4.0 |
| ensemble | 19.17 | 28.28 | 0.731 | 4.93 | −6.2 | −4.4 |
| lgbm_qh | 19.34 | 28.97 | 0.737 | 3.29 | −6.5 | −5.0 |
| lear_prices_qh | 19.36 | 27.97 | 0.738 | 3.29 | −5.8 | −3.9 |
| lear_prices | 20.05 | 29.00 | 0.765 | 4.93 | | |
| mlp_qh | 20.96 | 30.08 | 0.799 | 3.29 | −4.6 | −2.1 (p = 0.02) |
| naive_d1 | 22.93 | 37.28 | 0.874 | 3.73 | | |
| naive_similar_day | 26.23 | 41.03 | 1.000 | 3.85 | | |

The shape MAE is the same for every `_qh` model because they share the same profile.
It equals the `lear_profile28` benchmark of the open intra-hour PR (3.29), whose Lasso
shape model reaches 3.08: combining it with the ensemble is the obvious next gain.

![Daily MAE, 15 min](qh/daily_mae.png)
![Last week, 15 min](qh/forecast_vs_actual_last_week.png)

## Intervals (`lgbm`, central 80 % interval q10–q90, `hourly/intervals.csv`)

| Period | Coverage | Mean width (EUR/MWh) | Winkler | Mean pinball |
|---|---:|---:|---:|---:|
| Official test | **56.5 %** (nominal 80 %) | 32.6 | 86.6 | 5.59 |

The intervals are **too narrow**: boosting quantiles fitted in-sample are overconfident.
Both tails are too narrow (about 24 % of prices fall below `q10` and 18 % above `q90`
in every year), most likely because the quantile boosters overfit in-sample. They must not
be shown as 80 % intervals until they are recalibrated (conformal
correction with the last 60 days of errors, literature step 6).

## Reading

- **Yes, we have a valid model.** Every trained model beats both naive benchmarks in every
  year, with DM p < 0.001 (except `mlp` vs D-1 at 15 min). The median **ensemble is the
  best model**: −32 % MAE vs the similar-day naive and −23 % vs D-1 on the hourly test,
  and also significantly better than `lear_prices` alone (DM −5.8).
- **The load forecast helps**: `lear_load` beats `lear_prices` (DM −3.3) in every year.
- **LightGBM** is as good as LEAR with load on average (its edge over `lear_prices` is not
  significant, p = 0.05), better in 2024-2025, worse in 2022, 2023 and 2026:
  the two make different errors, which is why the ensemble gains.
- **The MLP is the weakest** trained model (no hyperparameter search yet). It still adds
  value inside the median ensemble, but on its own it is not worth running.
- **At 15 min, the intra-hour profile is worth ~0.7 EUR/MWh** of MAE for every model
  and brings the shape error below the naive (3.29 vs 3.73).
- Weak spots: summer 2026 (July rMAE 0.99 at 15 min: the solar-noon collapses to ~0 are
  hard to predict without a solar forecast, which ENTSO-E publishes too late) and extreme
  spikes, which every model smooths.

## Files

Each folder (`hourly/`, `qh/`): `forecasts.parquet` (every forecast, long format with
`published_at_utc` = cutoff), `metrics_overall.csv`, `metrics_test.csv`,
`metrics_by_year.csv`, `metrics_by_month.csv`, `dm.csv`, `metadata.json` (commit, periods,
model settings), and the two PNG charts. `hourly/intervals.csv` has the interval metrics.
