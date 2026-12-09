"""Automated data-quality checks for every processed dataset.

One entry point for the daily pipeline and for humans::

    python -m aem.data.quality check            # exit 1 on errors, 2 on blocking ones
    python -m aem.data.quality check --against-git HEAD --log-revisions
    python -m aem.data.quality due              # datasets that are stale right now

What is checked (``severity`` in brackets):

* **schema** [error]: required columns, ``delivery_start_utc`` is timezone-aware UTC,
  forecasts carry a non-null ``published_at_utc``.
* **duplicates** [error]: no repeated rows on the dataset's unique key.
* **completeness** [error]: every Madrid delivery day in the history is fully covered,
  measured in minutes (so DST days are 23 h / 25 h, and a day that switches from 60 to
  15 minutes half-way still counts as complete). Known historical gaps are listed in
  ``configs/data_quality.yaml`` with a reason and are reported as ``info``; any *new*
  gap is an error. The current day of an actual (realised) dataset is skipped, since it
  is still being published.
* **resolution** [error]: OMIE and the ES/PT day-ahead prices are hourly before
  01/10/2025 and quarter-hourly from that day on.
* **range** [error]: values inside physical or market limits (harmonised SDAC price
  limits, plausible load, non-negative generation and flows...).
* **nulls** [error]: share of empty values in the core columns over the last
  ``recent_days`` days.
* **freshness** [error]: the last delivery day present is the one that should already be
  published at this time of day (Madrid time). This is what catches a pipeline that has
  stopped updating.
* **published_at** [error]: a forecast must be published before its delivery starts.
* **cross_source** [error]: OMIE and ENTSO-E day-ahead prices for ES and PT agree (same
  auction) over the last ``recent_days`` days.
* **flatline** [warning]: load stuck at the same value for 4 hours or more.
* **revisions** [warning]: values already stored that changed in this run (late
  revisions by the source). Compared against a git revision, optionally logged to
  ``data/processed/revisions_log.csv``.

All the logic is in pure functions that take DataFrames, so it is tested without network.
"""

from __future__ import annotations

import argparse
import io
import logging
import subprocess
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from aem.data.partitioned import read_dataset

log = logging.getLogger(__name__)

MADRID = ZoneInfo("Europe/Madrid")
ROOT = Path(__file__).resolve().parents[3]
PROCESSED_DIR = ROOT / "data" / "processed"
CONFIG = ROOT / "configs" / "data_quality.yaml"
REVISIONS_LOG = PROCESSED_DIR / "revisions_log.csv"
QH_START = date(2025, 10, 1)  # first quarter-hourly delivery day in OMIE / SDAC

# Harmonised SDAC limits (EUR/MWh). Max clearing price was raised to 4000 in 2022.
PRICE_RANGE = (-500.0, 4000.0)

ERROR, WARNING, INFO = "error", "warning", "info"
# Errors that mean the stored data is wrong, not just late or incomplete.
BLOCKING = {"schema", "duplicates", "resolution", "range", "published_at", "cross_source"}


# ----------------------------------------------------------------------- types


@dataclass(frozen=True)
class Issue:
    severity: str
    dataset: str
    check: str
    message: str


@dataclass(frozen=True)
class Freshness:
    """When a new delivery day should be present, in Madrid local time.

    ``offset_days`` is the last delivery day relative to today once ``publish`` has passed
    (e.g. +1 for tomorrow's day-ahead prices). Before ``publish`` the expected last day is
    one day earlier. The ingest tries from ``publish`` on; the check fails only after
    ``deadline``, which leaves room for late publications and delayed runs.
    """

    offset_days: int
    publish: time
    deadline: time

    def expected_last_day(self, now: datetime, strict: bool = True) -> date:
        local = now.astimezone(MADRID)
        cut = self.deadline if strict else self.publish
        base = local.date() + timedelta(days=self.offset_days)
        return base if local.time() >= cut else base - timedelta(days=1)


