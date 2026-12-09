"""ESIOS (Red Eléctrica): demand, wind and solar forecasts for Spain. **Skeleton.**

Waiting for the personal token (requested for free by email to REE). When it arrives:

1. Store it as ``ESIOS_API_KEY`` in ``.env`` and in GitHub Secrets.
2. Verify with a real download the indicators in ``INDICATORS`` (the ids are candidates,
   **not verified**) and their publication time. ESIOS returns a history of values, but
   we must check whether it keeps the version that existed at 12:00 on D-1.
3. Complete ``parse_indicator`` and the tests in ``tests/data/test_esios.py`` using
   ``entsoe.py`` as the model.

Why it matters even though ENTSO-E is already in: ENTSO-E publishes the wind and solar
forecast for D at 17:00 on D-1 (after gate closure), so it is useless for day D. REE
publishes its D+1 forecasts earlier on ESIOS.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import UTC, datetime, timedelta

import requests

log = logging.getLogger(__name__)

API_URL = "https://api.esios.ree.es/indicators/{indicator_id}"
LIST_URL = "https://api.esios.ree.es/indicators"
HEADERS = {"User-Agent": "aem-research/0.1 (+python-requests)"}
TOKEN_ENV = "ESIOS_API_KEY"

# Candidates, not verified (see docstring).
INDICATORS: dict[str, int] = {
    "demand_forecast_d1": 460,
    "wind_forecast_d1": 541,
    "solar_pv_forecast_d1": 542,
}


class MissingTokenError(RuntimeError):
    pass


def _token() -> str:
    try:
        return os.environ[TOKEN_ENV]
    except KeyError:
        raise MissingTokenError(f"Missing environment variable {TOKEN_ENV}") from None


def fetch_indicator(indicator_id: int, start: datetime, end: datetime,
                    session: requests.Session | None = None) -> bytes:
    """Download the raw JSON of an indicator. The token goes in a header, never in the URL."""
    session = session or requests.Session()
    headers = {
        **HEADERS,
        "Accept": "application/json; application/vnd.esios-api-v1+json",
        "Content-Type": "application/json",
        "x-api-key": _token(),
    }
    params = {"start_date": start.isoformat(), "end_date": end.isoformat()}
    r = session.get(API_URL.format(indicator_id=indicator_id), params=params,
                    headers=headers, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"ESIOS returned {r.status_code} for indicator {indicator_id}")
    return r.content


def parse_indicator(raw: bytes):  # pragma: no cover - waiting for the token
    raise NotImplementedError("Pending: verify the real format once the token arrives")


# ------------------------------------------------------------ discovery (verification)


def _headers() -> dict[str, str]:
    return {**HEADERS, "Accept": "application/json; application/vnd.esios-api-v1+json",
            "Content-Type": "application/json", "x-api-key": _token()}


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
    keys = sorted({k for v in values for k in v})
    return {
        "id": ind.get("id"), "name": ind.get("name"), "short_name": ind.get("short_name"),
        "step_type": ind.get("step_type"), "tiempo": ind.get("tiempo"),
        "magnitud": ind.get("magnitud"), "values_updated_at": ind.get("values_updated_at"),
        "n_values": len(values), "value_keys": keys, "per_geo": by_geo,
        "first": values[0] if values else None, "last": values[-1] if values else None,
    }


def sample(ids: list[int], days_back: int = 1, days_ahead: int = 2) -> None:
    """Print the structure of each indicator over [today - back, today + ahead)."""
    session = requests.Session()
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    start, end = today - timedelta(days=days_back), today + timedelta(days=days_ahead)
    for i in ids:
        try:
            payload = json.loads(fetch_indicator(i, start, end, session))
            print(json.dumps(summarize(payload), ensure_ascii=False, default=str))
        except Exception as exc:  # noqa: BLE001 - verification only, keep going
            print(json.dumps({"id": i, "error": type(exc).__name__, "msg": str(exc)[:120]}))


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="aem-esios", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("discover", help="list forecast-like indicators (id and name)")
    s = sub.add_parser("sample", help="print the response structure of some indicators")
    s.add_argument("ids", nargs="*", type=int)
    a = p.parse_args(argv)
    if a.cmd == "discover":
        for i, name in discover():
            print(f"{i}\t{name}")
    else:
        sample(a.ids or list(INDICATORS.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
