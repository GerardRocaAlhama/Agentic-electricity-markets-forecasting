# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **3** · scored days: **1**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-12

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_similar_day | 220.58 | 192.5 | 256.85 |
| naive_d7 | 220.58 | 192.5 | 256.85 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 1 | 7.96 | 10.94 | 3.7 | 1.0 |  |  |
| naive_d1 | 1 | 7.96 | 10.94 | 3.7 | 1.0 |  |  |
| naive_d7 | 1 | 27.47 | 32.65 | 12.3 | 3.451 |  |  |
| lear_prices | 1 | 12.61 | 16.16 | 6.3 | 1.585 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 1 | 7.96 | 10.94 | 3.7 | 1.0 |  |  |
| naive_d1 | 1 | 7.96 | 10.94 | 3.7 | 1.0 |  |  |
| naive_d7 | 1 | 27.47 | 32.65 | 12.3 | 3.451 |  |  |
| lear_prices | 1 | 12.61 | 16.16 | 6.3 | 1.585 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 1 | 7.96 | 10.94 | 3.7 | 1.0 |  |  |
| naive_d1 | 1 | 7.96 | 10.94 | 3.7 | 1.0 |  |  |
| naive_d7 | 1 | 27.47 | 32.65 | 12.3 | 3.451 |  |  |
| lear_prices | 1 | 12.61 | 16.16 | 6.3 | 1.585 |  |  |

![daily MAE](daily_mae.png)