@dataclass(frozen=True)
class Spec:
    """How to load and check one processed dataset."""

    name: str
    source: str  # module that ingests it: omie, entsoe, esios or meteo
    path: Path
    series: tuple[str, ...]  # columns that identify one time series
    unique: tuple[str, ...]
    values: tuple[str, ...]  # core value columns (nulls, ranges)
    ranges: dict[str, tuple[float, float]]
    freshness: Freshness
    actual: bool = False  # realised data: today is still being published
    forecast: bool = False  # must carry published_at_utc < delivery_start_utc
    fixed_resolution_from_qh: bool = False  # 60 min before QH_START, 15 min after
    loader: Callable[[Path], pd.DataFrame] | None = None
    freshness_by_series: dict[str, Freshness] = field(default_factory=dict)

    def load(self) -> pd.DataFrame:
        return (self.loader or _read)(self.path)


def _read(path: Path) -> pd.DataFrame:
    return read_dataset(path) if path.is_dir() else pd.read_parquet(path)


def _read_meteo(path: Path) -> pd.DataFrame:
    df = read_dataset(path)
    df["delivery_date"] = df["delivery_start_utc"].dt.tz_convert(MADRID).dt.date
    df["resolution_min"] = 60
    return df


def _read_entsoe(path: Path) -> pd.DataFrame:
    df = read_dataset(path)
    if "psr_type" in df.columns:
        df = df.copy()
        df["psr_type"] = df["psr_type"].astype(str)
    return df


ENTSOE_FRESH_PRICES = Freshness(1, time(13, 0), time(16, 0))
ACTUALS_FRESH = Freshness(-1, time(2, 0), time(9, 0))


def default_specs(processed: Path = PROCESSED_DIR) -> dict[str, Spec]:
    """Datasets checked by the daily pipeline (Spain, see configs/es.yaml)."""
    gen_cols = ("nuclear_mw", "solar_mw", "wind_onshore_mw", "gas_mw",
                "hydro_reservoir_mw", "hydro_run_of_river_mw")
    specs = [
        Spec("omie_da_prices", "omie", processed / "omie_da_prices.parquet",
             series=(), unique=("delivery_start_utc", "resolution_min"),
             values=("price_es", "price_pt"),
             ranges={"price_es": PRICE_RANGE, "price_pt": PRICE_RANGE},
             freshness=Freshness(1, time(13, 0), time(15, 0)),
             fixed_resolution_from_qh=True),
        Spec("entsoe_da_prices", "entsoe", processed / "entsoe_da_prices",
             series=("zone",), unique=("zone", "delivery_start_utc", "resolution_min"),
             values=("price_eur_mwh",), ranges={"price_eur_mwh": PRICE_RANGE},
             freshness=ENTSOE_FRESH_PRICES, loader=_read_entsoe),
        Spec("entsoe_load_forecast", "entsoe", processed / "entsoe_load_forecast",
             series=("zone",), unique=("zone", "delivery_start_utc", "resolution_min"),
             values=("load_mw",), ranges={"load_mw": (10_000, 55_000)},
             freshness=Freshness(1, time(10, 0), time(12, 0)), forecast=True,
             loader=_read_entsoe),
        Spec("entsoe_ws_forecast", "entsoe", processed / "entsoe_ws_forecast",
             series=("zone", "psr_type"),
             unique=("zone", "psr_type", "delivery_start_utc", "resolution_min"),
             values=("forecast_mw",), ranges={"forecast_mw": (0, 60_000)},
             freshness=Freshness(1, time(18, 0), time(20, 30)), forecast=True,
             loader=_read_entsoe),
        Spec("entsoe_load_actual", "entsoe", processed / "entsoe_load_actual",
             series=("zone",), unique=("zone", "delivery_start_utc", "resolution_min"),
             values=("load_mw",), ranges={"load_mw": (10_000, 55_000)},
             freshness=ACTUALS_FRESH, actual=True, loader=_read_entsoe),
        Spec("entsoe_generation_actual", "entsoe", processed / "entsoe_generation_actual",
             series=("zone",), unique=("zone", "delivery_start_utc", "resolution_min"),
             values=gen_cols, ranges={c: (0, 60_000) for c in gen_cols},
             freshness=ACTUALS_FRESH, actual=True, loader=_read_entsoe),
        Spec("entsoe_flows", "entsoe", processed / "entsoe_flows",
             series=("from_zone", "to_zone"),
             unique=("from_zone", "to_zone", "delivery_start_utc", "resolution_min"),
             values=("flow_mw",), ranges={"flow_mw": (0, 15_000)},
             freshness=ACTUALS_FRESH, actual=True, loader=_read_entsoe),
        Spec("esios_forecast_d1", "esios", processed / "esios_forecast_d1",
             series=("zone",), unique=("zone", "delivery_start_utc", "resolution_min"),
             values=("demand_mw", "wind_mw", "solar_pv_mw"),
             ranges={"demand_mw": (10_000, 55_000), "wind_mw": (0, 35_000),
                     "solar_pv_mw": (0, 45_000)},
             # REE's D+1 run: observed 10:50 Madrid on D-1.
             freshness=Freshness(1, time(11, 0), time(13, 0)), forecast=True,
             loader=_read_entsoe),
        Spec("meteo_forecast", "meteo", processed / "meteo_forecast",
             series=("location", "lead_days"),
             unique=("location", "lead_days", "model", "delivery_start_utc"),
             values=("temperature_2m", "wind_speed_100m", "shortwave_radiation",
                     "cloud_cover"),
             ranges={"temperature_2m": (-30, 50), "wind_speed_100m": (0, 80),
                     "shortwave_radiation": (0, 1_400), "cloud_cover": (0, 100)},
             # previous_day2 for D+2 exists once the D 00Z run is out (~10:00 UTC).
             freshness=Freshness(2, time(6, 0), time(14, 0)), forecast=True,
             loader=_read_meteo),
    ]
    return {s.name: s for s in specs}


