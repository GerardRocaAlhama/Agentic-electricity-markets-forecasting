# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **7** · scored days: **5**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-16

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_d7 | 210.12 | 172.71 | 250.0 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 5 | 13.01 | 15.93 | 6.4 | 1.0 |  |  |
| naive_d1 | 5 | 11.63 | 15.06 | 5.8 | 0.894 |  |  |
| naive_d7 | 5 | 22.13 | 26.82 | 10.3 | 1.701 |  |  |
| lear_prices | 5 | 12.43 | 15.82 | 6.3 | 0.955 |  |  |
| ensemble_qh | 1 | 8.49 | 10.51 | 4.5 | 0.714 |  |  |
| lear_load_qh | 1 | 10.9 | 13.88 | 5.8 | 0.917 |  |  |
| lgbm_qh | 1 | 10.83 | 12.47 | 5.5 | 0.911 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 5 | 13.01 | 15.93 | 6.4 | 1.0 |  |  |
| naive_d1 | 5 | 11.63 | 15.06 | 5.8 | 0.894 |  |  |
| naive_d7 | 5 | 22.13 | 26.82 | 10.3 | 1.701 |  |  |
| lear_prices | 5 | 12.43 | 15.82 | 6.3 | 0.955 |  |  |
| ensemble_qh | 1 | 8.49 | 10.51 | 4.5 | 0.714 |  |  |
| lear_load_qh | 1 | 10.9 | 13.88 | 5.8 | 0.917 |  |  |
| lgbm_qh | 1 | 10.83 | 12.47 | 5.5 | 0.911 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 5 | 13.01 | 15.93 | 6.4 | 1.0 |  |  |
| naive_d1 | 5 | 11.63 | 15.06 | 5.8 | 0.894 |  |  |
| naive_d7 | 5 | 22.13 | 26.82 | 10.3 | 1.701 |  |  |
| lear_prices | 5 | 12.43 | 15.82 | 6.3 | 0.955 |  |  |
| ensemble_qh | 1 | 8.49 | 10.51 | 4.5 | 0.714 |  |  |
| lear_load_qh | 1 | 10.9 | 13.88 | 5.8 | 0.917 |  |  |
| lgbm_qh | 1 | 10.83 | 12.47 | 5.5 | 0.911 |  |  |

![daily MAE](daily_mae.png)
