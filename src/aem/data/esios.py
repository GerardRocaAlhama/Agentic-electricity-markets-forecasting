"""ESIOS (Red Eléctrica): REE's day-ahead (D+1) demand, wind and solar forecasts for Spain.

Why it matters: ENTSO-E publishes the wind and solar forecast for D at 18:00 on D-1, after
the 12:00 gate closure, so it cannot be used to forecast D. REE's own D+1 forecasts on
ESIOS are published in the morning of D-1, before the gate.

Indicators (verified 2026-12-09 with real downloads, see ``docs/decisions.md``):

* 1775 ``Previsión diaria D+1 demanda``, 1777 ``... D+1 eólica``, 1779 ``... D+1
  fotovoltaica``: hourly, peninsular (geo 8741 ``Península``), MW. ``values_updated_at``
  was 10:50 Madrid on D-1 (seen once, 2026-12-09) and the response already covered all
  of D+1. ESIOS only returns the **latest version** of each value: if REE re-ran a
  day's forecast after the gate, the history holds the re-run. So ``esios_forecast_d1``
  is marked ``vintage = "latest"`` and ``published_rule = "rule_d-1_11:00_latest_version"``;
  the history before 2026-12-09 carries a small, unmeasured revision risk. What really
  existed at the gate is in the snapshots (``vintage = "observed"``), see below.
* Every hourly probe also keeps the D+1 values it saw (``esios_forecast_d1_snapshots``),
  so backtests can use what existed before the gate instead of the latest version.
* 460 / 541 / 542 (15-minute demand, wind and solar forecasts) are *rolling*: they are
  rewritten during the day (460 was updated at 11:21), so the stored value for D can be
  later than the gate. They are not used.

``published_at_utc`` is 11:00 Madrid on D-1: the observed 10:50 plus a margin. The
``probe`` command records ``values_updated_at`` and a hash of the D+1 values every hour
(08:00 to 20:00 Madrid), so the publication time and any late change are measured, as for
ENTSO-E.

Raw responses are stored untouched in ``data/raw/esios/<indicator>/<YYYY-MM>.json``; the
parquet is ``data/processed/esios_forecast_d1/<YYYY-MM>.parquet`` (one file per month).

The token is read from ``ESIOS_API_KEY`` and sent in a header, never in the URL, and it is
never logged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import time
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from aem.data.availability import local_time_on_day_before
from aem.data.partitioned import read_dataset, upsert

log = logging.getLogger(__name__)

API_URL = "https://api.esios.ree.es/indicators/{indicator_id}"
LIST_URL = "https://api.esios.ree.es/indicators"
TOKEN_ENV = "ESIOS_API_KEY"
HEADERS = {"User-Agent": "aem-research/0.1 (+python-requests)"}
MADRID = ZoneInfo("Europe/Madrid")

ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = ROOT / "data" / "raw" / "esios"
PROCESSED = ROOT / "data" / "processed" / "esios_forecast_d1"
PROBE_CSV = ROOT / "data" / "processed" / "esios_publication_probe.csv"
# Values of D+1 as seen at each probe: what really existed before the gate (see probe()).
SNAPSHOTS = ROOT / "data" / "processed" / "esios_forecast_d1_snapshots"
SNAPSHOT_UNIQUE = ("checked_at_utc", "zone", "delivery_start_utc", "resolution_min")

# indicator id -> column in the parquet (MW, peninsular Spain)
INDICATORS: dict[int, str] = {
    1775: "demand_mw",
    1777: "wind_mw",
    1779: "solar_pv_mw",
}
PENINSULA_GEO = 8741
PUBLISHED_LOCAL = (11, 0)  # observed 10:50 Madrid on D-1, plus a margin
PUBLISHED_RULE = "rule_d-1_11:00_latest_version"
# "latest": the value ESIOS returns today, which may be a re-run made after the gate.
# "observed": a copy taken by the probe at checked_at_utc (see snapshot_frame).
VINTAGE_LATEST, VINTAGE_OBSERVED = "latest", "observed"
RESOLUTIONS = {"Hora": 60, "Quince minutos": 15, "Cinco minutos": 5, "Diez minutos": 10}

COLUMNS = ["delivery_start_utc", "delivery_end_utc", "delivery_date", "resolution_min",
           "zone", *INDICATORS.values(), "published_at_utc", "published_rule", "vintage"]
UNIQUE = ("zone", "delivery_start_utc", "resolution_min")


class MissingTokenError(RuntimeError):
    pass


def _token() -> str:
    try:
        return os.environ[TOKEN_ENV]
    except KeyError:
        raise MissingTokenError(f"Missing environment variable {TOKEN_ENV}") from None


def _headers() -> dict[str, str]:
    return {**HEADERS, "Accept": "application/json; application/vnd.esios-api-v1+json",
            "Content-Type": "application/json", "x-api-key": _token()}


# ----------------------------------------------------------------------- download


def fetch_indicator(indicator_id: int, start: datetime, end: datetime,
                    session: requests.Session | None = None, retries: int = 4) -> bytes:
    """Raw JSON of an indicator between two UTC instants. The token goes in a header."""
    session = session or requests.Session()
    params = {"start_date": start.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "end_date": end.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
    url = API_URL.format(indicator_id=indicator_id)
    status = None
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, headers=_headers(), timeout=120)
            status = r.status_code
            if status == 200:
                return r.content
            if status not in (429, 500, 502, 503, 504):
                break
        except requests.RequestException as exc:
            status = type(exc).__name__
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"ESIOS returned {status} for indicator {indicator_id}")


def _local_midnight_utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=MADRID).astimezone(UTC)


def _next_month(m: date) -> date:
    return date(m.year + (m.month == 12), m.month % 12 + 1, 1)


def _month_starts(start: date, end: date) -> Iterable[date]:
    m = date(start.year, start.month, 1)
    while m <= end:
        yield m
        m = _next_month(m)


def raw_path(indicator_id: int, month: date) -> Path:
    return RAW_DIR / str(indicator_id) / f"{month:%Y-%m}.json"


def download_month(indicator_id: int, month: date, session: requests.Session) -> Path:
    """One Madrid month, midnight to midnight (the end instant is excluded), untouched."""
    end = _local_midnight_utc(_next_month(month)) - timedelta(seconds=1)
    body = fetch_indicator(indicator_id, _local_midnight_utc(month), end, session)
    path = raw_path(indicator_id, month)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return path


def download_range(start: date, end: date) -> list[str]:
    """Download month by month; a month that fails is logged and does not stop the rest."""
    session = requests.Session()
    failed = []
    for ind in INDICATORS:
        for month in _month_starts(start, end):
            try:
                download_month(ind, month, session)
            except RuntimeError as exc:
                log.error("%s", exc)
                failed.append(f"{ind} {month:%Y-%m}")
            time.sleep(0.3)
        log.info("ESIOS %s: downloaded up to %s", ind, f"{end:%Y-%m}")
    if failed:
        log.error("Months that failed (%d): %s", len(failed), failed)
    return failed


# ------------------------------------------------------------------------- parsing


def parse_indicator(payload: dict | bytes | str) -> pd.DataFrame:
    """Raw ESIOS response -> long DataFrame (UTC), peninsular values only.

    Columns: ``indicator_id, delivery_start_utc, delivery_end_utc, resolution_min, value``.
    The resolution comes from ``tiempo`` and, if it is missing or unknown, from the most
    common step between consecutive timestamps.
    """
    if not isinstance(payload, dict):
        payload = json.loads(payload)
    ind = payload["indicator"]
    values = [v for v in ind.get("values", []) if v.get("geo_id") == PENINSULA_GEO]
    cols = ["indicator_id", "delivery_start_utc", "delivery_end_utc", "resolution_min",
            "value"]
    if not values:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(values)
    start = pd.to_datetime(df["datetime_utc"], utc=True)
    tiempo = (ind.get("tiempo") or [{}])[0].get("name")
    res = RESOLUTIONS.get(tiempo)
    if res is None:
        steps = start.sort_values().diff().dropna().dt.total_seconds() // 60
        res = int(steps.mode().iloc[0]) if len(steps) else 60
    out = pd.DataFrame({
        "indicator_id": int(ind["id"]),
        "delivery_start_utc": start,
        "delivery_end_utc": start + pd.Timedelta(minutes=res),
        "resolution_min": res,
        "value": pd.to_numeric(df["value"], errors="coerce").astype(float),
    })
    return (out.drop_duplicates(["delivery_start_utc"], keep="last")
            .sort_values("delivery_start_utc").reset_index(drop=True)[cols])


def published_at(delivery_dates: pd.Series) -> pd.Series:
    """11:00 Madrid on D-1 for each delivery day D, in UTC."""
    hh, mm = PUBLISHED_LOCAL
    return delivery_dates.map(lambda d: local_time_on_day_before(d, hh, mm))


def to_dataset(long: pd.DataFrame) -> pd.DataFrame:
    """Long frame of several indicators -> wide parquet schema (one column per indicator)."""
    if long.empty:
        return pd.DataFrame(columns=COLUMNS)
    long = long[long["indicator_id"].isin(INDICATORS)]
    wide = long.pivot_table(index=["delivery_start_utc", "delivery_end_utc", "resolution_min"],
                            columns="indicator_id", values="value", aggfunc="last")
    wide = wide.rename(columns=INDICATORS).reset_index()
    wide.columns.name = None
    for col in INDICATORS.values():
        if col not in wide.columns:
            wide[col] = float("nan")
    wide["delivery_date"] = wide["delivery_start_utc"].dt.tz_convert(MADRID).dt.date
    wide["zone"] = "ES"
    wide["published_at_utc"] = published_at(wide["delivery_date"])
    wide["published_rule"] = PUBLISHED_RULE
    wide["vintage"] = VINTAGE_LATEST
    wide["resolution_min"] = wide["resolution_min"].astype(int)
    return wide[COLUMNS].sort_values("delivery_start_utc").reset_index(drop=True)


def build_processed(raw_dir: Path = RAW_DIR, out: Path = PROCESSED) -> pd.DataFrame:
    """Parse the raw months (all indicators of a month together) and upsert the parquet."""
    months = sorted({p.stem for p in raw_dir.glob("*/*.json")})
    for month in months:
        frames = [parse_indicator(p.read_bytes()) for p in raw_dir.glob(f"*/{month}.json")]
        frames = [f for f in frames if not f.empty]
        if not frames:
            continue
        # A month's indicators may be updated on different days: upsert per month so a
        # column missing from this batch does not erase stored values (see _merge_cols).
        new = to_dataset(pd.concat(frames, ignore_index=True))
        written = upsert(out, _merge_cols(out, new), UNIQUE)
        if written:
            log.info("esios: updated %s", ", ".join(written))
    df = read_dataset(out)
    log.info("%s: %d rows, %s to %s", out.name, len(df), df["delivery_date"].min(),
             df["delivery_date"].max())
    return df


def _merge_cols(out: Path, new: pd.DataFrame) -> pd.DataFrame:
    """Fill the new rows' empty indicator columns with the stored values, if any."""
    files = sorted(out.glob("*.parquet")) if out.exists() else []
    months = set(new["delivery_start_utc"].dt.tz_convert(MADRID).dt.strftime("%Y-%m"))
    old = [pd.read_parquet(f) for f in files if f.stem in months]
    if not old:
        return new
    stored = pd.concat(old, ignore_index=True).set_index(list(UNIQUE))
    merged = new.set_index(list(UNIQUE))
    for col in INDICATORS.values():
        merged[col] = merged[col].fillna(stored[col].reindex(merged.index))
    return merged.reset_index()[COLUMNS]


