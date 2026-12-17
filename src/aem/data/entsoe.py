"""Ingestion from the ENTSO-E Transparency Platform (REST API, free token).

Datasets (main zone ES; prices also for PT and FR):

=================  ==========  ==========  ===============================================
dataset            document    process     ``published_at_utc`` (EU Regulation 543/2013)
=================  ==========  ==========  ===============================================
da_prices          A44         —           13:00 Madrid on D-1 (Art. 12: 1 h after closure)
load_forecast      A65         A01         10:00 Madrid on D-1 (Art. 6.1.b: 2 h before
                                           day-ahead gate closure)
load_actual        A65         A16         01:00 Madrid on the day after delivery (*)
ws_forecast        A69         A01         18:00 Madrid on D-1 (Art. 14.2.d) → **not**
                                           available at 12:00 on D-1
generation_actual  A75         A16         01:00 Madrid on the day after delivery (*)
flows              A11         —           01:00 Madrid on the day after delivery (*)
=================  ==========  ==========  ===============================================

(*) The legal deadline for actuals is end of period + 1 h (Art. 6.2.a, 12, 16), but REE
validates and revises them later and the API only returns the latest version. Until the
real delay is verified with ``probe``, a conservative bound is used: a day of actuals is
considered published when that day ends (+1 h), so forecasting D can only use up to D-2.

The API only returns the **latest version** of each forecast, with no version history:
that is why ``published_at_utc`` is the legal deadline (a documented upper bound), not
the observed time. The ``probe`` subcommand records every day whether the D+1 forecast
and today's actuals already exist at a given time, and stores the values it saw in
``data/processed/entsoe_probe_snapshots/`` to measure delays and revisions.

The token is read from ``ENTSOE_API_KEY`` and is never written to logs or exceptions.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from aem.data.availability import local_time_on_day_before
from aem.data.partitioned import read_dataset, upsert

log = logging.getLogger(__name__)

API_URL = "https://web-api.tp.entsoe.eu/api"
TOKEN_ENV = "ENTSOE_API_KEY"
MADRID = ZoneInfo("Europe/Madrid")
HEADERS = {"User-Agent": "aem-research/0.1 (+python-requests)"}

ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = ROOT / "data" / "raw" / "entsoe"
PROCESSED_DIR = ROOT / "data" / "processed"
PROBE_CSV = PROCESSED_DIR / "entsoe_publication_probe.csv"

ZONES = {
    "ES": "10YES-REE------0",
    "PT": "10YPT-REN------W",
    "FR": "10YFR-RTE------C",
}
EIC_TO_ZONE = {v: k for k, v in ZONES.items()}

PSR_TYPES = {
    "A03": "mixed", "A04": "generation", "A05": "load",
    "B01": "biomass", "B02": "lignite", "B03": "coal_gas", "B04": "gas",
    "B05": "hard_coal", "B06": "oil", "B07": "oil_shale", "B08": "peat",
    "B09": "geothermal", "B10": "hydro_pumped_storage", "B11": "hydro_run_of_river",
    "B12": "hydro_reservoir", "B13": "marine", "B14": "nuclear", "B15": "other_renewable",
    "B16": "solar", "B17": "waste", "B18": "wind_offshore", "B19": "wind_onshore",
    "B20": "other", "B25": "energy_storage",
}

LONG_COLUMNS = [
    "delivery_start_utc", "delivery_end_utc", "resolution_min", "value",
    "in_domain", "out_domain", "psr_type", "business_type", "contract_type", "sequence",
]
# A44 prices: contract_MarketAgreement.type A01 = day-ahead auction (SDAC). Verified: for
# ES, ENTSO-E also returns A07 series (intraday auctions IDA1-3, position 1-3 in
# classificationSequence), which are published after gate closure and are not day-ahead.
DAY_AHEAD_CONTRACT = "A01"


# --------------------------------------------------------------------- datasets


@dataclass(frozen=True)
class Dataset:
    """One API query and how it becomes a parquet."""

    name: str
    params: Callable[[str], dict[str, str]]  # key (zone or "ES-FR") -> parameters
    keys: tuple[str, ...]
    value_col: str
    unique: tuple[str, ...]  # keys used to drop duplicates
    published_rule: str


def _flow_params(key: str) -> dict[str, str]:
    src, dst = key.split("-")
    # A11: out_Domain is where the energy leaves and in_Domain where it enters.
    return {"documentType": "A11", "out_Domain": ZONES[src], "in_Domain": ZONES[dst]}


DATASETS: dict[str, Dataset] = {
    "da_prices": Dataset(
        "da_prices",
        lambda z: {"documentType": "A44", "in_Domain": ZONES[z], "out_Domain": ZONES[z]},
        ("ES", "PT", "FR"), "price_eur_mwh",
        ("zone", "delivery_start_utc", "resolution_min"),
        "reg543_art12_gate_closure_plus_1h",
    ),
    "load_forecast": Dataset(
        "load_forecast",
        lambda z: {"documentType": "A65", "processType": "A01",
                   "outBiddingZone_Domain": ZONES[z]},
        ("ES",), "load_mw", ("zone", "delivery_start_utc", "resolution_min"),
        "reg543_art6_1b_d-1_10:00",
    ),
    "load_actual": Dataset(
        "load_actual",
        lambda z: {"documentType": "A65", "processType": "A16",
                   "outBiddingZone_Domain": ZONES[z]},
        ("ES",), "load_mw", ("zone", "delivery_start_utc", "resolution_min"),
        "conservative_end_of_local_day_plus_1h",
    ),
    "ws_forecast": Dataset(
        "ws_forecast",
        lambda z: {"documentType": "A69", "processType": "A01", "in_Domain": ZONES[z]},
        ("ES",), "forecast_mw",
        ("zone", "psr_type", "delivery_start_utc", "resolution_min"),
        "reg543_art14_2d_d-1_18:00",
    ),
    "generation_actual": Dataset(
        "generation_actual",
        lambda z: {"documentType": "A75", "processType": "A16", "in_Domain": ZONES[z]},
        ("ES",), "generation_mw",  # stored wide: one <type>_mw column per technology
        ("zone", "delivery_start_utc", "resolution_min"),
        "conservative_end_of_local_day_plus_1h",
    ),
    "flows": Dataset(
        "flows", _flow_params, ("ES-FR", "FR-ES", "ES-PT", "PT-ES"), "flow_mw",
        ("from_zone", "to_zone", "delivery_start_utc", "resolution_min"),
        "conservative_end_of_local_day_plus_1h",
    ),
}


def processed_path(name: str) -> Path:
    """Directory with one parquet per month (see ``partitioned.py``)."""
    return PROCESSED_DIR / f"entsoe_{name}"


# ----------------------------------------------------------------------- parsing


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(el: ET.Element, name: str) -> str | None:
    """Text of the first descendant with that local name (ignores the namespace)."""
    for sub in el.iter():
        if _local(sub.tag) == name:
            return (sub.text or "").strip()
    return None


def _resolution_minutes(res: str) -> int:
    m = re.fullmatch(r"PT(\d+)([MH])", res.strip())
    if not m:
        raise ValueError(f"Unsupported resolution: {res}")
    n = int(m.group(1))
    return n * 60 if m.group(2) == "H" else n


def _ts(s: str) -> pd.Timestamp:
    return pd.Timestamp(s.strip()).tz_convert("UTC")


def parse_document(xml: bytes | str) -> pd.DataFrame:
    """Turn an ENTSO-E XML document into a long DataFrame, in UTC.

    Pure function. Supports ``Publication_MarketDocument`` (prices) and
    ``GL_MarketDocument`` (load, generation, flows). An ``Acknowledgement_MarketDocument``
    (no data) returns an empty DataFrame.

    Curves: with ``curveType`` A03 ENTSO-E omits points that repeat the previous value, so
    they are forward-filled; with A01 a missing point is left as a gap (NaN).
    """
    root = ET.fromstring(xml if isinstance(xml, bytes) else xml.encode())
    if _local(root.tag) == "Acknowledgement_MarketDocument":
        return pd.DataFrame(columns=LONG_COLUMNS)

    rows = []
    for ts in (el for el in root if _local(el.tag) == "TimeSeries"):
        attrs: dict[str, str | None] = {}
        for el in ts:
            attrs[_local(el.tag)] = (el.text or "").strip()
        in_dom = attrs.get("in_Domain.mRID") or attrs.get("inBiddingZone_Domain.mRID")
        out_dom = attrs.get("out_Domain.mRID") or attrs.get("outBiddingZone_Domain.mRID")
        psr = _child_text(ts, "psrType")
        curve = attrs.get("curveType") or "A01"
        business = attrs.get("businessType")
        contract = attrs.get("contract_MarketAgreement.type")
        seq = attrs.get("classificationSequence_AttributeInstanceComponent.position")
        for period in (el for el in ts if _local(el.tag) == "Period"):
            start = _ts(_child_text(period, "start") or "")
            end = _ts(_child_text(period, "end") or "")
            res = _resolution_minutes(_child_text(period, "resolution") or "")
            n = int((end - start).total_seconds() // 60) // res
            values: dict[int, float] = {}
            for pt in (el for el in period if _local(el.tag) == "Point"):
                pos = int(_child_text(pt, "position") or 0)
                raw = _child_text(pt, "quantity")
                if raw is None:
                    raw = _child_text(pt, "price.amount")
                values[pos] = float(raw) if raw not in (None, "") else float("nan")
            last = float("nan")
            for pos in range(1, n + 1):
                if pos in values:
                    last = values[pos]
                    v = last
                else:
                    v = last if curve == "A03" else float("nan")
                t0 = start + pd.Timedelta(minutes=res * (pos - 1))
                rows.append((t0, t0 + pd.Timedelta(minutes=res), res, v,
                             in_dom, out_dom, psr, business, contract, seq))

    df = pd.DataFrame(rows, columns=LONG_COLUMNS)
    for c in ("delivery_start_utc", "delivery_end_utc"):
        df[c] = pd.to_datetime(df[c], utc=True)
    return df


# -------------------------------------------------------------- publication time


def _delivery_date_local(s: pd.Series) -> pd.Series:
    return s.dt.tz_convert(MADRID).dt.date


def _at_local_d_minus_1(delivery_dates: pd.Series, hh: int, mm: int = 0) -> pd.Series:
    cache = {d: local_time_on_day_before(d, hh, mm) for d in delivery_dates.unique()}
    return pd.to_datetime(delivery_dates.map(cache), utc=True)


def published_at(dataset: str, df: pd.DataFrame) -> pd.Series:
    """Publication time (upper bound) per row; see the module table."""
    d = _delivery_date_local(df["delivery_start_utc"])
    if dataset in ("load_actual", "generation_actual", "flows"):
        # 01:00 on the day after delivery = "D-1" of the day after tomorrow at 01:00
        return _at_local_d_minus_1(d.map(lambda x: x + timedelta(days=2)), 1)
    if dataset == "da_prices":
        return _at_local_d_minus_1(d, 13)
    if dataset == "load_forecast":
        return _at_local_d_minus_1(d, 10)
    if dataset == "ws_forecast":
        return _at_local_d_minus_1(d, 18)
    raise KeyError(dataset)


# --------------------------------------------------- from long to each dataset


# Technologies that ENTSO-E publishes for ES but always at 0 MW (verified 2019-2026):
# not stored.
ALWAYS_ZERO_ES = {"coal_gas", "geothermal", "marine", "oil_shale", "peat", "wind_offshore"}


def to_dataset(name: str, long: pd.DataFrame) -> pd.DataFrame:
    """Give a long DataFrame from ``parse_document`` the dataset's final schema."""
    ds = DATASETS[name]
    df = long.copy()
    if name == "da_prices":
        # Day-ahead auction only; A07 series are the intraday auctions (IDA).
        df = df[df["contract_type"].isna() | (df["contract_type"] == DAY_AHEAD_CONTRACT)]
    if name == "generation_actual":
        return _generation_wide(df)
    if name == "flows":
        df["from_zone"] = df["out_domain"].map(EIC_TO_ZONE)
        df["to_zone"] = df["in_domain"].map(EIC_TO_ZONE)
        keep = ["from_zone", "to_zone"]
    else:
        zone_eic = df["in_domain"].fillna(df["out_domain"])
        df["zone"] = zone_eic.map(EIC_TO_ZONE)
        keep = ["zone"]
        if name in ("ws_forecast", "generation_actual"):
            df["psr_type"] = df["psr_type"].map(PSR_TYPES).fillna(df["psr_type"])
            keep.append("psr_type")
        if name == "generation_actual":
            # A series with only outBiddingZone is consumption (e.g. pumping).
            df["is_consumption"] = df["in_domain"].isna() & df["out_domain"].notna()
            keep.append("is_consumption")
    df = df.rename(columns={"value": ds.value_col})
    df["delivery_date"] = _delivery_date_local(df["delivery_start_utc"])
    df["published_at_utc"] = published_at(name, df)
    df["published_rule"] = ds.published_rule
    cols = ["delivery_start_utc", "delivery_end_utc", "delivery_date", "resolution_min",
            *keep, ds.value_col, "published_at_utc", "published_rule"]
    return (
        df[cols]
        .drop_duplicates(subset=list(ds.unique), keep="last")
        .sort_values([*keep, "delivery_start_utc", "resolution_min"])
        .reset_index(drop=True)
    )


