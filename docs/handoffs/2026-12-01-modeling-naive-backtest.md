# Modeling · naives and backtest · 2026-12-01

**Status:** done
**Branch / PR:** `claude/project-thread-susxbr` (set by the session) · PR number pending

## What I did

- `src/aem/models/base.py`: `Model` protocol (`fit`, `predict(history, target_utc)`) and
  `InsufficientHistoryError` (the backtest leaves that day as NaN; any other error aborts).
- `src/aem/models/naive.py`: `NaiveSimilarDay` (D-7 Mon/Sat/Sun, D-1 otherwise),
  `NaiveLag(1)` and `NaiveLag(7)`, matching by Madrid clock time (23/25 h days handled).
- `src/aem/evaluation/backtest.py`: daily walk-forward; history filtered with
  `available_as_of` and checked with `check_no_leakage` every day; long output with
  `published_at_utc` = cutoff of D.
- `src/aem/evaluation/metrics.py`: MAE, RMSE, sMAPE, rMAE, 15-min shape MAE, DM on the
  daily loss. `summarize` compares all models on the same periods.
- `src/aem/evaluation/run_naive.py` + `results/naive/` (tables, DM, metadata, charts).

## What I verified with real data

- OMIE ES: 2,465 hourly days + 427 at 15 min, no gaps or NaN; 1 day with 92 and 2 with
  100 quarters. Backtest with no empty forecasts (including 25/10/2026, a 25 h day).
- D-1 beats the similar day in every year 2019-2026 (lines in `docs/decisions.md`).

## Data availability (Data and Modeling only)

| Variable | Source | Published (UTC) | Available at 12:00 CET on D-1? | Test |
|---|---|---|---|---|
| ES price of D-1 and earlier | OMIE | 13:00 Madrid on the day before its delivery (bound) | yes (D-1 comes out on D-2) | `tests/evaluation/test_backtest.py::test_history_stops_at_d_minus_1_and_before_cutoff`, `::test_forecasts_do_not_depend_on_prices_of_d` |

## What is left / risks

- The charts use `matplotlib`, which is not in `pyproject.toml` (it is only imported when
  plotting). Proposal: extra `viz = ["matplotlib>=3.8"]`, in its own PR.
- Next: hourly price-only `models/lear.py` (asinh, windows 56/84/728/1456, 2023
  validation), compared with these naives on the hourly test from 2024.
- The hourly loop takes ~50 s (2,900 days); for LEAR with 4 windows the run time on
  Actions needs watching.

## Requests to others

- **Human:** add the `viz` extra (matplotlib) to `pyproject.toml`.
- **Data:** if possible, store OMIE's actual publication time in the parquet (or verify
  it) to replace the 13:00 bound.

## How to reproduce

```bash
pip install -e ".[dev]" matplotlib
python -m aem.evaluation.run_naive          # ~1 min, writes results/naive/{qh,hourly}
pytest tests/models tests/evaluation
```
