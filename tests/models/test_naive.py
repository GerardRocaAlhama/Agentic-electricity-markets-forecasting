"""Naive model tests: matching by Madrid clock time and DST-change days."""

from datetime import date, timedelta

import pandas as pd
import pytest

from aem.models.base import InsufficientHistoryError
from aem.models.naive import (
    NaiveLag,
    NaiveSimilarDay,
    lagged_same_clock_time,
    similar_day_lag,
)

MADRID = "Europe/Madrid"


def day_slots(day: date, minutes: int = 15) -> pd.DatetimeIndex:
    """Delivery starts (UTC) of a Madrid local day (92/96/100 quarters with DST)."""
    start = pd.Timestamp(day, tz=MADRID).tz_convert("UTC")
    end = pd.Timestamp(day + timedelta(days=1), tz=MADRID).tz_convert("UTC")
    return pd.date_range(start, end, freq=f"{minutes}min", inclusive="left")


def prices_for(days: list[date], minutes: int = 15) -> pd.DataFrame:
    """Price = day of month * 1000 + local minutes since midnight (easy to read)."""
    frames = []
    for d in days:
        ts = day_slots(d, minutes)
        local = ts.tz_convert(MADRID)
        frames.append(pd.DataFrame({
            "delivery_start_utc": ts,
            "delivery_date": d,
            "price_es": d.day * 1000 + local.hour * 60 + local.minute,
        }))
    return pd.concat(frames, ignore_index=True)


def test_similar_day_lag_by_weekday():
    # 01/12/2025 is a Monday
    lags = [similar_day_lag(date(2025, 12, 1) + timedelta(days=i)) for i in range(7)]
    assert lags == [7, 1, 1, 1, 1, 7, 7]


def test_same_clock_time_on_normal_day():
    d = date(2025, 12, 10)
    hist = prices_for([d - timedelta(days=1)])
    fc = lagged_same_clock_time(hist, day_slots(d), 1)
    assert len(fc) == 96
    assert (fc.to_numpy() == hist["price_es"].to_numpy()).all()


def test_target_after_spring_dst_uses_same_wall_clock():
    # 30/03/2025 has 23 h; 06/04 (D+7) uses D-7 at the same local time
    target = date(2025, 4, 6)
    hist = prices_for([date(2025, 3, 30)])
    fc = lagged_same_clock_time(hist, day_slots(target), 7)
    local = fc.index.tz_convert(MADRID)
    minutes = local.hour * 60 + local.minute
    # 02:00-02:45 does not exist on 30/03: the last earlier period (01:45) is used
    gap = (minutes >= 120) & (minutes < 180)
    assert (fc[gap] == 30 * 1000 + 105).all()
    assert (fc[~gap].to_numpy() == 30 * 1000 + minutes[~gap]).all()


def test_25h_target_day_gets_100_values_and_repeats_hour():
    target = date(2026, 10, 25)
    hist = prices_for([target - timedelta(days=1)])
    fc = lagged_same_clock_time(hist, day_slots(target), 1)
    assert len(fc) == 100 and not fc.isna().any()
    local = fc.index.tz_convert(MADRID)
    at_0215 = fc[(local.hour == 2) & (local.minute == 15)]
    assert len(at_0215) == 2 and at_0215.nunique() == 1


def test_25h_reference_day_uses_first_occurrence():
    ref = date(2026, 10, 25)
    hist = prices_for([ref])
    # Different marker on the second occurrence of 02:xx to tell them apart
    local = hist["delivery_start_utc"].dt.tz_convert(MADRID)
    second = (local.dt.hour == 2) & (hist["delivery_start_utc"].dt.hour == 1)
    hist.loc[second, "price_es"] = -1
    fc = lagged_same_clock_time(hist, day_slots(ref + timedelta(days=7)), 7)
    assert (fc >= 0).all()


def test_hourly_reference_fills_quarters():
    target = date(2025, 10, 3)
    hist = prices_for([date(2025, 9, 26)], minutes=60)
    fc = lagged_same_clock_time(hist, day_slots(target), 7)
    local = fc.index.tz_convert(MADRID)
    assert (fc.to_numpy() == 26 * 1000 + local.hour * 60).all()


def test_missing_reference_raises():
    hist = prices_for([date(2025, 12, 1)])
    with pytest.raises(InsufficientHistoryError):
        lagged_same_clock_time(hist, day_slots(date(2025, 12, 10)), 1)


def test_models_pick_the_right_lag():
    monday, tuesday = date(2025, 12, 8), date(2025, 12, 9)
    hist = prices_for([monday - timedelta(days=7 - i) for i in range(8)])  # 01/12 .. 08/12
    sd = NaiveSimilarDay()
    assert sd.predict(hist, day_slots(monday)).iloc[0] == 1 * 1000
    assert sd.predict(hist, day_slots(tuesday)).iloc[0] == 8 * 1000
    assert NaiveLag(7).predict(hist, day_slots(tuesday)).iloc[0] == 2 * 1000


def test_incomplete_reference_day_raises():
    d = date(2025, 12, 10)
    hist = prices_for([d - timedelta(days=1)]).drop(index=[40, 41])  # 2 quarters missing
    with pytest.raises(InsufficientHistoryError):
        lagged_same_clock_time(hist, day_slots(d), 1)


def test_23h_reference_day_is_complete():
    hist = prices_for([date(2026, 3, 29)])  # 92 quarters: not an incomplete day
    fc = lagged_same_clock_time(hist, day_slots(date(2026, 3, 30)), 1)
    assert fc.notna().all()
