"""Tests for as-of snapshots: the last copy taken before the gate, never after."""

from __future__ import annotations

from datetime import date

import pandas as pd

from aem.data import esios
from aem.data.snapshots import as_of, days_with_snapshot

D = date(2026, 12, 10)  # gate: 12:00 Madrid on 12-09 = 11:00 UTC


def snaps(checked: list[str], value_by_check: list[float], dataset: str = "load_forecast"):
    t = pd.date_range("2026-12-09 23:00", periods=24, freq="h", tz="UTC")
    rows = []
    for c, v in zip(checked, value_by_check, strict=True):
        rows.append(pd.DataFrame({"checked_at_utc": pd.Timestamp(c, tz="UTC"),
                                  "dataset": dataset, "psr_type": "None",
                                  "delivery_start_utc": t, "resolution_min": 60, "value": v}))
    return pd.concat(rows, ignore_index=True)


def test_as_of_takes_last_copy_before_gate():
    df = snaps(["2026-12-09 08:17", "2026-12-09 10:17", "2026-12-09 11:17"], [1.0, 2.0, 3.0])
    got = as_of(df, D, keys=("dataset", "psr_type"))
    assert len(got) == 24 and (got["value"] == 2.0).all()  # 11:17 UTC is after the gate


def test_as_of_empty_when_only_post_gate_copies():
    df = snaps(["2026-12-09 13:00"], [9.0])
    assert as_of(df, D).empty
    assert days_with_snapshot(df) == []


def test_each_series_uses_its_own_latest_copy():
    a = snaps(["2026-12-09 08:17", "2026-12-09 10:17"], [1.0, 2.0], dataset="load_forecast")
    b = snaps(["2026-12-09 08:17"], [5.0], dataset="da_prices")
    got = as_of(pd.concat([a, b]), D, keys=("dataset", "psr_type"))
    assert got.groupby("dataset")["value"].first().to_dict() == {"da_prices": 5.0,
                                                                 "load_forecast": 2.0}


def test_esios_snapshot_frame_is_observed_time():
    t = pd.date_range("2026-12-09 23:00", periods=24, freq="h", tz="UTC")
    long = pd.concat([esios.parse_indicator({"indicator": {
        "id": ind, "tiempo": [{"name": "Hora"}],
        "values": [{"value": 1.0, "datetime_utc": x.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "geo_id": 8741} for x in t]}}) for ind in esios.INDICATORS])
    checked = pd.Timestamp("2026-12-09 10:17", tz="UTC")
    snap = esios.snapshot_frame(long, checked)
    assert (snap["published_at_utc"] == checked).all()
    assert (snap["checked_at_utc"] == checked).all()
    assert (snap["vintage"] == "observed").all()
    assert as_of(snap, D)["wind_mw"].tolist() == [1.0] * 24


def test_missing_psr_type_is_kept_as_a_group():
    """ENTSO-E load_forecast has psr_type NaN: groupby must not drop it (Critic, PR 15)."""
    df = snaps(["2026-12-09 08:17", "2026-12-09 10:17"], [1.0, 2.0])
    df["psr_type"] = None
    got = as_of(df, D, keys=("dataset", "psr_type"))
    assert len(got) == 24 and (got["value"] == 2.0).all()


def test_incomplete_last_copy_falls_back_to_previous_full_copy():
    df = snaps(["2026-12-09 08:17", "2026-12-09 10:17"], [1.0, 2.0])
    partial = df[(df["checked_at_utc"] == df["checked_at_utc"].max())].index[:5]
    df = df.drop(index=partial)  # the 10:17 copy misses 5 hours
    got = as_of(df, D, keys=("dataset", "psr_type"))
    assert len(got) == 24 and (got["value"] == 1.0).all()
    nan_copy = snaps(["2026-12-09 08:17", "2026-12-09 10:17"], [1.0, float("nan")])
    assert (as_of(nan_copy, D, keys=("dataset",))["value"] == 1.0).all()
