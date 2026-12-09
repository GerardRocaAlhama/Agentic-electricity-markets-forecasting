# Naives: backtest results

Generated with `python -m aem.evaluation.run_naive` (code at commit `0942abf`, config `configs/es.yaml`).
Information cutoff: 12:00 Madrid on D-1. Prices for D published at 13:00 on D-1.
rMAE reference: `naive_similar_day` (D-7 Mon/Sat/Sun, D-1 Tue-Fri). Breakdown by year and
month in `metrics_by_year.csv` and `metrics_by_month.csv`; DM in `dm.csv`.

## 15 min · test 2025-12-01 to 2026-11-30 (365 days, 35,040 quarters)

| Model | MAE | RMSE | sMAPE % | rMAE | Shape MAE |
|---|---:|---:|---:|---:|---:|
| naive_similar_day | 26.23 | 41.03 | 66.6 | 1.000 | 3.85 |
| naive_d1 | 22.93 | 37.28 | 62.4 | **0.874** | 3.73 |
| naive_d7 | 33.20 | 48.91 | 78.0 | 1.266 | 4.11 |

DM (daily loss, Newey-West with 7 lags, H1: better than similar day): D-1
statistic −2.71, p = 0.003; D-7 not.

![Forecast vs actual](qh/forecast_vs_actual_last_week.png)
![Daily MAE](qh/daily_mae.png)

## Hourly · official test 2024-01-01 to 2026-11-30 (1,065 days)

| Model | MAE | RMSE | sMAPE % | rMAE |
|---|---:|---:|---:|---:|
| naive_similar_day | 23.26 | 35.51 | 65.5 | 1.000 |
| naive_d1 | 20.35 | 31.49 | 61.7 | **0.875** |
| naive_d7 | 29.77 | 42.76 | 75.9 | 1.280 |

DM (Newey-West, 7 lags): D-1 statistic −4.37, p < 0.001. By year (2019-2026, including 2022 as stress) in
`hourly/metrics_by_year.csv`: D-1 beats the similar day every year (rMAE 0.84-0.97).

![Hourly daily MAE](hourly/daily_mae.png)

## Reading

- In Spain the plain D-1 beats the literature's "similar day": Monday, Saturday and Sunday
  look more like the previous day than the previous week (solar and wind matter more than
  the calendar). `naive_similar_day` is kept as the rMAE denominator for comparability
  with Lago et al. (2021), but any model must also beat D-1.
- sMAPE is very high in months with prices near 0 (Feb-2026: 116-132 %): supplementary only.
- Errors rise sharply in Oct-Nov 2026 (MAE ~50 EUR/MWh): high, volatile prices.