def check_quality(df: pd.DataFrame) -> list[str]:
    """Quick checks printed after each update (the full checks are in aem.data.quality)."""
    issues = []
    for col in INDICATORS.values():
        n = int(df[col].isna().sum())
        if n:
            issues.append(f"{col}: {n} empty values")
    return issues


# --------------------------------------------------------------------------- probe


def values_digest(df: pd.DataFrame) -> str:
    return hashlib.sha1(df["value"].round(3).to_string().encode()).hexdigest()[:10]


def probe(now: datetime | None = None, csv: Path = PROBE_CSV,
          snapshots: Path = SNAPSHOTS) -> pd.DataFrame:
    """Record what ESIOS holds for tomorrow right now, and keep a copy of the values.

    * One CSV row per indicator: when we looked, ``values_updated_at`` reported by ESIOS,
      the number of D+1 periods and a hash of their values. A hash that changes after
      12:00 Madrid on D-1 means REE revised D+1 after the gate.
    * The D+1 values themselves go to ``esios_forecast_d1_snapshots/`` (one parquet per
      month of ``checked_at_utc``) with ``published_at_utc = checked_at_utc``: an observed
      as-of copy. ``aem.data.snapshots.as_of`` returns the last copy taken before a
      day's gate, which is exactly what a forecaster had at 12:00.
    """
    now = now or datetime.now(UTC)
    checked = pd.Timestamp(now).floor("s")
    target = now.astimezone(MADRID).date() + timedelta(days=1)
    start = _local_midnight_utc(target)
    end = _local_midnight_utc(target + timedelta(days=1)) - timedelta(seconds=1)
    session = requests.Session()
    rows, longs = [], []
    for ind in INDICATORS:
        payload = json.loads(fetch_indicator(ind, start, end, session))
        long = parse_indicator(payload).dropna(subset=["value"])
        rows.append({"checked_at_utc": checked, "indicator_id": ind, "target_day": target,
                     "values_updated_at": payload["indicator"].get("values_updated_at"),
                     "n_points": len(long),
                     "values_sha1": values_digest(long) if len(long) else ""})
        longs.append(long)
    out = pd.DataFrame(rows)
    csv.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(csv, mode="a", header=not csv.exists(), index=False)
    snap = snapshot_frame(pd.concat(longs, ignore_index=True), checked)
    if len(snap):
        upsert(snapshots, snap, SNAPSHOT_UNIQUE, time_col="checked_at_utc")
    return out


