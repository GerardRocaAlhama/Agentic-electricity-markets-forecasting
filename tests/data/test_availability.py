"""Tests for the auction cutoff (12:00 Madrid on D-1)."""

from datetime import date

import pandas as pd
import pytest

from aem.data.availability import available_as_of, cutoff_utc


def test_cutoff_winter_and_summer():
    assert cutoff_utc(date(2024, 1, 15)) == pd.Timestamp("2024-01-14 11:00", tz="UTC")
    assert cutoff_utc(date(2024, 7, 15)) == pd.Timestamp("2024-07-14 10:00", tz="UTC")


def test_cutoff_around_dst_changes():
    # D-1 = 30/03/2025 is already summer time (switch at 02:00)
    assert cutoff_utc(date(2025, 3, 31)) == pd.Timestamp("2025-03-30 10:00", tz="UTC")
    # D-1 = 26/10/2025 is already winter time
    assert cutoff_utc(date(2025, 10, 27)) == pd.Timestamp("2025-10-26 11:00", tz="UTC")


def test_available_as_of_is_strict_and_requires_column():
    c = cutoff_utc(date(2024, 1, 15))
    df = pd.DataFrame({"published_at_utc": [c - pd.Timedelta("1min"), c]})
    assert len(available_as_of(df, date(2024, 1, 15))) == 1
    with pytest.raises(KeyError):
        available_as_of(pd.DataFrame({"x": [1]}), date(2024, 1, 15))
