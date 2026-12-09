# data · ENTSO-E, Open-Meteo, OMIE gap and ESIOS skeleton · 2026-11-30

**Status:** done (Critic review pending). ESIOS is only a skeleton, waiting for the token.
**Branch / PR:** `claude/project-thread-69k5pg` (branch set by the session) · see PR

## What I did

- `src/aem/data/availability.py`: `cutoff_utc(D)` (12:00 Madrid on D-1) and
  `available_as_of(df, D)`, which filters by `published_at_utc`.
- `src/aem/data/entsoe.py`: REST API client with no new dependencies (own XML parsing).
  Datasets `da_prices` (ES, PT, FR), `load_forecast`, `load_actual`, `ws_forecast`,
  `generation_actual` and `flows` (ES↔FR, ES↔PT). Raw files per month in `data/raw/entsoe/`.
  CLI `backfill | update | rebuild | probe`.
- `src/aem/data/meteo.py`: Open-Meteo Previous Runs (`ecmwf_ifs025`), 12 points in
  `configs/es.yaml`, variables `temperature_2m`, `wind_speed_100m`,
  `shortwave_radiation` and `cloud_cover` with 1 and 2-day lead times.
- `src/aem/data/partitioned.py`: one parquet per month and an `upsert` that only rewrites
  the months that change.
- `src/aem/data/omie.py`: also tries version `.3` of the daily file, adds the `source`
  column and the `fill-gaps` command (fills from ENTSO-E if OMIE does not have the day).
- `src/aem/data/esios.py`: skeleton with token reading and download; no parser.
- Workflows `entsoe-daily.yml` (probe at 07:30, 08:30 and 09:30 UTC, update at 17:45 UTC)
  and `meteo-daily.yml` (06:15 UTC).
- Data in `data/processed/`: ENTSO-E 2019→today and weather since 02/2024, ~33 MB in total.

## What I verified with real data

I verified it with a temporary GitHub Actions workflow, because the session cannot reach
the sources and the token only lives in Actions. Each point has its line in
`docs/decisions.md`.

- OMIE 2025-10-30 only exists as `.3`.
- ENTSO-E A44 for ES mixes the day-ahead (A01) with the IDAs (A07). It is now filtered,
  and ES and PT prices match OMIE on all 100,155 periods of 2019-2026.
- There are 92 and 100-quarter days at the DST changes in every dataset, and the switch
  from 60 to 15 min is visible per dataset.
- Probe at 16:44 Madrid: the D+1 load was already published and wind/solar was not.
- MAPE of the D-1 load forecast against actuals: 1.48 % (as a sanity check).

## Data availability

| Variable | Source | Published (UTC) | Available at 12:00 on D-1? | Test |
|---|---|---|---|---|
| ES load forecast for D | ENTSO-E A65/A01 | 10:00 Madrid on D-1 (legal deadline) | yes | `tests/data/test_entsoe.py::test_no_leak_load_forecast_of_d_is_available` |
| ES wind/solar forecast for D | ENTSO-E A69/A01 | 18:00 Madrid on D-1 (legal deadline, Art. 14.2.d) | **no** (only D-1's) | `::test_no_leak_wind_solar_forecast_of_d_is_not_available` |
| ES/PT/FR prices for D | ENTSO-E A44 | 13:00 Madrid on D-1 | no (only up to D-1) | `::test_no_leak_prices_of_d_not_available` |
| Actual load, generation and flows | ENTSO-E A65/A16, A75, A11 | 01:00 Madrid the next day (conservative bound, see decisions) | only up to D-2 | `::test_no_leak_actuals_only_up_to_d_minus_2` |
| Weather, 2-day lead | Open-Meteo Previous Runs | start + 1 h − 48 h + 10 h | yes, all of D | `tests/data/test_meteo.py::test_no_leak_lead2_covers_whole_day_lead1_does_not` |
| Weather, 1-day lead | Open-Meteo Previous Runs | start + 1 h − 24 h + 10 h | only the first hours of D | same |

## What is left / risks

- **Wind/solar:** ENTSO-E is useless for D. The alternatives are ESIOS (once the token
  arrives) or weather as a proxy.
- D-1 actuals stay out until `probe` has measured REE's delay and revisions. Once there are
  a few weeks of snapshots, the bound can be relaxed.
- `published_at_utc` of ENTSO-E forecasts is the legal deadline, not the observed time, and
  the API returns the latest version. If REE revises a forecast after the cutoff, there is
  a small leak. The daily probe stores a fingerprint of the values to detect revisions.
- The 10 h weather delay is an unverified bound.
- The DuckDB layer (`store.py`) is missing; it goes in its own PR with the `duckdb` dependency.

## Requests to others

- **Human/coordinator:** `omie_da_prices.parquet` is rewritten in full on every daily
  commit. It would be better to split it by month too (I can do it in a Data PR if you
  agree). Also, `CLAUDE.md` says "one per source and dataset, `<source>_<dataset>.parquet`":
  it should be updated to monthly directories.
- **Modeling:** read the directories with `pd.read_parquet("data/processed/entsoe_<x>/")` and
  always filter with `aem.data.availability.available_as_of`. Actual generation is wide
  (`<technology>_mw`).
- **Critic:** focus on the A01/A07 price filter and the `published_at_utc` bounds.

## How to reproduce

```bash
pip install -e ".[dev]"
ruff check src tests && pytest
export ENTSOE_API_KEY=...   # in .env, never on a shared command line
python -m aem.data.entsoe backfill --start 2019-01-01
python -m aem.data.entsoe probe
python -m aem.data.meteo backfill --start 2024-01-01
python -m aem.data.omie fill-gaps
```

## Critic review (PR #3)

Changes: wind/solar at 18:00; actuals with a conservative bound (up to D-2); `probe` with
today's actual load and value snapshots; radiation aligned with the delivery hour; OMIE
with versions .3→.1 in the raw file name; `check_quality` warns about incomplete days;
`omie-daily.yml` does `pull --rebase` before pushing. The stored parquets were recomputed
with the new rules.
