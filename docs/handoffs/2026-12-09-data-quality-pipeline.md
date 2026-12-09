# Data · data quality and hourly pipeline · 2026-12-09

**Status:** done (waiting for review)
**Branch / PR:** `claude/project-thread-ug7pyi` (branch name set by the session)

## What I did

- `src/aem/data/quality.py`: one data-quality check for all 8 processed datasets, with
  severities (error / warning / info) and a Markdown report. Exit code 0 clean, 1 errors
  that do not make the data wrong (late, incomplete), 2 blocking errors.
- `src/aem/data/pipeline.py`: hourly orchestrator. Downloads only the datasets that are
  due, runs the ENTSO-E probe between 07:00 and 12:00 Madrid, keeps going when a source
  fails. Also a `backfill` command for any source and date range.
- `.github/workflows/data-pipeline.yml` replaces `omie-daily.yml`, `entsoe-daily.yml` and
  `meteo-daily.yml`: hourly run, quality report in the run summary, commit unless the data
  is wrong, failed run + GitHub issue `data-pipeline` on any failure, issue closed when
  clean again.
- `configs/data_quality.yaml`: thresholds and the historical gaps found by the audit, each
  with a reason. A gap not listed there fails the run.
- `docs/data-pipeline.md`: runbook (schedule, due times, secrets, common fixes).
- Tests: `tests/data/test_quality.py` (29) and `tests/data/test_pipeline.py` (7).

## What I verified with real data

- Current data passes every blocking check: no duplicates, no out-of-range values, no
  mixed resolutions, OMIE and ENTSO-E ES/PT prices identical over the last 14 days,
  `published_at_utc` before delivery for every forecast row.
- DST days are complete in OMIE (92/100 quarters, 23/25 hours) and in all ENTSO-E
  datasets except the days listed in `configs/data_quality.yaml`.
- GitHub scheduled runs started 8 to 13 hours late (run history 2026-12-02..09). Lines in
  `docs/decisions.md`.
- The ENTSO-E load forecast for D+1 is revised after publication (probe hashes). Line in
  `docs/decisions.md`.

## Data availability (Data and Modeling only)

No new variables. The freshness rules in `quality.default_specs()` use the publication
times already in `docs/decisions.md`.

## What is left / risks

- Gaps to re-download once, after merge (Actions → Data pipeline → backfill, sources
  `entsoe`, start `2026-01-01`): the whole week 2026-11-06..12 of wind and solar forecast,
  and some 2026 days of wind forecast and actuals. They were missing in the 2026-11-30
  backfill; if ENTSO-E has them now they come back and the allowlist entry becomes moot.
- The probe rows from 2026-12-04 on were taken after gate closure (late runs). Do not use
  them to measure "available before 12:00".
- If GitHub skips scheduled runs entirely (not only delays them), freshness errors show
  it, but nothing restarts the run. A free external trigger (for example cron-job.org
  calling `workflow_dispatch`) would remove that risk; it needs a token, so it is the
  human's call.
- GitHub emails each failed scheduled run, so a long outage means hourly emails. The
  issue is only commented when the failure changes.

## Asks for others

- **Human / coordinator:** `CLAUDE.md` (Data row) and `docs/agents.md` still name
  `omie-daily.yml`; the Data workflow is now `data-pipeline.yml`. README line on the
  "OMIE daily ingest" action needs the same change (the English translation PR may be
  the right place).
- **Modeling / forecast:** read `python -m aem.data.quality check` (exit 0) or the open
  `data-pipeline` issue before producing a forecast; `entsoe_load_forecast` may hold
  post-cut-off revisions (see decisions).

## How to reproduce

```bash
pip install -e ".[dev]"
python -m aem.data.quality check                      # report on the current data
python -m aem.data.quality --now 2026-12-09T15:00:00Z check
python -m aem.data.pipeline run --dry-run             # what an hourly run would do now
pytest tests/data/test_quality.py tests/data/test_pipeline.py
```
