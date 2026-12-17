# Modeling · native quarter-hour models · 2026-12-17

**Status:** done (waiting for review; owner's own ARX/Bayesian model not yet received)
**Branch / PR:** `claude/project-thread-g52icu`

## What I did

- Moved the hourly stack to `src/aem/legacy/` (models, features, run scripts), its tests
  to `tests/legacy/` and its results to `results/legacy/`. Separate commit, no behaviour
  change.
- `src/aem/features/qh_design.py`: 96 Madrid clock slots per day (DST-aware), lags
  96/192/672, D-1 stats, ESIOS D+1 demand/wind/solar interpolated to quarters, as-of
  filter per delivery day.
- `src/aem/models/qh.py`: `arx_prices_qh`, `arx_qh`, `bayes_arx_qh`, `lear_qh`, `lgbm_qh`.
- `src/aem/evaluation/run_qh.py` → `results/qh/` (README has the tables).
- Live registry: naives + `arx_prices_qh`, `arx_qh`, `bayes_arx_qh`, `lgbm_qh`.

## Data availability

| Variable | Source | Published (UTC) | Available at 12:00 CET on D-1? | Test |
|---|---|---|---|---|
| OMIE price D-1, D-2, D-7 | OMIE | 13:00 Madrid on D-2 or earlier | yes | `tests/models/test_qh.py::test_forecast_ignores_prices_of_d_and_later_and_esios_after_d` |
| ESIOS demand/wind/solar for D | ESIOS 1775/1777/1779 | rule 11:00 Madrid on D-1 (latest vintage) | yes (rule) | `tests/features/test_qh_design.py::test_esios_day_published_after_the_gate_is_not_available` |

## What is left / risks

- **Live:** the ESIOS models need D's forecast in `data/processed/` between ~10:50 and
  12:00 Madrid. GitHub cron delays make this window easy to miss (as with the load
  forecast); `arx_prices_qh` always forecasts. Data should make the 11:05/11:35 runs land.
- Owner's ARX / Bayesian logistic model: not in the repo; `arx_qh`/`bayes_arx_qh` are
  stand-ins until its spec arrives.
- Open ablation: does the 2019-2025 hourly history + ESIOS beat 15-min-only training?
- `bayes_arx_qh` 80 % intervals cover 72 %: conformal correction needed.

## Requests to others

- **Critic:** leakage audit of `aem.features.qh_design` / `aem.models.qh` in a fresh session.
- **Data:** make sure ESIOS D+1 lands before the gate every day.

## How to reproduce

```bash
pip install -e ".[dev,lear,gbm,viz]"
pytest tests/features/test_qh_design.py tests/models
python -m aem.evaluation.run_qh --jobs 4
```
