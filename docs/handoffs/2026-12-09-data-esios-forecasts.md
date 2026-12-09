# Data · ESIOS D+1 forecasts · 2026-12-09

**Status:** done (waiting for review)
**Branch / PR:** `data/esios-forecasts`

## What I did

- `src/aem/data/esios.py`: full ingest of REE's day-ahead forecasts (1775 demand, 1777
  wind, 1779 solar PV): monthly raw JSON in `data/raw/esios/`, pure `parse_indicator` and
  `to_dataset`, wide monthly parquet `data/processed/esios_forecast_d1/`, CLI `update`,
  `backfill`, `rebuild`, `probe`, plus `discover` and `sample` for verification.
- Hourly pipeline: ESIOS is updated when due (from 11:00 Madrid) and probed every hour
  from 08:00 to 20:00 Madrid (`data/processed/esios_publication_probe.csv`).
- `aem.data.quality`: new spec `esios_forecast_d1` (freshness: tomorrow by 13:00 Madrid).
  A dataset that does not exist yet is now a non-blocking `missing` error, so a new
  source can never stop the other sources' data from being committed.
- Workflow: `esios` source in backfill, `esios-discover` mode (prints indicators,
  changes nothing), one concurrency queue per branch, issue alerts only on `main`.
- As-of snapshots (asked by the PR 13 review): each ESIOS probe keeps the D+1 values in
  `data/processed/esios_forecast_d1_snapshots/` (`published_at_utc` = when we looked);
  `src/aem/data/snapshots.py` `as_of(df, day)` returns the last copy taken before the
  day's gate, for these and for the existing `entsoe_probe_snapshots/` (ENTSO-E load
  forecast). The quality check warns after 12:00 if tomorrow has no pre-gate copy.
- Tests: `tests/data/test_esios.py` (10), `tests/data/test_snapshots.py` (4) and updated pipeline tests (probe windows).

## What I verified with real data

- Indicator ids, units, `datetime_utc`, geo 8741 and the 10:50 Madrid update time, with
  `esios-discover` runs on GitHub Actions (the key only exists there). Line in
  `docs/decisions.md`.
- The 15-minute indicators 460/541/542 are rewritten during the day, so they are not
  stored.

## Data availability

| Variable | Source | Published (UTC) | Available at 12:00 CET on D-1? | Test |
|---|---|---|---|---|
| `demand_mw`, `wind_mw`, `solar_pv_mw` (D+1, hourly, peninsular) | ESIOS 1775/1777/1779 | rule: 11:00 Madrid on D-1 (seen once at 10:50); `vintage = latest`, may hold post-gate re-runs | first run yes; stored version not verified | `tests/data/test_esios.py::test_no_leakage_d1_forecast_is_available_before_gate` |

## What is left / risks

- Critic review fixes applied: `as_of` keeps empty `psr_type` groups and only accepts
  complete copies; `vintage` column (`latest` / `observed`); extra 11:05 and 11:35 Madrid
  runs. No pre-gate ESIOS copy exists yet (first chance: 2026-12-10 morning).

- `published_at_utc` is a rule (11:00 Madrid on D-1), not observed per day. After a week
  of probe rows, check that `values_updated_at` is always before 11:00 Madrid and that
  the D+1 hash does not change after 12:00. If it does, move the rule or drop the days.
- ESIOS returns only the latest version of each value. For past days that REE re-ran
  after the gate, the stored value may be the re-run. The probe will show how often.
- Forecasts are hourly; the 15-minute shape model has to spread them over quarters.

## Asks for others

- **Modeling / forecast:** for live forecasts and for backtests from 2026-12-09 on, read
  ENTSO-E load and ESIOS forecasts through `aem.data.snapshots.as_of`, not the
  latest-version parquets. `esios_forecast_d1` gives wind and solar forecasts for D that are usable
  before the gate (ENTSO-E's are not). It is a good candidate regressor for LEAR.
- **Critic:** check the 11:00 rule against the probe after a few days.

## How to reproduce

```bash
pip install -e ".[dev]"
pytest tests/data/test_esios.py tests/data/test_pipeline.py
# with ESIOS_API_KEY in the environment:
python -m aem.data.esios sample 1775 1777 1779
python -m aem.data.esios backfill --start 2019-01-01
```