# ---------------------------------------------------------------------- config


@dataclass(frozen=True)
class Config:
    recent_days: int = 14
    max_null_share: float = 0.05
    known_gaps: dict[str, dict[date, str]] = field(default_factory=dict)  # dataset->day->why

    def known(self, dataset: str, series: str, day: date) -> str | None:
        for key in (f"{dataset}/{series}", dataset):
            reason = self.known_gaps.get(key, {}).get(day)
            if reason:
                return reason
        return None


def load_config(path: Path = CONFIG) -> Config:
    if not path.exists():
        return Config()
    raw = yaml.safe_load(path.read_text()) or {}
    gaps: dict[str, dict[date, str]] = {}
    for item in raw.get("known_gaps", []):
        key = item["dataset"] + (f"/{item['series']}" if item.get("series") else "")
        for d in item["days"]:
            gaps.setdefault(key, {})[pd.Timestamp(d).date()] = item["reason"]
    return Config(recent_days=int(raw.get("recent_days", 14)),
                  max_null_share=float(raw.get("max_null_share", 0.05)),
                  known_gaps=gaps)


# ---------------------------------------------------------------------- helpers


def day_minutes(d: date) -> int:
    """Minutes in a Madrid delivery day: 1380, 1440 or 1500 (DST days)."""
    # Convert to UTC first: subtracting two datetimes with the same tzinfo ignores DST.
    start = datetime.combine(d, time(0), tzinfo=MADRID).astimezone(UTC)
    end = datetime.combine(d + timedelta(days=1), time(0), tzinfo=MADRID).astimezone(UTC)
    return int((end - start).total_seconds() // 60)


def series_label(key: object, cols: Iterable[str]) -> str:
    cols = tuple(cols)
    if not cols:
        return ""
    parts = key if isinstance(key, tuple) else (key,)
    return "/".join(str(p) for p in parts)


def _groups(df: pd.DataFrame, cols: tuple[str, ...]):
    if not cols:
        yield "", df
        return
    for key, g in df.groupby(list(cols), sort=True):
        yield series_label(key, cols), g


def _sample(items: list, n: int = 5) -> str:
    head = ", ".join(str(i) for i in items[:n])
    return head + (f" (+{len(items) - n} more)" if len(items) > n else "")


# ----------------------------------------------------------------------- checks


def check_schema(spec: Spec, df: pd.DataFrame) -> list[Issue]:
    needed = {"delivery_start_utc", "delivery_date", "resolution_min",
              *spec.unique, *spec.values, *spec.series}
    if spec.forecast:
        needed.add("published_at_utc")
    missing = sorted(needed - set(df.columns))
    if missing:
        return [Issue(ERROR, spec.name, "schema", f"missing columns {missing}")]
    out = []
    tz = getattr(df["delivery_start_utc"].dtype, "tz", None)
    if tz is None or str(tz) != "UTC":
        out.append(Issue(ERROR, spec.name, "schema",
                         f"delivery_start_utc must be tz-aware UTC, got {tz}"))
    if spec.forecast and df["published_at_utc"].isna().any():
        out.append(Issue(ERROR, spec.name, "schema",
                         f"{int(df['published_at_utc'].isna().sum())} rows without "
                         "published_at_utc"))
    return out


def check_duplicates(spec: Spec, df: pd.DataFrame) -> list[Issue]:
    n = int(df.duplicated(list(spec.unique)).sum())
    # The same instant stored at two resolutions would also double count.
    key = [c for c in spec.unique if c != "resolution_min"]
    n_res = int(df.duplicated(key).sum()) - n
    out = []
    if n:
        out.append(Issue(ERROR, spec.name, "duplicates", f"{n} duplicated rows on {spec.unique}"))
    if n_res > 0:
        out.append(Issue(ERROR, spec.name, "duplicates",
                         f"{n_res} instants stored at more than one resolution"))
    return out


def coverage(df: pd.DataFrame, series: tuple[str, ...]) -> pd.DataFrame:
    """Minutes covered per series and Madrid delivery day, against the day's length."""
    cols = [*series, "delivery_date"]
    cov = df.groupby(cols, sort=True)["resolution_min"].sum().rename("minutes").reset_index()
    cov["expected"] = cov["delivery_date"].map(day_minutes)
    return cov


def check_completeness(spec: Spec, df: pd.DataFrame, cfg: Config, now: datetime,
                       settle_days: int = 7) -> list[Issue]:
    """Every delivery day between the first one and the last one due must be complete.

    Edges are not gaps: a partial first day (the source's archive starts mid-day) and days
    after the last one due (a forecast horizon that ends mid-day, today's actuals) are
    skipped. Gaps in the last ``settle_days`` are warnings, because the daily refresh
    downloads those days again and the source may still fill them.
    """
    today = now.astimezone(MADRID).date()
    out: list[Issue] = []
    cov = coverage(df, spec.series)
    for label, g in _groups(cov, spec.series):
        g = g.sort_values("delivery_date")
        first = g["delivery_date"].iloc[0]
        if g["minutes"].iloc[0] < g["expected"].iloc[0]:
            first += timedelta(days=1)
        fresh = spec.freshness_by_series.get(label, spec.freshness)
        last = min(g["delivery_date"].iloc[-1], fresh.expected_last_day(now, strict=False))
        if last < first:
            continue
        have = dict(zip(g["delivery_date"], g["minutes"], strict=True))
        bad, settling, known = [], [], []
        for d in pd.date_range(first, last, freq="D").date:
            minutes, exp = have.get(d, 0), day_minutes(d)
            if minutes == exp:
                continue
            what = f"{d} ({minutes}/{exp} min)"
            if cfg.known(spec.name, label, d):
                known.append(what)
            elif d >= today - timedelta(days=settle_days):
                settling.append(what)
            else:
                bad.append(what)
        name = f"{spec.name}{'/' + label if label else ''}"
        if bad:
            out.append(Issue(ERROR, spec.name, "completeness",
                             f"{name}: {len(bad)} incomplete or missing days: {_sample(bad)}"))
        if settling:
            out.append(Issue(WARNING, spec.name, "completeness",
                             f"{name}: recent days not complete yet: {_sample(settling)}"))
        if known:
            out.append(Issue(INFO, spec.name, "completeness",
                             f"{name}: {len(known)} known source gaps "
                             f"(configs/data_quality.yaml)"))
    return out


def check_resolution(spec: Spec, df: pd.DataFrame) -> list[Issue]:
    if not spec.fixed_resolution_from_qh:
        return []
    expected = (df["delivery_date"] >= QH_START).map({True: 15, False: 60})
    wrong = df[df["resolution_min"] != expected]
    if wrong.empty:
        return []
    days = sorted(wrong["delivery_date"].unique())
    return [Issue(ERROR, spec.name, "resolution",
                  f"{len(wrong)} periods with the wrong resolution "
                  f"(60 min before {QH_START}, 15 min after): {_sample(days)}")]


def check_ranges(spec: Spec, df: pd.DataFrame) -> list[Issue]:
    out = []
    for col, (lo, hi) in spec.ranges.items():
        s = df[col]
        bad = df[(s < lo) | (s > hi)]
        if len(bad):
            days = sorted(bad["delivery_date"].unique())
            out.append(Issue(ERROR, spec.name, "range",
                             f"{col}: {len(bad)} values outside [{lo}, {hi}] "
                             f"(min {s.min()}, max {s.max()}) on {_sample(days)}"))
    return out


def recent(df: pd.DataFrame, days: int, now: datetime) -> pd.DataFrame:
    start = now.astimezone(MADRID).date() - timedelta(days=days)
    return df[df["delivery_date"] >= start]


def check_nulls(spec: Spec, df: pd.DataFrame, cfg: Config, now: datetime) -> list[Issue]:
    rec = recent(df, cfg.recent_days, now)
    out = []
    if rec.empty:
        return out
    for col in spec.values:
        share = float(rec[col].isna().mean())
        if share > cfg.max_null_share:
            out.append(Issue(ERROR, spec.name, "nulls",
                             f"{col}: {share:.1%} empty in the last {cfg.recent_days} days "
                             f"(limit {cfg.max_null_share:.0%})"))
        elif share > 0:
            out.append(Issue(INFO, spec.name, "nulls",
                             f"{col}: {share:.2%} empty in the last {cfg.recent_days} days"))
    return out


def last_complete_day(df: pd.DataFrame, series: tuple[str, ...],
                      min_share: float = 0.9) -> dict[str, date | None]:
    """Last delivery day covered at least ``min_share``, per series (None if none).

    A missing quarter-hour is a completeness problem, not a stale pipeline, so freshness
    tolerates a few missing periods.
    """
    cov = coverage(df, series)
    out: dict[str, date | None] = {label: None for label, _ in _groups(cov, series)}
    full = cov[cov["minutes"] >= min_share * cov["expected"]]
    for label, g in _groups(full, series):
        out[label] = g["delivery_date"].max()
    return out


def stale_series(spec: Spec, df: pd.DataFrame, now: datetime, strict: bool
                 ) -> list[tuple[str, date | None, date]]:
    """(series, last complete day, expected last day) for each series behind schedule."""
    out = []
    for label, last in last_complete_day(df, spec.series).items():
        fresh = spec.freshness_by_series.get(label, spec.freshness)
        expected = fresh.expected_last_day(now, strict=strict)
        if last is None or last < expected:
            out.append((label, last, expected))
    return out


def check_freshness(spec: Spec, df: pd.DataFrame, now: datetime) -> list[Issue]:
    stale = stale_series(spec, df, now, strict=True)
    if not stale:
        return []
    desc = [f"{lab or 'all'} last full day {last}, expected {exp}" for lab, last, exp in stale]
    return [Issue(ERROR, spec.name, "freshness", "stale: " + _sample(desc, 4))]


def check_published_at(spec: Spec, df: pd.DataFrame) -> list[Issue]:
    if not spec.forecast or "published_at_utc" not in df.columns:
        return []
    late = df[df["published_at_utc"] >= df["delivery_start_utc"]]
    if late.empty:
        return []
    return [Issue(ERROR, spec.name, "published_at",
                  f"{len(late)} forecast rows published at or after delivery start "
                  f"(would leak): {_sample(sorted(late['delivery_date'].unique()))}")]


def check_flatline(spec: Spec, df: pd.DataFrame, cfg: Config, now: datetime,
                   hours: float = 4.0) -> list[Issue]:
    if "load_mw" not in spec.values:
        return []
    rec = recent(df, cfg.recent_days, now).sort_values("delivery_start_utc")
    out = []
    for label, g in _groups(rec, spec.series):
        s = g["load_mw"]
        run_id = (s != s.shift()).cumsum()
        span = g.groupby(run_id)["resolution_min"].sum() / 60
        stuck = span[span >= hours]
        if len(stuck):
            out.append(Issue(WARNING, spec.name, "flatline",
                             f"{label}: load constant for {stuck.max():.1f} h "
                             f"in the last {cfg.recent_days} days"))
    return out


def check_cross_source(omie: pd.DataFrame, entsoe_prices: pd.DataFrame, cfg: Config,
                       now: datetime, tol: float = 0.01) -> list[Issue]:
    """OMIE and ENTSO-E publish the same MIBEL auction: ES and PT must match."""
    o = recent(omie, cfg.recent_days, now)
    e = recent(entsoe_prices, cfg.recent_days, now)
    e = e[e["zone"].isin(["ES", "PT"])].pivot_table(
        index=["delivery_start_utc", "resolution_min"], columns="zone",
        values="price_eur_mwh")
    m = o.merge(e, left_on=["delivery_start_utc", "resolution_min"], right_index=True)
    if m.empty:
        return [Issue(WARNING, "omie_da_prices", "cross_source",
                      "no overlap with ENTSO-E prices in the recent window")]
    out = []
    for ours, theirs in (("price_es", "ES"), ("price_pt", "PT")):
        diff = (m[ours] - m[theirs]).abs()
        bad = m[diff > tol]
        if len(bad):
            out.append(Issue(ERROR, "omie_da_prices", "cross_source",
                             f"{ours} differs from ENTSO-E {theirs} on {len(bad)} periods "
                             f"(max {diff.max():.2f} EUR/MWh): "
                             f"{_sample(sorted(bad['delivery_date'].unique()))}"))
    return out


SNAPSHOT_DIRS = {
    "entsoe_probe_snapshots": ("load_forecast",),  # dataset values that must be copied
    "esios_forecast_d1_snapshots": (),
}


def check_snapshots(name: str, df: pd.DataFrame, now: datetime) -> list[Issue]:
    """After today's gate, tomorrow must have an as-of copy taken before the gate."""
    from aem.data.snapshots import days_with_snapshot

    local = now.astimezone(MADRID)
    if local.time() < time(12, 0):
        return []
    tomorrow = local.date() + timedelta(days=1)
    if "dataset" in df.columns and SNAPSHOT_DIRS.get(name):
        df = df[df["dataset"].isin(SNAPSHOT_DIRS[name])]
    if tomorrow in days_with_snapshot(df):
        return []
    return [Issue(WARNING, name, "snapshot",
                  f"no copy of the {tomorrow} forecast was taken before the 12:00 gate "
                  "(backtests for that day will have to use the latest version)")]


# -------------------------------------------------------------------- revisions


def detect_revisions(old: pd.DataFrame, new: pd.DataFrame, unique: Iterable[str],
                     values: Iterable[str], tol: float = 1e-6) -> pd.DataFrame:
    """Rows that existed before and whose values changed, summarised per delivery day.

    Returns columns ``delivery_date, n_changed, max_abs_change``.
    """
    unique, values = list(unique), [v for v in values if v in old.columns and v in new.columns]
    m = old[unique + values].merge(new[unique + values + ["delivery_date"]], on=unique,
                                   suffixes=("_old", "_new"))
    changed = pd.Series(False, index=m.index)
    delta = pd.Series(0.0, index=m.index)
    for v in values:
        a, b = m[f"{v}_old"], m[f"{v}_new"]
        d = (a - b).abs()
        flip = a.isna() != b.isna()
        changed |= (d > tol).fillna(False) | flip
        delta = delta.combine(d.fillna(0.0), max)
    m = m[changed].assign(delta=delta[changed])
    if m.empty:
        return pd.DataFrame(columns=["delivery_date", "n_changed", "max_abs_change"])
    return (m.groupby("delivery_date")
            .agg(n_changed=("delta", "size"), max_abs_change=("delta", "max"))
            .reset_index())


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout


def load_from_git(spec: Spec, ref: str) -> pd.DataFrame | None:
    """The dataset's files that changed since ``ref``, as they were at ``ref``."""
    rel = spec.path.relative_to(ROOT).as_posix()
    changed = _git("diff", "--name-only", ref, "--", rel).decode().split()
    frames = []
    for f in changed:
        if not f.endswith(".parquet"):
            continue
        try:
            frames.append(pd.read_parquet(io.BytesIO(_git("show", f"{ref}:{f}"))))
        except subprocess.CalledProcessError:
            continue  # new file: nothing to revise
    if not frames:
        return None
    old = pd.concat(frames, ignore_index=True)
    if "psr_type" in old.columns:
        old["psr_type"] = old["psr_type"].astype(str)
    if spec.source == "meteo":
        old["delivery_date"] = old["delivery_start_utc"].dt.tz_convert(MADRID).dt.date
    return old


def revision_issues(spec: Spec, revs: pd.DataFrame) -> list[Issue]:
    if revs.empty:
        return []
    days = [f"{r.delivery_date} ({r.n_changed} rows, max {r.max_abs_change:.2f})"
            for r in revs.itertuples()]
    return [Issue(WARNING, spec.name, "revisions",
                  f"source revised {int(revs['n_changed'].sum())} stored values: "
                  f"{_sample(days, 4)}")]


def append_revisions_log(spec: Spec, revs: pd.DataFrame, now: datetime,
                         path: Path = REVISIONS_LOG) -> None:
    if revs.empty:
        return
    rows = revs.assign(detected_at_utc=pd.Timestamp(now).tz_convert(UTC).floor("s"),
                       dataset=spec.name)
    rows = rows[["detected_at_utc", "dataset", "delivery_date", "n_changed",
                 "max_abs_change"]]
    rows.to_csv(path, mode="a", header=not path.exists(), index=False)


# ------------------------------------------------------------------------ runner


def run_checks(specs: dict[str, Spec], cfg: Config, now: datetime,
               frames: dict[str, pd.DataFrame] | None = None,
               snapshots_dir: Path | None = None) -> list[Issue]:
    """Every check on every dataset. ``frames`` overrides loading (used in tests)."""
    frames = dict(frames or {})
    issues: list[Issue] = []
    for name, spec in specs.items():
        if name not in frames:
            try:
                frames[name] = spec.load()
            except FileNotFoundError as exc:
                # Not blocking: a source that has never been ingested must not stop the
                # other sources' data from being committed.
                issues.append(Issue(ERROR, name, "missing", f"dataset not found: {exc}"))
                continue
        df = frames[name]
        schema = check_schema(spec, df)
        issues += schema
        if any(i.severity == ERROR for i in schema):
            continue
        issues += check_duplicates(spec, df)
        issues += check_completeness(spec, df, cfg, now)
        issues += check_resolution(spec, df)
        issues += check_ranges(spec, df)
        issues += check_nulls(spec, df, cfg, now)
        issues += check_freshness(spec, df, now)
        issues += check_published_at(spec, df)
        issues += check_flatline(spec, df, cfg, now)
    for snap_name in SNAPSHOT_DIRS:
        path = PROCESSED_DIR / snap_name
        if snapshots_dir is not None:
            path = snapshots_dir / snap_name
        if path.exists() and any(path.glob("*.parquet")):
            issues += check_snapshots(snap_name, read_dataset(path), now)
    if "omie_da_prices" in frames and "entsoe_da_prices" in frames:
        issues += check_cross_source(frames["omie_da_prices"], frames["entsoe_da_prices"],
                                     cfg, now)
    return issues


def due_datasets(specs: dict[str, Spec], now: datetime) -> list[str]:
    """Datasets whose next delivery day may already be published but is not stored yet."""
    out = []
    for name, spec in specs.items():
        try:
            df = spec.load()
        except FileNotFoundError:
            out.append(name)
            continue
        if stale_series(spec, df, now, strict=False):
            out.append(name)
    return out


def to_markdown(issues: list[Issue], now: datetime) -> str:
    n_err = sum(i.severity == ERROR for i in issues)
    n_warn = sum(i.severity == WARNING for i in issues)
    status = "FAILED" if n_err else "passed"
    local = now.astimezone(MADRID)
    lines = [f"## Data quality {status}",
             "",
             f"Checked at {local:%Y-%m-%d %H:%M} Madrid ({now.astimezone(UTC):%H:%M} UTC): "
             f"{n_err} errors, {n_warn} warnings.",
             ""]
    if issues:
        lines += ["| severity | dataset | check | detail |", "|---|---|---|---|"]
        order = {ERROR: 0, WARNING: 1, INFO: 2}
        for i in sorted(issues, key=lambda i: (order[i.severity], i.dataset, i.check)):
            msg = i.message.replace("|", "\\|")
            lines.append(f"| {i.severity} | {i.dataset} | {i.check} | {msg} |")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="aem-quality", description=__doc__.splitlines()[0])
    p.add_argument("--now", default=None, help="ISO timestamp, default: now (UTC)")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="run every check; exit 1 on errors, 2 if blocking")
    c.add_argument("--against-git", default=None, metavar="REF",
                   help="report values that changed since this git revision")
    c.add_argument("--log-revisions", action="store_true",
                   help=f"append detected revisions to {REVISIONS_LOG.name}")
    c.add_argument("--report", type=Path, default=None, help="write a Markdown report here")
    sub.add_parser("due", help="print the datasets whose new data may be published")
    a = p.parse_args(argv)

    now = pd.Timestamp(a.now).to_pydatetime() if a.now else datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    specs = default_specs()

    if a.cmd == "due":
        print(" ".join(due_datasets(specs, now)))
        return 0

    cfg = load_config()
    frames = {}
    for name, spec in specs.items():
        try:
            frames[name] = spec.load()
        except FileNotFoundError:
            pass
    issues = run_checks(specs, cfg, now, frames)
    if a.against_git:
        for name, spec in specs.items():
            old = load_from_git(spec, a.against_git)
            if old is None or name not in frames:
                continue
            revs = detect_revisions(old, frames[name], spec.unique, spec.values)
            issues += revision_issues(spec, revs)
            if a.log_revisions:
                append_revisions_log(spec, revs, now)

    report = to_markdown(issues, now)
    print(report)
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(report)
    for i in issues:
        if i.severity == ERROR:
            # GitHub Actions annotation: shows on the run page and in the failure email.
            print(f"::error title=Data quality {i.dataset} {i.check}::{i.message}")
        elif i.severity == WARNING:
            print(f"::warning title=Data quality {i.dataset} {i.check}::{i.message}")
    return exit_code(issues)


def exit_code(issues: list[Issue]) -> int:
    """0 clean, 1 errors that do not make the stored data wrong, 2 blocking errors.

    The workflow still commits after 1 (new data is better than none, e.g. when one
    source is late) but not after 2 (duplicates, impossible values, a leak...).
    """
    errors = {i.check for i in issues if i.severity == ERROR}
    if errors & BLOCKING:
        return 2
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