def _generation_wide(df: pd.DataFrame) -> pd.DataFrame:
    """Actual generation, wide: one ``<technology>_mw`` column per type and
    ``<technology>_consumption_mw`` for consumption (pumping, batteries)."""
    df = df.assign(zone=df["in_domain"].fillna(df["out_domain"]).map(EIC_TO_ZONE),
                   psr=df["psr_type"].map(PSR_TYPES).fillna(df["psr_type"]))
    df = df[~df["psr"].isin(ALWAYS_ZERO_ES)]
    # A series with only outBiddingZone is consumption (e.g. pumping).
    cons = df["in_domain"].isna() & df["out_domain"].notna()
    df["col"] = df["psr"] + cons.map({True: "_consumption_mw", False: "_mw"})
    idx = ["delivery_start_utc", "delivery_end_utc", "resolution_min", "zone"]
    wide = (
        df.drop_duplicates(subset=[*idx, "col"], keep="last")
        .set_index([*idx, "col"])["value"]
        .unstack("col")
        .reset_index()
    )
    wide.columns.name = None
    value_cols = sorted(c for c in wide.columns if c not in idx)
    wide["delivery_date"] = _delivery_date_local(wide["delivery_start_utc"])
    wide["published_at_utc"] = published_at("generation_actual", wide)
    wide["published_rule"] = DATASETS["generation_actual"].published_rule
    cols = ["delivery_start_utc", "delivery_end_utc", "delivery_date", "resolution_min",
            "zone", *value_cols, "published_at_utc", "published_rule"]
    return wide[cols].sort_values(["zone", "delivery_start_utc", "resolution_min"]) \
        .reset_index(drop=True)


