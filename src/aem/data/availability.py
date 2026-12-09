"""Availability rules: which information existed before the auction closed.

To forecast delivery day D (Madrid time) only what was published before 12:00 Madrid
local time on D-1 (gate closure of the SDAC/OMIE day-ahead market) may be used. In winter
that is 11:00 UTC and in summer 10:00 UTC; we use local time, which in summer is stricter
than a fixed "12:00 CET".

Each source stores ``published_at_utc`` per row (the actual publication time or an upper
bound documented in ``docs/decisions.md``). This module only compares against the cutoff.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

MADRID = ZoneInfo("Europe/Madrid")
GATE_CLOSURE_LOCAL = time(12, 0)


def cutoff_utc(delivery_day: date) -> pd.Timestamp:
    """Auction close for ``delivery_day``: 12:00 Madrid on D-1, in UTC."""
    d1 = delivery_day - timedelta(days=1)
    local = datetime.combine(d1, GATE_CLOSURE_LOCAL, tzinfo=MADRID)
    return pd.Timestamp(local.astimezone(UTC))


def local_time_on_day_before(delivery_day: date, hh: int, mm: int = 0) -> pd.Timestamp:
    """HH:MM Madrid (= Brussels) time on the day before ``delivery_day``, in UTC."""
    d1 = delivery_day - timedelta(days=1)
    return pd.Timestamp(datetime.combine(d1, time(hh, mm), tzinfo=MADRID).astimezone(UTC))


def available_as_of(df: pd.DataFrame, delivery_day: date) -> pd.DataFrame:
    """Rows published strictly before the auction close for ``delivery_day``."""
    if "published_at_utc" not in df.columns:
        raise KeyError("DataFrame has no published_at_utc: cannot filter out leakage")
    return df[df["published_at_utc"] < cutoff_utc(delivery_day)]