def snapshot_frame(long: pd.DataFrame, checked: pd.Timestamp) -> pd.DataFrame:
    """Wide D+1 values as seen at ``checked``; published_at_utc is the observation time."""
    wide = to_dataset(long)
    if wide.empty:
        return wide
    wide.insert(0, "checked_at_utc", checked)
    wide["published_at_utc"] = checked
    wide["published_rule"] = "observed_at_probe"
    wide["vintage"] = VINTAGE_OBSERVED
    return wide


# ------------------------------------------------------------ discovery (verification)


DISCOVER_WORDS = ("previs", "prevista", "programad")
DISCOVER_TOPICS = ("eól", "eol", "solar", "fotovolt", "demanda")


def discover(session: requests.Session | None = None) -> list[tuple[int, str]]:
    """Indicators whose name looks like a wind, solar or demand forecast."""
    session = session or requests.Session()
    r = session.get(LIST_URL, headers=_headers(), params={"locale": "es"}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"ESIOS returned {r.status_code} for the indicator list")
    out = []
    for ind in r.json().get("indicators", []):
        name = (ind.get("name") or "").lower()
        if any(w in name for w in DISCOVER_WORDS) and any(t in name for t in DISCOVER_TOPICS):
            out.append((int(ind["id"]), ind.get("name", "")))
    return sorted(out)


