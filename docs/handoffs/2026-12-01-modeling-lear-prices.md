# Modeling · hourly price-only LEAR · 2026-12-01

**Status:** done
**Branch / PR:** `claude/project-thread-susxbr` (set by the session) · PR pending

## What I did

- `src/aem/features/price_lags.py`: local day × 24 h matrix (DST changes normalised with
  data from the same day), lags, dummies and the spread of 24 forecasts over the day's
  actual periods (23/24/25 h or 92/96/100 quarters).
- `src/aem/models/lear.py`: LEAR-ens (windows 56/84/728/1456), asinh with the window's
  median/MAD, LassoLarsIC per hour. Filters `mat.index < day` even if the history contains D.
- `src/aem/evaluation/run_lear.py`: 2022-2026 backtest in parallel blocks (each block
  calls `run_backtest` with the usual cutoff) and 15 min by repeating the hour.
- `src/aem/evaluation/plots.py`: reusable charts.
- `results/lear_prices/` (tables, DM, metadata, charts and README).

## What I verified with real data

- 0 empty forecasts over 1,795 hourly days and 365 at 15 min.
- Hourly rMAE 0.67-0.75 in every year 2022-2026; 0.765 at 15 min, with worse shape than D-1.

## Data availability (Data and Modeling only)

| Variable | Source | Published (UTC) | Available at 12:00 CET on D-1? | Test |
|---|---|---|---|---|
| ES prices of D-1, D-2, D-3, D-7 | OMIE | 13:00 Madrid on the day before delivery | yes | `tests/models/test_lear.py::test_lear_ignores_prices_of_d_and_later`, `::test_lear_drops_rows_of_d_even_if_given`, `tests/features/test_price_lags.py::test_lagged_inputs_never_read_the_day_itself` |
| Day-of-week dummies | calendar | — | yes | — |

## What is left / risks

- Median/MAD shared by inputs and output, computed on the window's target prices (all
  before D). The epftoolbox variant normalises each column separately.
- ~2.4 s per day on one core: daily retraining on Actions fits easily; the full backtest
  does not (it runs locally).
- Next: `models/intrahour.py` (quarter shape) and then LEAR with exogenous inputs.

## Requests to others

- None.

## How to reproduce

```bash
pip install -e ".[dev,lear,viz]"
OMP_NUM_THREADS=1 python -m aem.evaluation.run_lear --jobs 4
pytest tests/features tests/models/test_lear.py
```
