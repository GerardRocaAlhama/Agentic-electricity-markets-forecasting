# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **5** · scored days: **4**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-14

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_similar_day | 225.13 | 195.69 | 276.0 |
| naive_d1 | 201.4 | 151.06 | 243.26 |
| naive_d7 | 225.13 | 195.69 | 276.0 |
| lear_prices | 204.65 | 158.31 | 255.34 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 4 | 13.06 | 15.87 | 6.5 | 1.0 |  |  |
| naive_d1 | 4 | 9.98 | 12.64 | 5.0 | 0.764 |  |  |
| naive_d7 | 4 | 24.46 | 28.88 | 11.4 | 1.873 |  |  |
| lear_prices | 4 | 12.17 | 15.71 | 6.3 | 0.932 |  |  |
| ensemble_qh | 1 | 8.49 | 10.51 | 4.5 | 0.714 |  |  |
| lear_load_qh | 1 | 10.9 | 13.88 | 5.8 | 0.917 |  |  |
| lgbm_qh | 1 | 10.83 | 12.47 | 5.5 | 0.911 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 4 | 13.06 | 15.87 | 6.5 | 1.0 |  |  |
| naive_d1 | 4 | 9.98 | 12.64 | 5.0 | 0.764 |  |  |
| naive_d7 | 4 | 24.46 | 28.88 | 11.4 | 1.873 |  |  |
| lear_prices | 4 | 12.17 | 15.71 | 6.3 | 0.932 |  |  |
| ensemble_qh | 1 | 8.49 | 10.51 | 4.5 | 0.714 |  |  |
| lear_load_qh | 1 | 10.9 | 13.88 | 5.8 | 0.917 |  |  |
| lgbm_qh | 1 | 10.83 | 12.47 | 5.5 | 0.911 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 4 | 13.06 | 15.87 | 6.5 | 1.0 |  |  |
| naive_d1 | 4 | 9.98 | 12.64 | 5.0 | 0.764 |  |  |
| naive_d7 | 4 | 24.46 | 28.88 | 11.4 | 1.873 |  |  |
| lear_prices | 4 | 12.17 | 15.71 | 6.3 | 0.932 |  |  |
| ensemble_qh | 1 | 8.49 | 10.51 | 4.5 | 0.714 |  |  |
| lear_load_qh | 1 | 10.9 | 13.88 | 5.8 | 0.917 |  |  |
| lgbm_qh | 1 | 10.83 | 12.47 | 5.5 | 0.911 |  |  |

![daily MAE](daily_mae.png)
