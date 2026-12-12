# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **5** · scored days: **3**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-14

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_similar_day | 225.13 | 195.69 | 276.0 |
| naive_d7 | 225.13 | 195.69 | 276.0 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 3 | 13.44 | 16.38 | 6.6 | 1.0 |  |  |
| naive_d1 | 3 | 9.74 | 12.54 | 4.9 | 0.725 |  |  |
| naive_d7 | 3 | 28.64 | 32.32 | 13.2 | 2.13 |  |  |
| lear_prices | 3 | 12.48 | 15.94 | 6.4 | 0.928 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 3 | 13.44 | 16.38 | 6.6 | 1.0 |  |  |
| naive_d1 | 3 | 9.74 | 12.54 | 4.9 | 0.725 |  |  |
| naive_d7 | 3 | 28.64 | 32.32 | 13.2 | 2.13 |  |  |
| lear_prices | 3 | 12.48 | 15.94 | 6.4 | 0.928 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 3 | 13.44 | 16.38 | 6.6 | 1.0 |  |  |
| naive_d1 | 3 | 9.74 | 12.54 | 4.9 | 0.725 |  |  |
| naive_d7 | 3 | 28.64 | 32.32 | 13.2 | 2.13 |  |  |
| lear_prices | 3 | 12.48 | 15.94 | 6.4 | 0.928 |  |  |

![daily MAE](daily_mae.png)
