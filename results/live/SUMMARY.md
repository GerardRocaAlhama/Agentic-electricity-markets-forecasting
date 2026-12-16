# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **9** · scored days: **8**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-18

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_similar_day | 198.7 | 151.0 | 232.26 |
| naive_d1 | 198.7 | 151.0 | 232.26 |
| naive_d7 | 201.65 | 145.0 | 239.05 |
| lear_prices | 168.1 | 140.88 | 204.41 |

![latest forecast](latest_forecast.png)

## Scores: last 7 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 7 | 13.81 | 16.55 | 6.8 | 1.0 |  |  |
| naive_d1 | 7 | 12.82 | 15.96 | 6.4 | 0.928 |  |  |
| naive_d7 | 7 | 17.65 | 22.06 | 8.4 | 1.278 |  |  |
| lear_prices | 7 | 13.38 | 16.46 | 6.9 | 0.969 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

## Scores: last 30 days

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 8 | 13.08 | 15.96 | 6.4 | 1.0 |  |  |
| naive_d1 | 8 | 12.21 | 15.42 | 6.0 | 0.934 |  |  |
| naive_d7 | 8 | 18.87 | 23.64 | 8.9 | 1.443 |  |  |
| lear_prices | 8 | 13.28 | 16.42 | 6.8 | 1.015 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

## Scores: all

| model | n_days | mae | rmse | smape | rmae | dm_stat | dm_p_value |
|---|---|---|---|---|---|---|---|
| naive_similar_day | 8 | 13.08 | 15.96 | 6.4 | 1.0 |  |  |
| naive_d1 | 8 | 12.21 | 15.42 | 6.0 | 0.934 |  |  |
| naive_d7 | 8 | 18.87 | 23.64 | 8.9 | 1.443 |  |  |
| lear_prices | 8 | 13.28 | 16.42 | 6.8 | 1.015 |  |  |
| ensemble_qh | 2 | 9.07 | 11.37 | 4.6 | 0.818 |  |  |
| lear_load_qh | 2 | 11.14 | 13.45 | 5.7 | 1.005 |  |  |
| lgbm_qh | 2 | 9.89 | 12.11 | 5.0 | 0.892 |  |  |

![daily MAE](daily_mae.png)
