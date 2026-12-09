# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **1** · scored days: **0**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-10

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_similar_day | 210.12 | 172.71 | 250.0 |
| naive_d1 | 210.12 | 172.71 | 250.0 |
| naive_d7 | 234.59 | 202.4 | 310.0 |
| lear_prices | 197.97 | 157.95 | 238.44 |

![latest forecast](latest_forecast.png)

## Scores

No forecast has a published price yet.
