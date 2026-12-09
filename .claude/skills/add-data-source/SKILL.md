---
name: add-data-source
description: Checklist for adding a new data source (ESIOS, ENTSO-E, Open-Meteo or another) to src/aem/data with untouched raw files, tested cleaning, publication time and a parquet in data/processed. Use it as the Data agent.
---

# Add a data source

Use `src/aem/data/omie.py` as the structural model.

1. **Branch** `data/<source>-<dataset>`. Drafts in `.scratch/data/`.
2. **Verify before coding**, with a small real download:
   - format and units (MW, MWh, EUR/MWh, °C…);
   - time zone of the timestamps and resolution (60 or 15 min);
   - **when** each forecast is published (UTC time) and whether the API returns the old
     version (the one that existed at 12:00 CET on D-1) or only the latest.
   Record each item in `docs/decisions.md` (append lines only).
3. **Module** `src/aem/data/<source>.py` with separate functions:
   - `download_*` → stores the raw file untouched in `data/raw/<source>/`;
   - `parse_*` → pure function, raw → clean `DataFrame`;
   - `update` / `backfill` as a CLI (`python -m aem.data.<source> ...`).
4. **Parquet schema** `data/processed/<source>_<dataset>.parquet`:
   - `delivery_start_utc` tz-aware UTC;
   - value columns with a clear unit in the name or in the docstring;
   - `published_at_utc` if it is a forecast (or the time documented in step 2).
5. **Tests** in `tests/data/test_<source>.py`, with a small sample file in
   `tests/data/fixtures/` (never network calls in tests):
   - parsing of a normal day and of 23- and 25-hour days;
   - correct UTC;
   - **no-leakage test**: for a given D, everything selected has
     `published_at_utc` < 12:00 CET on D-1.
6. **Keys**: `os.environ["<SOURCE>_API_KEY"]`, name added to `.env.example` (no value)
   and to the workflow as `secrets.<NAME>`. Never print the key or put it in logged URLs.
7. **Daily pipeline**: if the source must update daily, add the step to the ingestion
   workflow. Respect the verified publication schedule.
8. **Config**: add the path in `configs/es.yaml` → `sources`.
9. `ruff check src tests` and `pytest` green. `handoff` skill with the availability
   table. Small PR; ask for a Critic review.
