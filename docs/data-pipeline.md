# Data pipeline and data quality

How the data in `data/processed/` stays complete and up to date every day, and what to do
when the pipeline fails.

## How it runs

`.github/workflows/data-pipeline.yml` runs **every hour** (minute 17, UTC), plus at 11:05
and 11:35 Madrid to copy ESIOS's D+1 forecast before the 12:00 gate. Each run:

1. **Ingest** (`python -m aem.data.pipeline run`). Asks `aem.data.quality` which datasets
   are behind schedule and downloads only those, always re-downloading the last 7 days so
   late revisions are picked up. Between 07:00 and 12:00 Madrid it also records the
   ENTSO-E publication probe, and between 08:00 and 20:00 the ESIOS probe (did REE's
   D+1 values change after the gate?). A failing source does not stop the others.
2. **Quality check** (`python -m aem.data.quality check --against-git HEAD
   --log-revisions`). The Markdown report appears in the run summary.
3. **Commit** `data/processed/` to `main`, unless the check found the data itself wrong
   (exit code 2: duplicates, impossible values, a forecast published after delivery,
   OMIE and ENTSO-E prices disagreeing).
4. **Alert.** If ingest or the check failed, the run fails (GitHub emails the failure)
   and an issue titled "Data pipeline failing" with the label `data-pipeline` is opened,
   or commented when the failure changes. The next clean run closes it.

Hourly, because GitHub starts scheduled runs late (8 to 13 hours late in December 2026).
Most runs find nothing due and finish in under a minute. The repository is public, so
Actions minutes are free.

## When each dataset is due (Madrid time)

| Dataset | Last delivery day expected | Ingest tries from | Fails after |
|---|---|---|---|
| `omie_da_prices` | tomorrow | 13:00 | 15:00 |
| `entsoe_da_prices` (ES, PT, FR) | tomorrow | 13:00 | 16:00 |
| `entsoe_load_forecast` | tomorrow | 10:00 | 12:00 |
| `entsoe_ws_forecast` (wind, solar) | tomorrow | 18:00 | 20:30 |
| `entsoe_load_actual`, `entsoe_generation_actual`, `entsoe_flows` | yesterday | 02:00 | 09:00 |
| `esios_forecast_d1` (REE D+1 demand, wind, solar PV) | tomorrow | 11:00 | 13:00 |
| `meteo_forecast` (12 points, day-1 and day-2 runs) | the day after tomorrow | 06:00 | 14:00 |

Before the "tries from" time the expected day is one day earlier. A day counts as present
when at least 90 % of it is there; the missing periods are reported by the completeness
check instead.

## What the quality check looks at

See the docstring of `src/aem/data/quality.py`. In short: schema and UTC timestamps,
duplicates, completeness of every day in minutes (23 h and 25 h DST days, days that switch
from 60 to 15 minutes), resolution (OMIE hourly before 01/10/2025 and 15 minutes after),
value ranges, empty values over the last 14 days, freshness, `published_at_utc` before
delivery for forecasts, OMIE vs ENTSO-E prices, flat load, and late revisions (logged in
`data/processed/revisions_log.csv`).

## Secrets

Two, both already set (Settings → Secrets and variables → Actions): `ENTSOE_API_KEY` and
`ESIOS_API_KEY`. OMIE and Open-Meteo need no key. The issue alerts use the built-in
`GITHUB_TOKEN`. Every run logs `Secret <NAME>: set / NOT set` (never the value), so the
run log shows whether GitHub delivered each key.

## Common fixes

- **A source was down for a while**: Actions → Data pipeline → Run workflow, mode
  `backfill`, the source and the date range. Mode `refresh` re-downloads the last 7 days
  of every source.
- **A new gap that the source really does not have**: re-download first (above). If it is
  still missing, add the day to `configs/data_quality.yaml` with a reason.
- **Run the check locally**: `python -m aem.data.quality check`, or with
  `--now 2026-12-09T15:00:00Z` to see what it would say at another time.

## As-of snapshots (what existed at the gate)

ENTSO-E and ESIOS only return the latest version of a forecast, and both revise D+1 after
it is first published. So the pipeline keeps copies of the D+1 values as it sees them:

- `data/processed/entsoe_probe_snapshots/`: ENTSO-E load forecast, wind/solar forecast,
  prices and actual load, copied between 07:00 and 12:00 Madrid;
- `data/processed/esios_forecast_d1_snapshots/`: REE's D+1 demand, wind and solar PV,
  copied every hour from 08:00 to 20:00 Madrid.

Each row has `checked_at_utc` (and, for ESIOS, `published_at_utc` equal to it and
`vintage = observed`; the main `esios_forecast_d1` table is `vintage = latest`, i.e. the
version ESIOS returns today, which may postdate the gate).
`aem.data.snapshots.as_of(df, day)` returns the last copy taken before that day's gate,
which is exactly what a forecaster had at 12:00. The quality check warns when a day has no
pre-gate copy. History before the snapshots start only has the latest version.
