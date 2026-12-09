# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)

Generated automatically by `python -m aem.evaluation.live score`. Every forecast here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the out-of-sample track record; the historical backtest is in `results/naive/` and `results/lear_prices/`.

Forecast days stored: **2** · scored days: **0**. rMAE < 1 means better than the naive similar-day forecast (`naive_similar_day`).

## Latest forecast: 2026-12-11

EUR/MWh over the 15-min periods.

| model | mean | min | max |
|---|---|---|---|
| naive_d7 | 239.18 | 198.11 | 300.0 |

![latest forecast](latest_forecast.png)

## Scores

No forecast has a published price yet.
