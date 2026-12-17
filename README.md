# Agentic Electricity Markets

Forecasting the **day-ahead** electricity price for **Spain at 15-minute resolution**
(Switzerland later), with an honest walk-forward backtest, a daily pipeline on free
GitHub Actions, and an agent that writes a daily market report.

> **Status (December 2026).** Data ingestion runs every day (OMIE, ENTSO-E, Open-Meteo).
> Three naive baselines and an hourly LEAR model are backtested; the intra-hour shape
> model, LightGBM, an MLP and a median ensemble are in review. Next: live daily forecasts with a public scoreboard, then LEAR with
> demand, renewables and weather forecasts.

## The question

How much better than a naive "same price as last week / yesterday" forecast can a model
do with demand, renewables and weather forecasts, now that the European day-ahead market
clears in quarter hours (since 1 October 2025)?

## Headline results

### Native 15-minute models (current, since 2026-12-17)

The project now forecasts the 96 quarter-hours of D directly, with models trained only on
15-minute data (from 2025-10-01) and ESIOS D+1 demand, wind and solar forecasts. Test
2026-03-01 to 2026-12-17 (292 days), same cutoff rules:

| Model | MAE | rMAE |
|---|---:|---:|
| Naive similar day (reference) | 26.35 | 1.000 |
| Naive D-1 | 24.25 | 0.920 |
| ARX, prices only | 20.73 | 0.787 |
| ARX + ESIOS | 16.94 | 0.643 |
| Bayesian ARX + ESIOS | 16.84 | 0.639 |
| **LightGBM, pooled over the 96 quarters + ESIOS** | **13.91** | **0.528** |

Details, caveats and the comparison with the retired hourly stack:
[`results/qh/`](results/qh/README.md). The hourly models below are kept in
`src/aem/legacy/` for reference and no longer run live.

### Retired hourly stack

Backtest with a strict information cutoff (12:00 Madrid on D-1, the auction gate closure).
rMAE is the model's MAE divided by the similar-day naive's MAE on the same periods (lower
is better; below 1 beats the naive). Errors in EUR/MWh.

| Model | Hourly test 2024-01 → 2026-11 MAE | Hourly rMAE | 15-min test 2025-12 → 2026-11 MAE | 15-min rMAE |
|---|---:|---:|---:|---:|
| Naive similar day (reference) | 23.26 | 1.000 | 26.23 | 1.000 |
| Naive D-7 | 29.77 | 1.280 | 33.20 | 1.266 |
| Naive D-1 | 20.35 | 0.875 | 22.93 | 0.874 |
| **LEAR, prices only** | **16.62** | **0.715** | 20.05 | 0.765 |
| LEAR + intra-hour shape *(in review)* | — | — | 19.27 | 0.735 |
| LEAR + load forecast *(in review)* | 16.27 | 0.700 | 19.00¹ | 0.724¹ |
| LightGBM, quantile loss *(in review)* | 16.23 | 0.698 | 19.34¹ | 0.737¹ |
| MLP, 4 seeds *(in review)* | 17.75 | 0.763 | — | — |
| **Median ensemble** (LEAR+load, LightGBM, MLP) *(in review)* | **15.75** | **0.677** | **18.46**¹ | **0.704**¹ |

¹ With the 28-day mean intra-hour profile added on top of the hourly forecast.

Every model beats both the similar-day naive and the stronger D-1 naive with
Diebold-Mariano p < 0.001. The median ensemble is the best so far: about 32 % below the
similar-day naive and 23 % below D-1 on the hourly test, and best in every year from 2022
(energy-crisis stress test) to 2026. Full tables and charts:
[`results/naive/`](results/naive/README.md),
[`results/legacy/lear_prices/`](results/legacy/lear_prices/README.md) and the side-by-side
[`results/legacy/comparison/`](results/legacy/comparison/README.md) (rows marked *in review* come from
an open PR and land with it).

![LEAR vs actual, last week of the 15-min test](results/legacy/lear_prices/qh/forecast_vs_actual_last_week.png)

## Live track record

Backtests can flatter a model; real forecasts cannot. Every day before the 12:00 Madrid
gate closure the pipeline forecasts the next day's 96 quarter hours with each model,
stores the forecast write-once, and scores it once OMIE publishes the actual prices.

- Scoreboard: [`results/live/SUMMARY.md`](results/live/SUMMARY.md) (7-day, 30-day and
  all-time MAE, rMAE and Diebold-Mariano per model). *The live pipeline is being added;
  the link works once it is merged and the first day has been scored.*

## Data