def summarize(payload: dict) -> dict:
    """Structure of one indicator response, without the bulk of the values."""
    ind = payload.get("indicator", {})
    values = ind.get("values", [])
    by_geo: dict[str, int] = {}
    for v in values:
        by_geo[str(v.get("geo_name"))] = by_geo.get(str(v.get("geo_name")), 0) + 1
    return {
        "id": ind.get("id"), "name": ind.get("name"), "tiempo": ind.get("tiempo"),
        "magnitud": ind.get("magnitud"), "values_updated_at": ind.get("values_updated_at"),
        "n_values": len(values), "value_keys": sorted({k for v in values for k in v}),
        "per_geo": by_geo, "first": values[0] if values else None,
        "last": values[-1] if values else None,
    }


def sample(ids: list[int], start: datetime, end: datetime) -> None:
    session = requests.Session()
    for i in ids:
        try:
            payload = json.loads(fetch_indicator(i, start, end, session))
            print(json.dumps(summarize(payload), ensure_ascii=False, default=str))
        except Exception as exc:  # noqa: BLE001 - verification only, keep going
            print(json.dumps({"id": i, "error": type(exc).__name__}))


# ---------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="aem-esios", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backfill", help="download the history month by month")
    b.add_argument("--start", default="2019-01-01")
    b.add_argument("--end", default=None, help="default: tomorrow")
    u = sub.add_parser("update", help="download the months of the last N days + tomorrow")
    u.add_argument("--days", type=int, default=7)
    sub.add_parser("rebuild", help="rebuild the parquet from data/raw")
    sub.add_parser("probe", help="record what ESIOS holds for tomorrow right now")
    sub.add_parser("discover", help="list forecast-like indicators (id and name)")
    s = sub.add_parser("sample", help="print the response structure of some indicators")
    s.add_argument("ids", nargs="*", type=int)
    s.add_argument("--start", default=None)
    s.add_argument("--end", default=None)
    a = p.parse_args(argv)
    tomorrow = date.today() + timedelta(days=1)

    if a.cmd == "discover":
        for i, name in discover():
            print(f"{i}\t{name}")
        return 0
    if a.cmd == "sample":
        today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        start = pd.Timestamp(a.start, tz="UTC").to_pydatetime() if a.start \
            else today - timedelta(days=1)
        end = pd.Timestamp(a.end, tz="UTC").to_pydatetime() if a.end \
            else today + timedelta(days=2)
        sample(a.ids or list(INDICATORS), start, end)
        return 0
    if a.cmd == "probe":
        print(probe().to_string(index=False))
        return 0

    failed: list[str] = []
    if a.cmd == "backfill":
        end = date.fromisoformat(a.end) if a.end else tomorrow
        failed = download_range(date.fromisoformat(a.start), end)
    elif a.cmd == "update":
        failed = download_range(tomorrow - timedelta(days=a.days), tomorrow)
    df = build_processed()
    for msg in check_quality(df):
        log.warning("Quality: %s", msg)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