def value_columns(name: str, df: pd.DataFrame) -> list[str]:
    if name == "generation_actual":
        return [c for c in df.columns if c.endswith("_mw")]
    return [DATASETS[name].value_col]


# ---------------------------------------------------------------------- download


class MissingTokenError(RuntimeError):
    pass


def _token() -> str:
    try:
        return os.environ[TOKEN_ENV]
    except KeyError:
        raise MissingTokenError(f"Missing environment variable {TOKEN_ENV}") from None


def _fmt(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y%m%d%H%M")


def ack_reason(body: bytes) -> str:
    """The reason text of an ENTSO-E Acknowledgement_MarketDocument, or '' if none.

    The API answers "no data" and also some request errors with this document, so the
    reason is logged to tell a real gap from a refused query.
    """
    m = re.search(rb"<(?:\w+:)?text>(.*?)</(?:\w+:)?text>", body, re.S)
    return m.group(1).decode("utf-8", "replace").strip()[:300] if m else ""


def fetch(session: requests.Session, params: dict[str, str], start: datetime,
          end: datetime, retries: int = 4) -> bytes | None:
    """GET from the API. Returns the XML, or None if there is no data for that period.

    Errors never include the URL (it carries the token): only the parameters without it.
    """
    query = {**params, "periodStart": _fmt(start), "periodEnd": _fmt(end)}
    safe = " ".join(f"{k}={v}" for k, v in query.items())
    for attempt in range(1, retries + 1):
        try:
            r = session.get(API_URL, params={**query, "securityToken": _token()},
                            headers=HEADERS, timeout=90)
        except requests.RequestException as exc:
            log.warning("Network error (%s) on %s, attempt %d", type(exc).__name__, safe,
                        attempt)
            time.sleep(2**attempt)
            continue
        body = r.content
        if b"Acknowledgement_MarketDocument" in body[:500]:
            if b"No matching data" in body or r.status_code in (200, 400):
                log.info("ENTSO-E acknowledgement (HTTP %d) on %s: %s", r.status_code, safe,
                         ack_reason(body))
                return None
        if r.status_code == 429 or r.status_code >= 500:
            log.warning("ENTSO-E returned HTTP %d on %s, attempt %d", r.status_code, safe,
                        attempt)
            time.sleep(5 * attempt)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"ENTSO-E returned {r.status_code} for {safe}")
        return body
    raise RuntimeError(f"ENTSO-E did not respond after {retries} attempts: {safe}")


