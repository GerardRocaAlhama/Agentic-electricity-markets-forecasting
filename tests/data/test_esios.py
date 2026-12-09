"""ESIOS tests: parsing, DST days, UTC, wide schema and no leakage. No network."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd

from aem.data import esios
from aem.data.availability import available_as_of, cutoff_utc

FIX = Path(__file__).parent / "fixtures"


def payload(ind: int, start: str, n: int, res_name: str = "Hora", step_min: int = 60,
            value: float = 100.0) -> dict:
    t0 = pd.Timestamp(start, tz="UTC")
    values = [{"value": value + i, "datetime_utc": (t0 + pd.Timedelta(minutes=step_min * i))
               .strftime("%Y-%m-%dT%H:%M:%SZ"), "geo_id": 8741, "geo_name": "Península"}
              for i in range(n)]
    return {"indicator": {"id": ind, "name": "x", "tiempo": [{"name": res_name}],
                          "values": values}}


def test_parse_fixture_25_hour_day_and_drops_other_geos():
    df = esios.parse_indicator((FIX / "esios_1777_dst_autumn.json").read_bytes())
    assert len(df) == 25  # 2026-10-25 has 25 hours; the Canarias row is dropped
    assert str(df["delivery_start_utc"].dt.tz) == "UTC"
    assert (df["resolution_min"] == 60).all()
    assert df["delivery_start_utc"].iloc[0] == pd.Timestamp("2026-10-24 22:00", tz="UTC")
    assert df["value"].iloc[0] == 1000.0


def test_parse_23_hour_day():
    df = esios.parse_indicator(payload(1775, "2026-03-28 23:00", 23))
    wide = esios.to_dataset(df)
    assert set(wide["delivery_date"]) == {date(2026, 3, 29)}
    assert len(wide) == 23


def test_resolution_from_steps_when_tiempo_unknown():
    df = esios.parse_indicator(payload(1775, "2026-12-01 00:00", 8, "??", step_min=15))
    assert (df["resolution_min"] == 15).all()
    assert (df["delivery_end_utc"] - df["delivery_start_utc"]
            == pd.Timedelta(minutes=15)).all()


def test_empty_response():
    df = esios.parse_indicator({"indicator": {"id": 1777, "values": []}})
    assert df.empty
    assert esios.to_dataset(df).empty


def test_wide_dataset_one_column_per_indicator():
    long = pd.concat([
        esios.parse_indicator(payload(1775, "2026-12-08 23:00", 24, value=25_000)),
        esios.parse_indicator(payload(1777, "2026-12-08 23:00", 24, value=5_000)),
        esios.parse_indicator(payload(1779, "2026-12-08 23:00", 24, value=0)),
    ])
    wide = esios.to_dataset(long)
    assert list(wide.columns) == esios.COLUMNS
    assert len(wide) == 24
    assert wide["demand_mw"].iloc[0] == 25_000 and wide["wind_mw"].iloc[0] == 5_000
    assert set(wide["delivery_date"]) == {date(2026, 12, 9)}
    assert (wide["zone"] == "ES").all()
    # ESIOS returns the latest version only: the dataset says so (Critic, PR 15).
    assert (wide["vintage"] == "latest").all()
    assert (wide["published_rule"] == "rule_d-1_11:00_latest_version").all()


def test_published_at_is_11_madrid_on_d_minus_1():
    wide = esios.to_dataset(esios.parse_indicator(payload(1777, "2026-12-08 23:00", 24)))
    # Winter: 11:00 Madrid = 10:00 UTC on 2026-12-08
    assert (wide["published_at_utc"] == pd.Timestamp("2026-12-08 10:00", tz="UTC")).all()
    summer = esios.to_dataset(esios.parse_indicator(payload(1777, "2026-07-01 22:00", 24)))
    assert (summer["published_at_utc"] == pd.Timestamp("2026-07-01 09:00", tz="UTC")).all()


def test_no_leakage_d1_forecast_is_available_before_gate():
    """Every row selected for D was published before 12:00 Madrid on D-1."""
    d = date(2026, 12, 10)
    long = pd.concat([esios.parse_indicator(payload(1777, s, 24))
                      for s in ("2026-12-08 23:00", "2026-12-09 23:00", "2026-12-10 23:00")])
    wide = esios.to_dataset(long)
    sel = available_as_of(wide, d)
    assert (sel["published_at_utc"] < cutoff_utc(d)).all()
    assert d in set(sel["delivery_date"])  # D's own D+1 forecast is usable
    assert date(2026, 12, 11) not in set(sel["delivery_date"])  # D+1's is not yet


def test_build_processed_merges_months_and_keeps_other_columns(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "out"
    for ind, v in ((1775, 25_000), (1777, 5_000)):
        p = raw / str(ind) / "2026-12.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps(payload(ind, "2026-12-08 23:00", 24, value=v)))
    df = esios.build_processed(raw, out)
    assert len(df) == 24 and df["solar_pv_mw"].isna().all()
    # Later only the solar file is downloaded again: the stored demand/wind must survive.
    for ind in (1775, 1777):
        (raw / str(ind) / "2026-12.json").unlink()
    p = raw / "1779" / "2026-12.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps(payload(1779, "2026-12-08 23:00", 24, value=0)))
    df = esios.build_processed(raw, out)
    assert len(df) == 24
    assert df["demand_mw"].notna().all() and df["solar_pv_mw"].notna().all()


def test_token_never_in_url(monkeypatch):
    seen = {}

    class Resp:
        status_code = 200
        content = b"{}"

    class Sess:
        def get(self, url, params=None, headers=None, timeout=None):
            seen.update(url=url, params=params, headers=headers)
            return Resp()

    monkeypatch.setenv(esios.TOKEN_ENV, "secret-token")
    esios.fetch_indicator(1777, pd.Timestamp("2026-12-01", tz="UTC").to_pydatetime(),
                          pd.Timestamp("2026-12-02", tz="UTC").to_pydatetime(), Sess())
    assert "secret-token" not in seen["url"] + json.dumps(seen["params"])
    assert seen["headers"]["x-api-key"] == "secret-token"