| Source | What | Access | Status |
|---|---|---|---|
| OMIE `marginalpdbc` | ES and PT day-ahead price (hourly until 30/09/2025, 15 min since 01/10/2025) | Public, no token | ✅ daily, since 2019 |
| ENTSO-E Transparency | ES/PT/FR prices, ES load forecast, wind/solar forecast, actual load, generation, cross-border flows | Free token | ✅ daily, since 2019 |
| Open-Meteo Previous Runs | Weather forecasts as issued 1 and 2 days ahead (ECMWF IFS, 12 points in Spain) | No key | ✅ daily, since 02/2024 |
| ESIOS (REE) | Spain's demand, wind and solar forecasts | Free token by email | ⏳ skeleton, waiting for token |

Every forecast row carries `published_at_utc`, so the backtest only sees what existed at
the gate closure. Wind/solar forecasts from ENTSO-E are published at 18:00 on D-1, after
the gate closure, so they are **not** usable for day D (that is why ESIOS and weather
matter). Details and verification notes: [`docs/decisions.md`](docs/decisions.md).

Processed data lives in `data/processed/` (Parquet, UTC; query it with pandas or DuckDB):

- `omie_da_prices.parquet`: one row per clearing period (60 or 15 min).
- `omie_da_prices_hourly.parquet`: continuous hourly series (mean of the quarters).
- `entsoe_<dataset>/` and `meteo_forecast/`: one parquet per month.

## Models

All models share one interface (`src/aem/models/base.py`): `fit(history)` and
`predict(history, target_utc)`, where `history` has already been filtered to what was
published before the cutoff. The backtest retrains every model every day.

### 1. Naive baselines (`src/aem/models/naive.py`)

The benchmark every other model must beat.

- **`naive_similar_day`** (the rMAE reference, as in Lago et al., 2021): Monday, Saturday
  and Sunday copy the same clock time one week earlier (D-7); Tuesday to Friday copy the
  previous day (D-1).
- **`naive_d1`**: always the previous day. **`naive_d7`**: always one week earlier.
- Periods are matched by **Madrid clock time**, not by a fixed UTC offset, so DST changes
  are handled: on 23-hour days the missing hour takes the previous period, on 25-hour
  days the first occurrence of the repeated hour is used.
- Inputs: OMIE prices only. Training: none.

**Finding.** In Spain plain D-1 beats the textbook similar-day rule every year
(hourly rMAE 0.84–0.97): with so much solar and wind, Mondays and weekends look more like
yesterday than like last week. Any serious model must therefore beat D-1, not just the
similar day.

### 2. Hourly LEAR, prices only (`src/aem/models/lear.py`)

LEAR (Lasso Estimated AutoRegressive) is the standard strong baseline in the electricity
price forecasting literature (Lago et al., 2021).

- **Structure:** 24 separate Lasso regressions, one per local hour of the next day.
- **Inputs (103):** the 24 hourly prices of D-1, D-2, D-3 and D-7, plus 7 day-of-week
  dummies (`src/aem/features/price_lags.py`). The price of D-1 is published at ~13:00 on
  D-2, so it is available at the D-1 cutoff.
- **Transform:** `asinh((x - median) / (MAD / 0.6745))`, with the median and MAD fitted on
  each training window only. It tames spikes and copes with zero and negative prices.
- **Regularisation:** λ chosen per hour by LARS + AIC (`sklearn.LassoLarsIC`).
- **Training windows:** an ensemble of four models trained on the last 56, 84, 728 and
  1456 days, averaged. Short windows react to regime changes, long ones are stable.
- **Recalibration:** daily, in the walk-forward backtest.
- **DST days** are normalised to 24 hours using that day's own data only; at 15 min the
  hourly forecast is repeated in the 4 quarters of its hour.
- Nothing was tuned on the test period: windows and lags come from the literature, 2023
  is a validation year and 2022 a stress test.

**Results.** Hourly test 2024-01-01 → 2026-11-30 (1,065 days): MAE 16.62, RMSE 23.38,
rMAE **0.715** (−29 % vs the similar day, −18 % vs D-1). rMAE by year: 2022 0.710 ·
2023 0.712 · 2024 0.673 · 2025 0.722 · 2026 0.746. At 15 min it wins on level (rMAE
0.765) but its **shape** within the hour is worse than D-1's (shape MAE 4.93 vs 3.73),
because a flat hour misses the ramps. It also smooths the extremes (midday prices near
0 EUR/MWh, evening peaks), as expected without renewables and demand inputs.

### 3. Intra-hour shape on top of LEAR (`src/aem/models/intrahour.py`, in review)

Splits each hourly LEAR forecast into 4 quarters.

- **Target:** each quarter's deviation from its hour's mean, learned only from 15-min data
  (since 01/10/2025).
- **Inputs:** the same quarter's deviation on D-1 and D-7, its 7-day and 28-day mean
  (same Madrid clock slot), and the slope of the LEAR forecast around the hour.