def _month_starts(start: date, end: date) -> Iterable[date]:
    m = date(start.year, start.month, 1)
    while m <= end:
        yield m
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)


def _local_midnight_utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=MADRID).astimezone(UTC)


def raw_path(name: str, key: str, month: date) -> Path:
    return RAW_DIR / name / key / f"{month:%Y-%m}.xml"


def download_month(name: str, key: str, month: date, session: requests.Session) -> Path | None:
    """Download one local month (midnight to midnight, Madrid time) untouched."""
    nxt = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    body = fetch(session, DATASETS[name].params(key), _local_midnight_utc(month),
                 _local_midnight_utc(nxt))
    if body is None:
        log.info("No data: %s %s %s", name, key, f"{month:%Y-%m}")
        return None
    path = raw_path(name, key, month)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return path


def download_range(names: Iterable[str], start: date, end: date) -> list[str]:
    """Download month by month. A month that fails is logged and does not stop the rest."""
    session = requests.Session()
    failed = []
    for name in names:
        for key in DATASETS[name].keys:
            for month in _month_starts(start, end):
                try:
                    download_month(name, key, month, session)
                except RuntimeError as exc:
                    log.error("%s", exc)
                    failed.append(f"{name} {key} {month:%Y-%m}")
                time.sleep(0.2)  # well below the 400 requests/min limit
            log.info("%s %s: downloaded up to %s", name, key, f"{end:%Y-%m}")
    if failed:
        log.error("Months that failed (%d): %s", len(failed), failed)
    return failed


