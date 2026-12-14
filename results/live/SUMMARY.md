# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **7** · scored days: **6**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-16

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_similar_day | 207.69 | 168.2 | 267.41 |
| naive_d1 | 207.69 | 168.2 | 267.41 |
| naive_d7 | 210.12 | 172.71 | 250.0 |
| lear_prices | 193.81 | 151.23 | 239.04 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 6 | 12.56 | 15.56 | 6.1 | 1.0 |  |  |
| naive_d1 | 6 | 11.41 | 14.81 | 5.6 | 0.908 |  |  |
| naive_d7 | 6 | 20.42 | 25.17 | 9.6 | 1.626 |  |  |
| lear_prices | 6 | 12.83 | 15.98 | 6.5 | 1.022 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 6 | 12.56 | 15.56 | 6.1 | 1.0 |  |  |
| naive_d1 | 6 | 11.41 | 14.81 | 5.6 | 0.908 |  |  |
| naive_d7 | 6 | 20.42 | 25.17 | 9.6 | 1.626 |  |  |
| lear_prices | 6 | 12.83 | 15.98 | 6.5 | 1.022 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 6 | 12.56 | 15.56 | 6.1 | 1.0 |  |  |
| naive_d1 | 6 | 11.41 | 14.81 | 5.6 | 0.908 |  |  |
| naive_d7 | 6 | 20.42 | 25.17 | 9.6 | 1.626 |  |  |
| lear_prices | 6 | 12.83 | 15.98 | 6.5 | 1.022 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

![daily MAE](daily_mae.png)
