"""Open-Meteo Previous Runs tests: parsing, UTC and no leakage."""

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from aem.data.availability import available_as_of, cutoff_utc
from aem.data.meteo import MODEL_DELAY_H, load_locations, parse_response, request_params

FIX = Path(__file__).parent / "fixtures"


def payload() -> dict:
    return json.loads((FIX / "meteo_previous_runs.json").read_text())


def test_parse_shape_and_utc():
    df = parse_response(payload())
    assert set(df["location"]) == {"madrid", "zaragoza"}
    assert set(df["lead_days"]) == {1, 2}
    assert str(df["delivery_start_utc"].dt.tz) == "UTC"
    # the madrid day-2 row at 02:00 is fully empty and is dropped
    assert len(df) == 2 * 2 * 3 - 1
    z = df[(df["location"] == "zaragoza") & (df["lead_days"] == 1)]
    assert list(z["wind_speed_100m"]) == [12.0, 13.0, 14.0]


def test_published_at_upper_bound():
    df = parse_response(payload())
    row = df[(df["lead_days"] == 2)].iloc[0]
    # +1 h because the row carries the radiation of the next timestamp
    expected = row["delivery_start_utc"] - pd.Timedelta(hours=48 - 1 - MODEL_DELAY_H)
    assert row["published_at_utc"] == expected


def test_radiation_aligned_to_delivery_hour():
    # Open-Meteo: timestamp 11:00 carries the 10:00-11:00 mean. The 10:00 delivery row
    # (covering 10:00-11:00) must carry that value; temperature does not move.
    times = ["2025-06-01T10:00", "2025-06-01T11:00", "2025-06-01T12:00"]
    hourly = {"time": times}
    for v in ("temperature_2m", "wind_speed_100m", "cloud_cover"):
        for n in (1, 2):
            hourly[f"{v}_previous_day{n}"] = [20.0, 21.0, 22.0]
    for n in (1, 2):
        hourly[f"shortwave_radiation_previous_day{n}"] = [500.0, 600.0, 700.0]
    df = parse_response({"locations": ["madrid"],
                         "response": {"utc_offset_seconds": 0, "hourly": hourly}})
    d1 = df[df["lead_days"] == 1].reset_index(drop=True)
    assert list(d1["temperature_2m"]) == [20.0, 21.0, 22.0]
    assert d1["shortwave_radiation"].tolist()[:2] == [600.0, 700.0]
    assert pd.isna(d1["shortwave_radiation"].iloc[2])  # timestamp 13:00 missing


def test_location_count_mismatch_fails():
    p = payload()
    p["locations"] = ["madrid"]
    with pytest.raises(ValueError):
        parse_response(p)


def test_no_leak_lead2_covers_whole_day_lead1_does_not():
    # Day D = 15/07/2025 (summer): hours from 22:00 UTC on the 14th to 21:00 UTC on the 15th
    times = pd.date_range("2025-07-14 22:00", "2025-07-15 21:00", freq="h", tz="UTC")
    hourly = {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in times]}
    for v in ("temperature_2m", "wind_speed_100m", "shortwave_radiation", "cloud_cover"):
        for n in (1, 2):
            hourly[f"{v}_previous_day{n}"] = [1.0] * len(times)
    df = parse_response({"locations": ["madrid"],
                         "response": {"utc_offset_seconds": 0, "hourly": hourly}})
    d = date(2025, 7, 15)
    sel = available_as_of(df, d)
    assert (sel["published_at_utc"] < cutoff_utc(d)).all()
    assert (sel["lead_days"] == 2).sum() == 24
    assert 0 < (sel["lead_days"] == 1).sum() < 24


def test_config_locations_and_params():
    locs = load_locations()
    assert "madrid" in locs
    params = request_params(locs, date(2025, 1, 1), date(2025, 1, 31))
    assert params["timezone"] == "GMT"
    assert len(params["latitude"].split(",")) == len(locs)
    assert "temperature_2m_previous_day2" in params["hourly"]
