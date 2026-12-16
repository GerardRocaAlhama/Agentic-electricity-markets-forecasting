# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **9** · scored days: **7**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-18

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_d7 | 201.65 | 145.0 | 239.05 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 7 | 12.97 | 15.86 | 6.3 | 1.0 |  |  |
| naive_d1 | 7 | 11.98 | 15.23 | 5.9 | 0.924 |  |  |
| naive_d7 | 7 | 19.35 | 23.95 | 9.1 | 1.492 |  |  |
| lear_prices | 7 | 12.64 | 15.84 | 6.5 | 0.974 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 7 | 12.97 | 15.86 | 6.3 | 1.0 |  |  |
| naive_d1 | 7 | 11.98 | 15.23 | 5.9 | 0.924 |  |  |
| naive_d7 | 7 | 19.35 | 23.95 | 9.1 | 1.492 |  |  |
| lear_prices | 7 | 12.64 | 15.84 | 6.5 | 0.974 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 7 | 12.97 | 15.86 | 6.3 | 1.0 |  |  |
| naive_d1 | 7 | 11.98 | 15.23 | 5.9 | 0.924 |  |  |
| naive_d7 | 7 | 19.35 | 23.95 | 9.1 | 1.492 |  |  |
| lear_prices | 7 | 12.64 | 15.84 | 6.5 | 0.974 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

![daily MAE](daily_mae.png)
