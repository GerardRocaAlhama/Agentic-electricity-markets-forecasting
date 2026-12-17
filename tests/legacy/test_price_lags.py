"""Tests for the daily price matrix and the spread to the target day's periods."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from aem.legacy.features.price_lags import daily_matrix, lagged_inputs, to_target_slots

MADRID = "Europe/Madrid"


def slots(day: date, minutes: int = 60) -> pd.DatetimeIndex:
    start = pd.Timestamp(day, tz=MADRID).tz_convert("UTC")
    end = pd.Timestamp(day + timedelta(days=1), tz=MADRID).tz_convert("UTC")
    return pd.date_range(start, end, freq=f"{minutes}min", inclusive="left")


def frame(days: list[date], minutes: int = 60) -> pd.DataFrame:
    parts = []
    for d in days:
        ts = slots(d, minutes)
        local = ts.tz_convert(MADRID)
        parts.append(pd.DataFrame({"delivery_start_utc": ts, "delivery_date": d,
                                   "price_es": d.day * 100 + local.hour.astype(float)}))
    return pd.concat(parts, ignore_index=True)


def test_normal_day_is_24_local_hours():
    mat = daily_matrix(frame([date(2025, 12, 10)]))
    assert mat.shape == (1, 24)
    assert list(mat.iloc[0]) == [1000 + h for h in range(24)]


def test_23h_day_fills_hour_2_with_neighbours():
    mat = daily_matrix(frame([date(2026, 3, 29)]))
    assert mat.loc[date(2026, 3, 29), 2] == (2901 + 2903) / 2


def test_25h_day_averages_repeated_hour():
    df = frame([date(2026, 10, 25)])
    local_h = df["delivery_start_utc"].dt.tz_convert(MADRID).dt.hour
    second = (local_h == 2) & (df["delivery_start_utc"].dt.hour == 1)
    df.loc[second, "price_es"] = 0.0
    mat = daily_matrix(df)
    assert mat.loc[date(2026, 10, 25), 2] == (2502 + 0) / 2


def test_quarters_are_averaged_per_hour():
    df = frame([date(2025, 12, 10)], minutes=15)
    df["price_es"] = np.arange(len(df), dtype=float)
    mat = daily_matrix(df)
    assert mat.loc[date(2025, 12, 10), 0] == 1.5  # mean of 0, 1, 2, 3


def test_incomplete_day_is_dropped():
    df = frame([date(2025, 12, 10), date(2025, 12, 11)]).drop(index=[30])
    assert list(daily_matrix(df).index) == [date(2025, 12, 10)]


def test_lagged_inputs_never_read_the_day_itself():
    days = [date(2025, 12, 1) + timedelta(days=i) for i in range(10)]
    mat = daily_matrix(frame(days))
    x = lagged_inputs(mat, date(2025, 12, 10))
    assert x is not None and len(x) == 96
    assert x[0] == 900 and x[24] == 800 and x[48] == 700 and x[72] == 300
    assert lagged_inputs(mat, date(2025, 12, 5)) is None  # D-7 missing


def test_to_target_slots_handles_dst_days():
    f = np.arange(24, dtype=float)
    short = to_target_slots(f, slots(date(2026, 3, 29), 15))
    assert len(short) == 92 and 2.0 not in set(short)
    long = to_target_slots(f, slots(date(2026, 10, 25), 15))
    assert len(long) == 100 and (long == 2.0).sum() == 8
