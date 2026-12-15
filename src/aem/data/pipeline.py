"""Daily data pipeline: download whatever is due, from every source, in one run.

The GitHub Actions workflow ``data-pipeline.yml`` calls this every hour. Each run asks
``aem.data.quality`` which datasets are behind schedule (their next delivery day may
already be published but is not stored yet) and only updates those, so most runs do
nothing and finish in seconds. Why hourly instead of one run per source at a fixed time:
GitHub delays scheduled runs, and in December 2026 the delay reached 8 to 13 hours, so a
single daily run cannot be trusted to land before the 12:00 gate closure. With an hourly
schedule a delayed run is simply covered by the next one.

Every update downloads the last 7 days again, so late revisions by the source are picked
up once a day per dataset; ``quality check --against-git`` reports them.

Commands::

    python -m aem.data.pipeline run              # what is due now
    python -m aem.data.pipeline run --force      # every source, due or not
    python -m aem.data.pipeline run --dry-run    # only print the plan
    python -m aem.data.pipeline backfill --sources entsoe --start 2026-01-01

A failing source does not stop the others; the exit code is 1 if any step failed.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

import pandas as pd

from aem.data import quality

log = logging.getLogger(__name__)

SOURCES = ("omie", "entsoe", "esios", "meteo")
# The ENTSO-E probe records what is published before gate closure (12:00 Madrid).
PROBE_WINDOW = (time(7, 0), time(12, 0))
# The ESIOS probe also runs after the gate, to see whether D+1 values change later.
ESIOS_PROBE_WINDOW = (time(8, 0), time(20, 0))
UPDATE_DAYS = "7"
# The D+1 load forecast counts as published at 10:00 Madrid (aem.data.entsoe), 2 h before
# the gate. GitHub runs the hourly schedule only a few times a day, so a run that lands in
# this morning window waits until its end and then starts the pipeline again, which
# ingests the load forecast in time for the live forecast (see data-pipeline.yml).
LOAD_FORECAST_WAIT = (time(6, 0), time(10, 5))
MADRID = ZoneInfo("Europe/Madrid")
# API keys the sources read from the environment (GitHub Secrets in the workflow).
SECRETS = ("ENTSOE_API_KEY", "ESIOS_API_KEY")


@dataclass(frozen=True)
class Step:
    name: str
    argv: tuple[str, ...]  # arguments for the source module's main()


def plan(due: list[str], now: datetime, force: bool = False) -> list[Step]:
    """Steps to run for the datasets that are due (pure, so it is tested)."""
    specs = quality.default_specs()
    if force:
        due = list(specs)
    by_source: dict[str, list[str]] = {}
    for name in due:
        by_source.setdefault(specs[name].source, []).append(name)

    steps: list[Step] = []
    if "omie" in by_source:
        steps.append(Step("omie", ("update", "--days", UPDATE_DAYS)))
    if "entsoe" in by_source:
        names = sorted(n.removeprefix("entsoe_") for n in by_source["entsoe"])
        steps.append(Step("entsoe", ("--datasets", ",".join(names),
                                     "update", "--days", UPDATE_DAYS)))
    if "omie" in by_source or "entsoe_da_prices" in due:
        # Days OMIE never published are filled from ENTSO-E (same MIBEL auction).
        steps.append(Step("omie", ("fill-gaps",)))
    if "esios" in by_source:
        steps.append(Step("esios", ("update", "--days", UPDATE_DAYS)))
    if "meteo" in by_source:
        steps.append(Step("meteo", ("update", "--days", UPDATE_DAYS)))
    local = now.astimezone(quality.MADRID).time()
    if PROBE_WINDOW[0] <= local < PROBE_WINDOW[1]:
        steps.append(Step("entsoe", ("probe",)))
    if ESIOS_PROBE_WINDOW[0] <= local < ESIOS_PROBE_WINDOW[1]:
        steps.append(Step("esios", ("probe",)))
    return steps


def backfill_plan(sources: list[str], start: str, end: str | None) -> list[Step]:
    steps = []
    for src in sources:
        argv = ["backfill", "--start", start] + (["--end", end] if end else [])
        steps.append(Step(src, tuple(argv)))
        if src == "entsoe":
            steps.append(Step("omie", ("fill-gaps",)))
    return steps


def _entry(source: str) -> Callable[[list[str]], object]:
    # Imported lazily: a broken source module must not stop the others.
    if source == "omie":
        from aem.data import omie
        return omie.main
    if source == "entsoe":
        from aem.data import entsoe
        return entsoe.main
    if source == "esios":
        from aem.data import esios
        return esios.main
    if source == "meteo":
        from aem.data import meteo
        return meteo.main
    raise ValueError(f"unknown source {source}")


def execute(steps: list[Step]) -> list[str]:
    """Run every step; return the ones that failed."""
    failed = []
    for step in steps:
        label = f"{step.name} {' '.join(step.argv)}"
        log.info("::group::%s", label)
        try:
            result = _entry(step.name)(list(step.argv))
            if isinstance(result, int) and result != 0:
                raise RuntimeError(f"exit code {result}")
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - keep going, report below
            # Never print the exception's arguments for HTTP errors: they may carry the
            # request URL, and ENTSO-E puts the token in it. Type only.
            failed.append(label)
            print(f"::error title=Ingest failed::{label}: {type(exc).__name__}")
        finally:
            log.info("::endgroup::")
    return failed


def seconds_to_load_forecast(now: datetime) -> int:
    """Seconds to wait until the end of ``LOAD_FORECAST_WAIT`` (Madrid), 0 outside it."""
    local = now.astimezone(MADRID)
    start, end = LOAD_FORECAST_WAIT
    if not start <= local.time() < end:
        return 0
    target = datetime.combine(local.date(), end, tzinfo=MADRID)
    return int((target - local).total_seconds()) + 1


def secrets_status(environ: dict[str, str] | None = None) -> dict[str, bool]:
    """Whether each API key is present and non-empty. Never returns or logs the values."""
    env = os.environ if environ is None else environ
    return {name: bool(env.get(name, "").strip()) for name in SECRETS}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="aem-pipeline", description=__doc__.splitlines()[0])
    p.add_argument("--now", default=None, help="ISO timestamp, default: now (UTC)")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="update the datasets that are due")
    r.add_argument("--force", action="store_true", help="update every source")
    r.add_argument("--dry-run", action="store_true", help="print the plan only")
    sub.add_parser("wait-seconds",
                   help="print the seconds to wait for the D+1 load forecast (0 = none)")
    b = sub.add_parser("backfill", help="download a date range again")
    b.add_argument("--sources", default=",".join(SOURCES))
    b.add_argument("--start", required=True)
    b.add_argument("--end", default=None)
    b.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)

    now = pd.Timestamp(a.now).to_pydatetime() if a.now else datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)

    if a.cmd == "wait-seconds":
        print(seconds_to_load_forecast(now))
        return 0

    for name, present in secrets_status().items():
        log.info("Secret %s: %s", name, "set" if present else "NOT set")
    if a.cmd == "run":
        due = quality.due_datasets(quality.default_specs(), now)
        log.info("Due now: %s", ", ".join(due) or "nothing")
        steps = plan(due, now, force=a.force)
    else:
        sources = [s.strip() for s in a.sources.split(",") if s.strip()]
        unknown = set(sources) - set(SOURCES)
        if unknown:
            p.error(f"unknown sources {sorted(unknown)}")
        steps = backfill_plan(sources, a.start, a.end)

    for s in steps:
        log.info("Step: %s %s", s.name, " ".join(s.argv))
    if a.dry_run:
        return 0
    failed = execute(steps)
    if failed:
        log.error("Failed steps: %s", failed)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
