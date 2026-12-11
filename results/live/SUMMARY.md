# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **4** · scored days: **2**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-13

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_similar_day | 210.25 | 166.6 | 243.54 |
| naive_d7 | 210.25 | 166.6 | 243.54 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 2 | 9.71 | 12.62 | 4.8 | 1.0 |  |  |
| naive_d1 | 2 | 9.71 | 12.62 | 4.8 | 1.0 |  |  |
| naive_d7 | 2 | 32.5 | 36.38 | 14.7 | 3.349 |  |  |
| lear_prices | 2 | 9.91 | 13.29 | 5.0 | 1.021 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 2 | 9.71 | 12.62 | 4.8 | 1.0 |  |  |
| naive_d1 | 2 | 9.71 | 12.62 | 4.8 | 1.0 |  |  |
| naive_d7 | 2 | 32.5 | 36.38 | 14.7 | 3.349 |  |  |
| lear_prices | 2 | 9.91 | 13.29 | 5.0 | 1.021 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 2 | 9.71 | 12.62 | 4.8 | 1.0 |  |  |
| naive_d1 | 2 | 9.71 | 12.62 | 4.8 | 1.0 |  |  |
| naive_d7 | 2 | 32.5 | 36.38 | 14.7 | 3.349 |  |  |
| lear_prices | 2 | 9.91 | 13.29 | 5.0 | 1.021 |  |  |

![daily MAE](daily_mae.png)
