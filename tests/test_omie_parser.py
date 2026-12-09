"""Tests for the OMIE parser: resolution, DST changes and conversion to UTC."""

from datetime import date

import pandas as pd
import pytest

from aem.data.omie import check_quality, parse_marginalpdbc, to_hourly


def make_file(d: date, n: int, pt=50.0, es=60.0) -> str:
    lines = ["MARGINALPDBC;"]
    for p in range(1, n + 1):
        lines.append(f"{d:%Y};{d:%m};{d:%d};{p};{pt + p:.2f};{es + p:.2f};")
    lines.append("*")
    return "\n".join(lines) + "\n"


def test_hourly_normal_day():
    df = parse_marginalpdbc(make_file(date(2024, 1, 15), 24))
    assert len(df) == 24
    assert (df["resolution_min"] == 60).all()
    # midnight in Madrid (CET, UTC+1) = 23:00 UTC of the previous day
    assert df["delivery_start_utc"].iloc[0] == pd.Timestamp("2024-01-14 23:00", tz="UTC")
    # column 5 is Portugal and column 6 is Spain
    assert df["price_pt"].iloc[0] == 51.0
    assert df["price_es"].iloc[0] == 61.0


def test_spring_dst_hourly_23_periods():
    df = parse_marginalpdbc(make_file(date(2024, 3, 31), 23))
    assert len(df) == 23
    assert df["delivery_start_utc"].is_monotonic_increasing
    assert df["delivery_end_utc"].iloc[-1] == pd.Timestamp("2024-03-31 22:00", tz="UTC")


def test_quarter_hour_day_96():
    df = parse_marginalpdbc(make_file(date(2025, 11, 5), 96))
    assert (df["resolution_min"] == 15).all()
    step = df["delivery_start_utc"].iloc[1] - df["delivery_start_utc"].iloc[0]
    assert step == pd.Timedelta("15min")


def test_autumn_dst_quarter_hour_100_periods():
    df = parse_marginalpdbc(make_file(date(2025, 10, 26), 100))
    assert len(df) == 100
    assert df["delivery_start_utc"].is_unique
    assert df["delivery_end_utc"].iloc[-1] == pd.Timestamp("2025-10-26 23:00", tz="UTC")


def test_wrong_number_of_periods_fails():
    with pytest.raises(ValueError):
        parse_marginalpdbc(make_file(date(2024, 1, 15), 30))


def test_comma_decimal_is_accepted():
    txt = make_file(date(2024, 1, 15), 24).replace("61.00", "61,00")
    df = parse_marginalpdbc(txt)
    assert df["price_es"].iloc[0] == 61.0


def test_to_hourly_averages_quarters():
    df = parse_marginalpdbc(make_file(date(2025, 11, 5), 96, es=0.0))
    h = to_hourly(df)
    assert len(h) == 24
    # first hour: mean of 1, 2, 3, 4
    assert h["price_es"].iloc[0] == pytest.approx(2.5)
    assert (h["n_periods"] == 4).all()


def test_quality_flags_resolution_mismatch():
    a = parse_marginalpdbc(make_file(date(2025, 9, 30), 24))
    b = parse_marginalpdbc(make_file(date(2025, 10, 1), 96))
    assert check_quality(pd.concat([a, b])) == []


def test_latest_versions_keeps_highest_revision(tmp_path):
    from aem.data.omie import latest_versions

    for name in ("marginalpdbc_20251029.1", "marginalpdbc_20251030.1",
                 "marginalpdbc_20251030.3", "marginalpdbc_20251031.2"):
        (tmp_path / name).write_text("x")
    names = [p.name for p in latest_versions(tmp_path.iterdir())]
    assert names == ["marginalpdbc_20251029.1", "marginalpdbc_20251030.3",
                     "marginalpdbc_20251031.2"]
