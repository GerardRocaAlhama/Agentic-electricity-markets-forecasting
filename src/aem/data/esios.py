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

import os
from datetime import datetime

import requests

API_URL = "https://api.esios.ree.es/indicators/{indicator_id}"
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
