# Live forecasts (out-of-sample track record)

Real forecasts of the OMIE Spain day-ahead price, made **before the auction gate closure**
(12:00 Madrid on D-1) by `.github/workflows/forecast-daily.yml`, and scored
once OMIE publishes the clearing prices. Unlike `results/naive/` and `results/lear_prices/`
(historical backtests), nothing here is simulated or recomputed after the fact.

**Start here:** [`SUMMARY.md`](SUMMARY.md) (latest forecast, scores, plots).

| File | What it is |
|---|---|
| `forecasts/<YYYY-MM>/<YYYY-MM-DD>/<model>.parquet` | One model's forecast for one delivery day, 92/96/100 quarter-hours. **Write-once.** |
| `scoreboard.csv` | MAE, RMSE, sMAPE, rMAE vs `naive_similar_day` and Diebold-Mariano (from 20 days) for the last 7 days, last 30 days and all days |
| `daily_scores.csv` | MAE and RMSE per model and delivery day |
| `latest_forecast.csv` / `.png` | The newest forecast day, one column per model, Madrid time |
| `daily_mae.png` | Daily MAE per model |
| `SUMMARY.md` | Human-readable summary, regenerated on every run |

## Columns of a stored forecast

`delivery_start_utc`, `delivery_date` (Madrid), `model`, `forecast` (EUR/MWh),
`issued_at_utc`, `cutoff_utc` (gate closure of the day), `history_last_delivery_utc`
(newest price the model saw), `code_commit`, `run_id` (GitHub Actions run, `local` if made
by hand).

## Rules

- The job runs every hour (GitHub can delay scheduled runs by many hours) and forecasts
  every delivery day whose gate is still open, with the models that have not stored it
  yet. A model whose inputs are not published yet waits for the next run; the first
  forecast stored is final.

- A forecast is only stored if `issued_at_utc < cutoff_utc`; the scoreboard ignores any
  row that breaks this.
- Files are created in exclusive mode and the workflow refuses to commit a change to an
  existing one. Their git history shows when each was pushed.
- A model added to `src/aem/models/registry.py` starts forecasting at the next hourly run; past
  days are never back-filled.
- Each model is compared with the reference on the periods both forecast, so adding a
  model does not change the scores of the others.

- CI (`ci.yml`) fails any PR or push to `main` that modifies, deletes or renames a stored
  forecast, so write-once holds for every route into `main`, not only the daily job.

The first forecast (delivery day 2026-12-10) was made by hand from the development branch
at 09:52 UTC on 2026-12-09 (gate closure 11:00 UTC), before the scheduled job existed: its
`run_id` is `local` and its `code_commit` predates the runner (it ran from an uncommitted
tree; runs now record `-dirty`). The independent proof that it was made in advance is
commit `d85297f`, pushed at 09:52 UTC, and the creation time of PR #10 (09:56 UTC). That
PR is merged with a merge commit, not squashed, so the commit stays in `main`'s history.
