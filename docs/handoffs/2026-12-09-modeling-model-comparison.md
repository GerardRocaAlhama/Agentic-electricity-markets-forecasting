# Modeling · model audit and new algorithms · 2026-12-09

**Status:** done
**Branch / PR:** `claude/project-thread-rdu4w8` (set by the session) · PR linked below

## What I did

- Audited the merged LEAR + backtest and the open intra-hour PR #9 for leakage and
  metric honesty: no problem found (details in `docs/decisions.md`, 2026-12-09).
- `src/aem/features/exog.py`: `AsOfDailyMatrix`, the ENTSO-E load forecast as a day × 24 h
  matrix filtered by `published_at_utc` against the cutoff of the target day (whole days only).
- `src/aem/features/daily_design.py`: shared daily design (price lags, exogenous blocks,
  weekday dummies) that refuses prices of the target day.
- `src/aem/models/lear.py`: optional `load=` input (`lear_load`); `lear_prices` unchanged
  (reproduces the old results exactly).
- `src/aem/models/daily_profile.py` (base with rolling window + refit cadence),
  `gbm.py` (LightGBM quantile, `lgbm`), `mlp.py` (`mlp`), `ensemble.py` (median ensemble),
  `quarter_hour.py` (hourly model + 28-day intra-hour profile, usable live).
- `src/aem/models/zoo.py`: stable names and factories `price_col -> Model` for the daily job
  (`lear_prices`, `lear_load`, `lgbm`, `mlp`, `ensemble`, and `*_qh` for 15-min targets).
- `src/aem/evaluation/backtest.py`: stores `q10`/`q90` for models with `predict_quantiles`.
- `src/aem/evaluation/metrics.py`: `pinball`, `interval_metrics` (coverage, width, Winkler).
- `src/aem/evaluation/run_compare.py` and `results/comparison/` (README with the tables).

## What I verified with real data

- Shock test (prices of D and later × −30, day 2026-11-20): `lear_load`, `lgbm`, `mlp`
  forecasts unchanged.
- 0 missing forecasts over 1,795 hourly days and 365 15-min days.
- Hourly official test 2024-2026: ensemble rMAE 0.677, lgbm 0.698, lear_load 0.700,
  lear_prices 0.715, mlp 0.763, naive D-1 0.875. 15 min: ensemble_qh 0.704.
- `lgbm` 80 % interval covers only 56.5 %: not usable as-is.

## Data availability (Data and Modeling only)

| Variable | Source | Published (UTC) | Available at 12:00 CET on D-1? | Test |
|---|---|---|---|---|
| ES prices D-1, D-2, D-3, D-7 | OMIE | 13:00 Madrid on the day before delivery | yes | `tests/models/test_new_models.py::test_ignore_prices_of_d_and_later` |
| ES load forecast for D and D-1 | ENTSO-E A65 | 10:00 Madrid on D-1 (legal deadline; the probe shows it exists before the cutoff, but the stored values are the latest revision, see `docs/decisions.md`) | yes | `tests/features/test_exog.py`, `tests/models/test_new_models.py::test_ignore_load_published_after_cutoff`, `::test_load_of_d_published_late_means_no_forecast` |
| 15-min price profile, last 28 days | OMIE | as above | yes | `tests/models/test_quarter_hour.py::test_profile_ignores_day_d` |
| Weekday, month, hour | calendar | — | yes | — |

## What is left / risks

- Recalibrate the `lgbm` quantiles (conformal on the last 60 days of errors) before showing
  intervals in the daily report.
- Combine the ensemble with the Lasso shape of PR #9 (shape MAE 3.08 vs 3.29); that PR's
  models need stored level forecasts, so they need a live wrapper like `QuarterHourModel`.
- Hyperparameter search for the MLP on 2023 (validation), or drop it if it keeps lagging.
- Add weather forecasts (Open-Meteo, N=2) as inputs; solar is the main gap in summer.
- The live load-based models raise `InsufficientHistoryError` until the load forecast for D
  is in `data/processed/`; the live job retries hourly.

## Requests to others

- **Human / coordinator:** this PR adds the `gbm` extra to `pyproject.toml` (LightGBM, needed
  only by `aem.models.gbm`) and installs it in `ci.yml`. Both files are yours: please check.
- **Daily forecast thread:** once merged, add `lear_load_qh`, `lgbm_qh` and `ensemble_qh` to
  `LIVE_MODELS` (follow-up PR from me if you prefer), and install `.[lear,gbm]` in the job.

## How to reproduce

```bash
pip install -e ".[dev,lear,gbm,viz]"
OMP_NUM_THREADS=1 python -m aem.evaluation.run_compare --jobs 4
pytest tests/features tests/models tests/evaluation
```
