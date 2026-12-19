# Hourly price-only LEAR: backtest results

Generated with `python -m aem.legacy.evaluation.run_lear --jobs 4` (code at commit `7cfbbe2`,
config `configs/es.yaml`, ~20 min on 4 cores). Cutoff: 12:00 Madrid on D-1.

**Model**: 24 Lassos (one per local hour), inputs = prices of D-1, D-2, D-3 and D-7
(24 h each) + 7 day dummies; `asinh` with each window's median/MAD; λ by LARS +
AIC; mean of the 56, 84, 728 and 1456-day windows; daily recalibration. Nothing was
tuned by looking at the test (windows and lags from Lago et al., 2021). rMAE against
`naive_similar_day`; DM with Newey-West (7 lags) on the daily loss.

## Hourly · official test 2024-01-01 to 2026-11-30 (1,065 days)

| Model | MAE | RMSE | sMAPE % | rMAE |
|---|---:|---:|---:|---:|
| **lear_prices** | **16.62** | **23.38** | 54.9 | **0.715** |
| naive_d1 | 20.35 | 31.49 | 61.7 | 0.875 |
| naive_similar_day | 23.26 | 35.51 | 65.5 | 1.000 |
| naive_d7 | 29.77 | 42.76 | 75.9 | 1.280 |

DM, H1 = LEAR better: against similar day −10.0; against D-1 −8.5 (p < 0.001 for both).

rMAE by year (`hourly/metrics_by_year.csv`): 2022 (stress) 0.710 · 2023 (validation) 0.712
· 2024 0.673 · 2025 0.722 · 2026 0.746.

![Forecast vs actual, hourly](hourly/forecast_vs_actual_last_week.png)
![Daily MAE, hourly](hourly/daily_mae.png)

## 15 min · test 2025-12-01 to 2026-11-30 (365 days)

Hourly LEAR repeated in the 4 quarters of its hour.

| Model | MAE | RMSE | rMAE | Shape MAE |
|---|---:|---:|---:|---:|
| **lear_prices** | **20.05** | **29.00** | **0.765** | 4.93 |
| naive_d1 | 22.93 | 37.28 | 0.874 | **3.73** |
| naive_similar_day | 26.23 | 41.03 | 1.000 | 3.85 |

DM against similar day −5.13; against D-1 −3.12 (p < 0.001).

![Forecast vs actual, 15 min](qh/forecast_vs_actual_last_week.png)

## Reading

- Price-only LEAR cuts the error by 29 % against the similar day and by 18 % against
  D-1 on the hourly test, consistently across every year, including 2022.
- At 15 min it wins on level but loses on **shape** (4.93 against 3.73 EUR/MWh): repeating
  the hour wipes out the ramps within the hour. That is exactly what the intra-hour model
  (`intrahour.py`) has to fix, the next step.
- LEAR smooths the extremes (it does not reach the ~0 EUR/MWh midday prices or the
  peaks): expected without renewables or demand features, which come in step 5.
