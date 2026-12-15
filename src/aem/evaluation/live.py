"""Live daily forecast: real forecasts issued before the auction, stored write-once.

Usage::

    python -m aem.evaluation.live forecast            # tomorrow (Madrid), every live model
    python -m aem.evaluation.live forecast --day 2026-12-10
    python -m aem.evaluation.live score               # scoreboard from all stored forecasts

How it guarantees "made in advance"
-----------------------------------
- The target day D is a Madrid delivery day. A forecast for D is only written if it is
  issued **before the gate closure** of D (12:00 Europe/Madrid on D-1,
  ``aem.data.availability.cutoff_utc``). After that the command refuses.
- The models only see rows published before both the gate closure and the issue time
  (``available_as_of`` plus ``published_at_utc <= issued_at``), checked with
  ``check_no_leakage``, exactly like the backtest.
- Each model's forecast for D goes to its own file
  ``results/live/forecasts/<YYYY-MM>/<YYYY-MM-DD>/<model>.parquet``, opened in exclusive
  mode: an existing file is never overwritten. The daily workflow also fails if a commit
  would modify or delete an existing forecast file, and git history plus the GitHub
  Actions run id stored in the file show when it was really made.
- A model added later only forecasts from the day it is added: nothing is back-filled.

Scoring (``score``) joins the stored forecasts with the OMIE prices once they are
published and writes the scoreboard (see ``aem.evaluation.scoreboard``).
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import yaml

from aem.data.availability import available_as_of, cutoff_utc
from aem.evaluation.backtest import check_no_leakage, with_price_publication
from aem.models.base import InsufficientHistoryError, Model

MADRID = "Europe/Madrid"
LIVE_DIR = Path("results/live")
FORECAST_COLUMNS = [
    "delivery_start_utc",
    "delivery_date",
    "model",
    "forecast",
    "issued_at_utc",
    "cutoff_utc",
    "history_last_delivery_utc",
    "code_commit",
    "run_id",
]


class LateForecastError(RuntimeError):
    """The forecast would be issued at or after the gate closure of the target day."""


@dataclass
class ForecastRun:
    """What one ``forecast`` call did, model by model."""

    day: date
    written: list[str] = field(default_factory=list)
    skipped_existing: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)


def delivery_slots_utc(day: date, minutes: int = 15) -> pd.DatetimeIndex:
    """Delivery start times (UTC) of the Madrid day ``day``: 92/96/100 quarters with DST."""
    start = pd.Timestamp(day, tz=MADRID).tz_convert("UTC")
    end = pd.Timestamp(day + timedelta(days=1), tz=MADRID).tz_convert("UTC")
    return pd.date_range(start, end, freq=f"{minutes}min", inclusive="left")


def next_delivery_day(now_utc: datetime) -> date:
    """Madrid date of tomorrow, seen from ``now_utc``."""
    return (pd.Timestamp(now_utc).tz_convert(MADRID) + pd.Timedelta(days=1)).date()


def open_target_days(now_utc: datetime) -> list[date]:
    """Delivery days whose gate is still open at ``now_utc``: tomorrow and the day after.

    Tomorrow's gate closes at 12:00 Madrid today; the day after's at 12:00 tomorrow. Running
    every hour and forecasting every open day uses the whole ~23 h window between the
    publication of the last needed prices and the gate, so a run delayed by hours still
    lands before the gate.
    """
    today = pd.Timestamp(now_utc).tz_convert(MADRID).date()
    days = [today + timedelta(days=1), today + timedelta(days=2)]
    return [d for d in days if pd.Timestamp(now_utc) < cutoff_utc(d)]


def forecast_path(root: Path, day: date, model: str) -> Path:
    return root / "forecasts" / f"{day:%Y-%m}" / day.isoformat() / f"{model}.parquet"


def load_prices(config: dict) -> pd.DataFrame:
    """OMIE prices (hourly history + 15-min since Oct 2025) with ``published_at_utc``."""
    prices = pd.read_parquet(config["sources"]["omie"]["processed"])
    return with_price_publication(prices)


def history_as_of(prices: pd.DataFrame, day: date, issued_at: pd.Timestamp) -> pd.DataFrame:
    """Rows a forecaster could see for ``day`` at ``issued_at`` (never after gate closure)."""
    history = available_as_of(prices, day)
    history = history[history["published_at_utc"] <= issued_at]
    check_no_leakage(history, day)
    return history


def make_forecasts(
    prices: pd.DataFrame,
    models: list[Model],
    day: date,
    issued_at: pd.Timestamp,
    code_commit: str = "unknown",
    run_id: str = "local",
) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Forecast ``day`` with every model. Returns (frames by model, errors by model).

    Raises ``LateForecastError`` if ``issued_at`` is not strictly before the gate closure.
    Only ``InsufficientHistoryError`` is caught per model; any other error propagates so
    that bugs are not hidden.
    """
    cut = cutoff_utc(day)
    issued_at = pd.Timestamp(issued_at).tz_convert("UTC")
    if issued_at >= cut:
        raise LateForecastError(f"Forecast for {day} issued at {issued_at}, gate closed {cut}")
    history = history_as_of(prices, day, issued_at)
    target = delivery_slots_utc(day)
    last = history["delivery_start_utc"].max() if len(history) else pd.NaT

    frames, errors = {}, {}
    for model in models:
        try:
            fc = model.fit(history).predict(history, target).reindex(target)
        except InsufficientHistoryError as exc:
            errors[model.name] = str(exc)
            continue
        if fc.isna().any():
            errors[model.name] = f"{int(fc.isna().sum())} missing periods"
            continue
        frames[model.name] = pd.DataFrame({
            "delivery_start_utc": target,
            "delivery_date": day,
            "model": model.name,
            "forecast": fc.to_numpy(dtype=float),
            "issued_at_utc": issued_at,
            "cutoff_utc": cut,
            "history_last_delivery_utc": last,
            "code_commit": code_commit,
            "run_id": run_id,
        })[FORECAST_COLUMNS]
    return frames, errors