- **Model:** 4 Lassos (one per quarter position), λ by AIC, retrained daily. The shape is
  re-centred so each hour's mean stays equal to LEAR's.
- **Results (15-min test 2025-12-01 → 2026-11-30):** shape MAE 4.93 → **3.08** (−38 %,
  now better than D-1's 3.73); total MAE 20.05 → **19.27**, rMAE 0.735. A plain 28-day
  mean profile does most of the work (3.29); the Lasso adds ~6 % on the ramps.

### 4. More models and a median ensemble (in review)

Same walk-forward protocol and test periods; nothing tuned on the test. Full description
and per-year tables in [`results/legacy/comparison/`](results/legacy/comparison/README.md).

- **`lear_load`:** the LEAR above plus the ENTSO-E day-ahead load forecast for D and D-1
  (24 h each). The load forecast for D is published at 10:00 Madrid on D-1, before the
  gate closure. Hourly rMAE 0.700.
- **`lgbm`:** one global LightGBM model with the hour as a feature, trained with quantile
  loss (10 %, 50 %, 90 %; the median is the point forecast). Inputs: same-hour price lags,
  the D-1 profile and its statistics, the load forecast and calendar. 728-day window,
  retrained weekly. Hourly rMAE 0.698.
- **`mlp`:** a feed-forward network (256-128 neurons, 24 outputs), averaged over 4 seeds,
  with the same inputs as `lear_load`; a light version of the epftoolbox DNN without
  hyperparameter search. Weekly retraining. Hourly rMAE 0.763, worse than LEAR.
- **`ensemble`:** the median of `lear_load`, `lgbm` and `mlp` (members fixed in advance).
  Hourly rMAE **0.677**, significantly better than `lear_prices` (DM −5.8).

### Planned

In the order recommended by the [literature review](docs/research/literature-review.md):
weather and ESIOS wind/solar forecasts as inputs → prediction intervals (conformal /
quantile regression averaging, building on LightGBM's quantiles) → the full epftoolbox
DNN.

## Evaluation protocol

- **Walk-forward, day by day** (`src/aem/evaluation/backtest.py`). For each delivery day D
  the model only receives rows with `published_at_utc` before **12:00 Madrid on D-1**
  (11:00 UTC in winter, 10:00 UTC in summer). A guard (`check_no_leakage`) fails the run
  if anything later slips through; tests check that changing prices of D never changes
  the forecast of D.
- **Periods:** hourly test 2024-01-01 → 2026-11-30 (2023 validation, 2022 stress);
  15-min test 2025-12-01 → 2026-11-30.
- **Metrics** (`src/aem/evaluation/metrics.py`): MAE, RMSE, sMAPE (supplementary; unstable
  near 0), **rMAE** vs the similar-day naive, and at 15 min the **shape MAE** (error of each
  quarter's deviation from its hourly mean). All models are compared on exactly the same
  periods.
- **Significance:** one-sided Diebold-Mariano test on the mean daily loss, with a
  Newey-West variance (7 lags).
- Every results folder records the commit, period and config in `metadata.json`.

## How to reproduce

```bash
pip install -e ".[dev,lear,viz]"
make test                                   # ruff + pytest
make backfill                               # OMIE prices since 2019
python -m aem.evaluation.run_naive          # ~1 min  → results/naive/
python -m aem.legacy.evaluation.run_lear --jobs 4  # ~20 min → results/legacy/lear_prices/
```

ENTSO-E needs `ENTSOE_API_KEY` in `.env` (see `.env.example`).

## Daily automation

Everything runs on free GitHub Actions:

| Workflow | When | What |
|---|---|---|
| `Data pipeline` | hourly | Downloads whichever sources are due (OMIE, ENTSO-E, Open-Meteo), re-downloads the last 7 days to catch revisions, runs the data-quality checks, and commits the data only if they pass. A failing check fails the run and opens a `data-pipeline` issue. Running hourly means a delayed GitHub run is covered by the next one. Runbook: [`docs/data-pipeline.md`](docs/data-pipeline.md). |
| `CI` | every push and PR | `ruff` + `pytest` |

## Repository layout

```
configs/            per-zone config
data/raw/           untouched raw downloads (not in git)
data/processed/     clean data (in git)
src/aem/data/       download and cleaning per source
src/aem/features/   features (price lags, calendar)
src/aem/models/     naive, LEAR, intra-hour shape
src/aem/evaluation/ backtest, metrics, charts
results/            backtest outputs (metrics, forecasts, charts)
docs/               decisions, agent organisation, literature review, handoff notes
```

## How it is built

The project is developed by Claude Code agents with fixed roles (Research, Data, Modeling
and a Critic that reviews every Data and Modeling PR for leakage in a fresh session).
See [`docs/agents.md`](docs/agents.md) and [`CLAUDE.md`](CLAUDE.md).
