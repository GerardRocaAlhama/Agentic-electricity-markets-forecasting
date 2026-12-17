# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **10** · scored days: **9**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-19

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_similar_day | 201.89 | 165.0 | 239.05 |
| naive_d1 | 173.67 | 126.74 | 209.37 |
| naive_d7 | 201.89 | 165.0 | 239.05 |
| lear_prices | 154.15 | 126.16 | 185.18 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 7 | 15.85 | 19.34 | 8.0 | 1.0 |  |  |
| naive_d1 | 7 | 14.87 | 18.83 | 7.6 | 0.938 |  |  |
| naive_d7 | 7 | 17.08 | 21.64 | 8.5 | 1.077 |  |  |
| lear_prices | 7 | 14.38 | 17.37 | 7.6 | 0.907 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 9 | 14.49 | 18.06 | 7.3 | 1.0 |  |  |
| naive_d1 | 9 | 13.72 | 17.64 | 7.0 | 0.947 |  |  |
| naive_d7 | 9 | 20.5 | 25.66 | 9.9 | 1.415 |  |  |
| lear_prices | 9 | 13.39 | 16.55 | 7.0 | 0.924 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 9 | 14.49 | 18.06 | 7.3 | 1.0 |  |  |
| naive_d1 | 9 | 13.72 | 17.64 | 7.0 | 0.947 |  |  |
| naive_d7 | 9 | 20.5 | 25.66 | 9.9 | 1.415 |  |  |
| lear_prices | 9 | 13.39 | 16.55 | 7.0 | 0.924 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

![daily MAE](daily_mae.png)