def write_once(frame: pd.DataFrame, path: Path) -> None:
    """Write ``frame`` to ``path``; fail if the file already exists (exclusive create)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as fh:
        frame.to_parquet(fh, index=False)


def run_forecast(
    prices: pd.DataFrame,
    models: list[Model],
    day: date,
    issued_at: pd.Timestamp,
    root: Path = LIVE_DIR,
    code_commit: str = "unknown",
    run_id: str = "local",
    clock: Callable[[], pd.Timestamp] | None = None,
) -> ForecastRun:
    """Forecast ``day`` with the models that have no stored forecast yet and store them.

    ``clock`` (default: the real UTC time) is checked again right before each file is
    written: a forecast that finishes after the gate closure is reported, not stored.
    """
    clock = clock or (lambda: pd.Timestamp(datetime.now(UTC)))
    run = ForecastRun(day=day)
    pending = []
    for model in models:
        if forecast_path(root, day, model.name).exists():
            run.skipped_existing.append(model.name)
        else:
            pending.append(model)
    if not pending:
        return run
    frames, run.failed = make_forecasts(prices, pending, day, issued_at, code_commit, run_id)
    cut = cutoff_utc(day)
    for name, frame in frames.items():
        if clock() >= cut:
            run.failed[name] = f"finished after gate closure {cut}, not stored"
            continue
        write_once(frame, forecast_path(root, day, name))
        run.written.append(name)
    return run


def load_live_forecasts(root: Path = LIVE_DIR) -> pd.DataFrame:
    """Every stored live forecast, in long format. Empty frame if there is none yet."""
    files = sorted((root / "forecasts").glob("*/*/*.parquet"))
    if not files:
        return pd.DataFrame(columns=FORECAST_COLUMNS)
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def _git_commit() -> str:
    """HEAD commit, with ``-dirty`` if the working tree has uncommitted changes."""
    import subprocess

    from aem.evaluation.run_naive import _git_commit as commit

    sha = commit()
    try:
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                                capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return sha
    return f"{sha}-dirty" if status.strip() else sha


#: A missing model forecast is only an error once the gate is this close. The load forecast
#: the quarter-hour models need counts as published at 10:00 Madrid on D-1, 2 h before the
#: 12:00 gate (see ``aem.data.entsoe``), so the window must be shorter than 2 h: with 3 h,
#: every run between 09:00 and 10:00 Madrid failed although nothing could be done yet.
#: 1 h leaves a full hour after publication for a run to store the forecast.
URGENT_BEFORE_GATE = pd.Timedelta(hours=1)


def is_urgent(gate: pd.Timestamp, now: pd.Timestamp) -> bool:
    """True when a missing forecast for the day with this gate closure is an error."""
    return gate - now < URGENT_BEFORE_GATE


def _cmd_forecast(args: argparse.Namespace, config: dict) -> int:
    """Forecast every open day (or ``--day``). Exit 1 only for an urgent missing forecast.

    A model that cannot forecast yet (its inputs for D are not published) is retried by
    the next hourly run; that is only an error when the gate is less than
    ``URGENT_BEFORE_GATE`` away.
    """
    from aem.models.registry import live_models

    now = pd.Timestamp(datetime.now(UTC))
    days = [args.day] if args.day else open_target_days(now)
    target = config["target"]
    run_id = os.environ.get("GITHUB_RUN_ID", "local")
    prices = load_prices(config)
    status = 0
    for day in days:
        cut = cutoff_utc(day)
        try:
            run = run_forecast(prices, live_models(target), day, now, args.root,
                               _git_commit(), run_id)
        except LateForecastError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        print(f"Target day {day} (gate closure {cut}), issued {now}")
        print(f"  written: {run.written or '-'}")
        print(f"  already stored: {run.skipped_existing or '-'}")
        urgent = is_urgent(cut, now)
        for name, reason in run.failed.items():
            label = "FAILED" if urgent else "not yet (retried next run)"
            print(f"  {label} {name}: {reason}", file=sys.stderr)
        if run.failed and urgent:
            status = 1
    return status


def _cmd_score(args: argparse.Namespace, config: dict) -> int:
    from aem.evaluation.scoreboard import write_scoreboard

    prices = pd.read_parquet(config["sources"]["omie"]["processed"])
    out = write_scoreboard(load_live_forecasts(args.root), prices, args.root, config["target"])
    print(f"Scoreboard written to {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("configs/es.yaml"))
    parser.add_argument("--root", type=Path, default=LIVE_DIR)
    sub = parser.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("forecast", help="forecast the next delivery day and store it")
    f.add_argument("--day", type=date.fromisoformat, default=None,
                   help="Madrid delivery day (default: tomorrow); refused after gate closure")
    sub.add_parser("score", help="score stored forecasts and write the scoreboard")
    args = parser.parse_args(argv)
    config = yaml.safe_load(args.config.read_text())
    if args.cmd == "forecast":
        return _cmd_forecast(args, config)
    return _cmd_score(args, config)


if __name__ == "__main__":
    sys.exit(main())
