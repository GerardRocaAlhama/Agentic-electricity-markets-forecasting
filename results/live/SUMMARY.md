# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **11** · scored days: **10**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-20

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_similar_day | 201.4 | 151.06 | 243.26 |
| naive_d1 | 46.11 | 3.41 | 115.0 |
| naive_d7 | 201.4 | 151.06 | 243.26 |
| lear_prices | 74.51 | 12.16 | 141.54 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 7 | 35.12 | 61.73 | 25.5 | 1.0 |  |  |
| naive_d1 | 7 | 31.69 | 52.94 | 24.4 | 0.902 |  |  |
| naive_d7 | 7 | 36.34 | 62.49 | 26.1 | 1.035 |  |  |
| lear_prices | 7 | 27.3 | 44.5 | 23.0 | 0.777 |  |  |
| ensemble_qh | 3 | 42.91 | 65.67 | 42.5 | 0.723 |  |  |
| lear_load_qh | 3 | 43.09 | 63.95 | 42.7 | 0.726 |  |  |
| lgbm_qh | 3 | 44.73 | 68.26 | 43.0 | 0.754 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 10 | 28.62 | 52.42 | 19.9 | 1.0 |  |  |
| naive_d1 | 10 | 25.1 | 44.82 | 18.5 | 0.877 |  |  |
| naive_d7 | 10 | 34.03 | 55.2 | 22.2 | 1.189 |  |  |
| lear_prices | 10 | 22.85 | 38.24 | 18.0 | 0.799 |  |  |
| ensemble_qh | 3 | 42.91 | 65.67 | 42.5 | 0.723 |  |  |
| lear_load_qh | 3 | 43.09 | 63.95 | 42.7 | 0.726 |  |  |
| lgbm_qh | 3 | 44.73 | 68.26 | 43.0 | 0.754 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 10 | 28.62 | 52.42 | 19.9 | 1.0 |  |  |
| naive_d1 | 10 | 25.1 | 44.82 | 18.5 | 0.877 |  |  |
| naive_d7 | 10 | 34.03 | 55.2 | 22.2 | 1.189 |  |  |
| lear_prices | 10 | 22.85 | 38.24 | 18.0 | 0.799 |  |  |
| ensemble_qh | 3 | 42.91 | 65.67 | 42.5 | 0.723 |  |  |
| lear_load_qh | 3 | 43.09 | 63.95 | 42.7 | 0.726 |  |  |
| lgbm_qh | 3 | 44.73 | 68.26 | 43.0 | 0.754 |  |  |

![daily MAE](daily_mae.png)