# -------------------------------------------------------------------- processing


def build_processed(name: str) -> pd.DataFrame:
    """Parse a dataset's raw files and update only the months that change."""
    files = sorted((RAW_DIR / name).rglob("*.xml"))
    path = processed_path(name)
    for f in files:  # file by file: one month of A75 is already hundreds of thousands of points
        long = parse_document(f.read_bytes())
        if long.empty:
            continue
        written = upsert(path, to_dataset(name, long), DATASETS[name].unique)
        if written:
            log.info("%s: updated %s", name, ", ".join(written))
    df = read_dataset(path)
    log.info("%s: %d rows, %s to %s", path.name, len(df),
             df["delivery_date"].min(), df["delivery_date"].max())
    return df


def incomplete_days(df: pd.DataFrame) -> list[tuple[date, int, int]]:
    """Days with fewer periods than expected (92/96/100 at 15 min, 23/24/25 at 60 min).

    Returns (day, resolution, number of periods) for each incomplete day.
    """
    counts = df.groupby(["delivery_date", "resolution_min"]).size()
    out = []
    for (d, res), n in counts.items():
        minutes = int((_local_midnight_utc(d + timedelta(days=1))
                       - _local_midnight_utc(d)).total_seconds() // 60)
        if n < minutes // res:
            out.append((d, int(res), int(n)))
    return out


def check_quality(name: str, df: pd.DataFrame) -> list[str]:
    """Gaps per day and empty values; returns human-readable warnings."""
    issues = []
    ds = DATASETS[name]
    group_cols = [c for c in ds.unique if c not in ("delivery_start_utc", "resolution_min")]
    for key, g in df.groupby(group_cols) if group_cols else [((), df)]:
        days = pd.date_range(g["delivery_date"].min(), g["delivery_date"].max()).date
        missing = sorted(set(days) - set(g["delivery_date"]))
        if missing:
            issues.append(f"{name} {key}: {len(missing)} days without data, e.g. {missing[:3]}")
        incomplete = incomplete_days(g)
        if incomplete:
            issues.append(f"{name} {key}: {len(incomplete)} incomplete days, "
                          f"e.g. {incomplete[:3]}")
    n_nan = int(df[value_columns(name, df)].isna().sum().sum())
    if n_nan:
        issues.append(f"{name}: {n_nan} empty values")
    return issues


# ------------------------------------------------------------------------- probe


PROBE_SNAPSHOTS = PROCESSED_DIR / "entsoe_probe_snapshots"
# (dataset, target day relative to today in Madrid): tomorrow's forecasts, today's actuals
PROBE_TARGETS = (("load_forecast", 1), ("ws_forecast", 1), ("da_prices", 1),
                 ("load_actual", 0))


def probe(targets: Iterable[tuple[str, int]] = PROBE_TARGETS,
          now: datetime | None = None) -> pd.DataFrame:
    """Record what is published right now and store the values seen.

    * D+1 forecasts: do they already exist before gate closure?
    * Today's actuals: the last published period measures the real delay.

    Each CSV row says when we looked, how many points there were, the last period and a
    fingerprint of the values. The values also go to ``entsoe_probe_snapshots/`` (per
    month) to compare versions and measure later revisions.
    """
    now = now or datetime.now(UTC)
    checked = pd.Timestamp(now).floor("s")
    today = now.astimezone(MADRID).date()
    session = requests.Session()
    rows, snaps = [], []
    for name, offset in targets:
        key = DATASETS[name].keys[0]
        target = today + timedelta(days=offset)
        body = fetch(session, DATASETS[name].params(key), _local_midnight_utc(target),
                     _local_midnight_utc(target + timedelta(days=1)))
        long = parse_document(body) if body else pd.DataFrame(columns=LONG_COLUMNS)
        if name == "da_prices":
            long = long[long["contract_type"].isna()
                        | (long["contract_type"] == DAY_AHEAD_CONTRACT)]
        long = long.dropna(subset=["value"])
        digest = hashlib.sha1(long["value"].round(3).to_string().encode()).hexdigest()[:10]
        rows.append({"checked_at_utc": checked, "dataset": name, "key": key,
                     "target_day": target, "n_points": len(long),
                     "last_period_end_utc": long["delivery_end_utc"].max() if len(long)
                     else pd.NaT,
                     "values_sha1": digest if len(long) else ""})
        if len(long):
            snaps.append(long.assign(checked_at_utc=checked, dataset=name)[
                ["checked_at_utc", "dataset", "delivery_start_utc", "resolution_min",
                 "psr_type", "value"]])
    out = pd.DataFrame(rows)
    header = not PROBE_CSV.exists()
    PROBE_CSV.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(PROBE_CSV, mode="a", header=header, index=False)
    if snaps:
        snap = pd.concat(snaps, ignore_index=True)
        snap["psr_type"] = snap["psr_type"].map(PSR_TYPES).fillna(snap["psr_type"])
        upsert(PROBE_SNAPSHOTS, snap, ["checked_at_utc", "dataset", "psr_type",
                                       "delivery_start_utc", "resolution_min"],
               time_col="checked_at_utc")
    return out


# -------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="aem-entsoe", description=__doc__.splitlines()[0])
    p.add_argument("--datasets", default=",".join(DATASETS),
                   help="comma-separated list (defaults to all)")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backfill", help="download the history month by month")
    b.add_argument("--start", default="2019-01-01")
    b.add_argument("--end", default=None, help="defaults to tomorrow")
    u = sub.add_parser("update", help="re-download the months covering the last N days")
    u.add_argument("--days", type=int, default=7)
    sub.add_parser("rebuild", help="rebuild the parquets from data/raw")
    sub.add_parser("probe", help="record whether tomorrow's forecast is already published")
    a = p.parse_args(argv)

    names = [n.strip() for n in a.datasets.split(",") if n.strip()]
    unknown = set(names) - set(DATASETS)
    if unknown:
        p.error(f"Unknown datasets: {sorted(unknown)}")
    tomorrow = date.today() + timedelta(days=1)

    if a.cmd == "probe":
        print(probe().to_string(index=False))
        return
    start = tomorrow - timedelta(days=getattr(a, "days", 0))
    end = tomorrow
    if a.cmd == "backfill":
        start = date.fromisoformat(a.start)
        end = date.fromisoformat(a.end) if a.end else tomorrow
    for name in names:
        # Dataset by dataset: if the process dies, what was downloaded stays in its parquet.
        if a.cmd in ("backfill", "update"):
            download_range([name], start, end)
        if not (RAW_DIR / name).exists() and not processed_path(name).exists():
            continue
        df = build_processed(name)
        for msg in check_quality(name, df):
            log.warning("Quality: %s", msg)


if __name__ == "__main__":
    main()
