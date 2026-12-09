"""Tests for aem.data.quality on small synthetic datasets (no network, no real files)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pandas as pd
import pytest

from aem.data import quality as q

MADRID = q.MADRID


def frame(days: list[date], res: int = 15, value: float = 50.0, **extra) -> pd.DataFrame:
    """One row per period of each Madrid delivery day, in UTC."""
    rows = []
    for d in days:
        start = pd.Timestamp(datetime.combine(d, time(0), tzinfo=MADRID)).tz_convert("UTC")
        end = pd.Timestamp(datetime.combine(d + timedelta(days=1), time(0),
                                            tzinfo=MADRID)).tz_convert("UTC")
        for t in pd.date_range(start, end, freq=f"{res}min", inclusive="left"):
            rows.append({"delivery_start_utc": t, "delivery_date": d, "resolution_min": res,
                         "value": value, **extra})
    return pd.DataFrame(rows)


def spec(**kw) -> q.Spec:
    base = dict(name="toy", source="entsoe", path=Path("unused"), series=(),
                unique=("delivery_start_utc", "resolution_min"), values=("value",),
                ranges={"value": (-500, 4000)},
                freshness=q.Freshness(1, time(13), time(15)))
    base.update(kw)
    return q.Spec(**base)


def days(start: str, n: int) -> list[date]:
    d0 = date.fromisoformat(start)
    return [d0 + timedelta(days=i) for i in range(n)]


NOW = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)  # 16:00 Madrid: D+1 prices are due
CFG = q.Config()


# ----------------------------------------------------------------- day length


@pytest.mark.parametrize("d, minutes", [
    (date(2026, 3, 29), 23 * 60),  # spring forward
    (date(2026, 10, 25), 25 * 60),  # fall back
    (date(2026, 12, 9), 24 * 60),
])
def test_day_minutes_handles_dst(d, minutes):
    assert q.day_minutes(d) == minutes


def test_dst_days_are_complete_with_92_and_100_quarters():
    df = frame([date(2026, 3, 29), date(2026, 3, 30)] + days("2026-10-24", 3))
    df = df[df["delivery_date"] <= date(2026, 10, 26)]
    assert len(df[df["delivery_date"] == date(2026, 3, 29)]) == 92
    assert len(df[df["delivery_date"] == date(2026, 10, 25)]) == 100
    # Only check the two windows: the months in between are not in this frame.
    for part in (df[df["delivery_date"] < date(2026, 4, 1)],
                 df[df["delivery_date"] > date(2026, 10, 1)]):
        assert not q.check_completeness(spec(), part, CFG, NOW)


# ----------------------------------------------------------------- completeness


def test_missing_quarter_in_old_day_is_an_error():
    df = frame(days("2026-11-01", 10))
    df = df.drop(index=df.index[100])
    issues = q.check_completeness(spec(), df, CFG, NOW)
    assert [i.severity for i in issues] == [q.ERROR]
    assert "2026-11-02 (1425/1440 min)" in issues[0].message


def test_missing_day_is_an_error():
    d = days("2026-11-01", 10)
    issues = q.check_completeness(spec(), frame(d[:3] + d[4:]), CFG, NOW)
    assert issues and issues[0].severity == q.ERROR
    assert "2026-11-04 (0/1440 min)" in issues[0].message


def test_recent_gap_is_only_a_warning():
    df = frame(days("2026-12-01", 9))
    df = df.drop(index=df.index[-5])  # a quarter of 2026-12-09
    issues = q.check_completeness(spec(), df, CFG, NOW)
    assert [i.severity for i in issues] == [q.WARNING]


def test_known_gap_is_info():
    d = days("2026-11-01", 10)
    cfg = q.Config(known_gaps={"toy": {date(2026, 11, 4): "source outage"}})
    issues = q.check_completeness(spec(), frame(d[:3] + d[4:]), cfg, NOW)
    assert [i.severity for i in issues] == [q.INFO]


def test_known_gap_can_be_limited_to_one_series():
    a = frame(days("2026-11-01", 3), zone="ES")
    b = frame(days("2026-11-01", 3), zone="FR")
    b = b[b["delivery_date"] != date(2026, 11, 2)]
    cfg = q.Config(known_gaps={"toy/ES": {date(2026, 11, 2): "x"}})
    s = spec(series=("zone",), unique=("zone", "delivery_start_utc", "resolution_min"))
    issues = q.check_completeness(s, pd.concat([a, b]), cfg, NOW)
    assert [(i.severity, "toy/FR" in i.message) for i in issues] == [(q.ERROR, True)]


def test_switch_from_hourly_to_quarter_hourly_in_one_day_is_complete():
    d = date(2022, 5, 23)
    hourly = frame([d], res=60)
    qh = frame([d], res=15)
    cut = hourly["delivery_start_utc"].iloc[2]
    df = pd.concat([hourly[hourly["delivery_start_utc"] < cut],
                    qh[qh["delivery_start_utc"] >= cut]])
    assert len(df) == 2 + 88
    now = datetime(2022, 5, 25, 15, tzinfo=UTC)
    assert not q.check_completeness(spec(), df, CFG, now)
    assert not q.check_duplicates(spec(), df)


def test_partial_first_day_and_horizon_edge_are_not_gaps():
    df = frame(days("2026-11-30", 12))  # up to 2026-12-11, beyond the due day 12-10
    df = df.iloc[10:]  # archive starts mid-day
    df = df.iloc[:-20]  # forecast horizon ends mid-day on 12-11
    assert not q.check_completeness(spec(), df, CFG, NOW)


def test_actuals_skip_today():
    s = spec(actual=True, freshness=q.Freshness(-1, time(2), time(9)))
    df = frame(days("2026-12-01", 9)).iloc[:-50]  # today (12-09) is half published
    assert not q.check_completeness(s, df, CFG, NOW)


# ----------------------------------------------------------------- other checks


def test_duplicates_and_double_resolution_are_errors():
    df = frame(days("2026-12-01", 2))
    dup = pd.concat([df, df.iloc[:3]])
    assert q.check_duplicates(spec(), dup)[0].check == "duplicates"
    other_res = df.iloc[:1].assign(resolution_min=60)
    issues = q.check_duplicates(spec(), pd.concat([df, other_res]))
    assert "more than one resolution" in issues[0].message


def test_resolution_policy_for_omie():
    s = spec(fixed_resolution_from_qh=True)
    ok = pd.concat([frame([date(2025, 9, 30)], res=60), frame([date(2025, 10, 1)], res=15)])
    assert not q.check_resolution(s, ok)
    bad = frame([date(2025, 9, 30)], res=15)
    assert q.check_resolution(s, bad)[0].severity == q.ERROR


def test_ranges():
    df = frame(days("2026-12-01", 1))
    df.loc[5, "value"] = 5000.0
    issues = q.check_ranges(spec(), df)
    assert issues and "outside [-500, 4000]" in issues[0].message


def test_nulls_only_in_recent_window():
    df = frame(days("2026-10-01", 70))
    df.loc[df["delivery_date"] < date(2026, 11, 1), "value"] = None  # old: ignored
    assert not [i for i in q.check_nulls(spec(), df, CFG, NOW) if i.severity == q.ERROR]
    df.loc[df["delivery_date"] >= date(2026, 12, 1), "value"] = None
    assert q.check_nulls(spec(), df, CFG, NOW)[0].severity == q.ERROR


def test_published_after_delivery_is_a_leak():
    df = frame(days("2026-12-01", 1))
    df["published_at_utc"] = df["delivery_start_utc"] - pd.Timedelta(hours=12)
    s = spec(forecast=True)
    assert not q.check_published_at(s, df)
    df.loc[3, "published_at_utc"] = df.loc[3, "delivery_start_utc"]
    assert q.check_published_at(s, df)[0].check == "published_at"


def test_schema_requires_utc():
    df = frame(days("2026-12-01", 1))
    df["delivery_start_utc"] = df["delivery_start_utc"].dt.tz_localize(None)
    assert q.check_schema(spec(), df)[0].check == "schema"


def test_flatline_load():
    s = spec(values=("load_mw",), ranges={})
    df = frame(days("2026-12-05", 2)).rename(columns={"value": "load_mw"})
    df["load_mw"] = range(len(df))
    assert not q.check_flatline(s, df, CFG, NOW)
    df.loc[10:30, "load_mw"] = 25_000  # 21 quarters = 5.25 h
    assert q.check_flatline(s, df, CFG, NOW)[0].severity == q.WARNING


def test_cross_source_prices_must_match():
    omie = frame(days("2026-12-05", 2)).rename(columns={"value": "price_es"})
    omie["price_pt"] = omie["price_es"]
    ent = pd.concat([
        frame(days("2026-12-05", 2), zone=z).rename(columns={"value": "price_eur_mwh"})
        for z in ("ES", "PT")
    ])
    assert not q.check_cross_source(omie, ent, CFG, NOW)
    omie.loc[7, "price_es"] = 99.0
    issues = q.check_cross_source(omie, ent, CFG, NOW)
    assert issues[0].severity == q.ERROR and "price_es" in issues[0].message


# ----------------------------------------------------------------- freshness


def test_expected_last_day_follows_madrid_time():
    f = q.Freshness(1, time(13), time(15))
    # 12:30 UTC = 13:30 Madrid in winter: published (ingest may try) but before deadline
    t = datetime(2026, 12, 9, 12, 30, tzinfo=UTC)
    assert f.expected_last_day(t, strict=False) == date(2026, 12, 10)
    assert f.expected_last_day(t, strict=True) == date(2026, 12, 9)
    # 23:30 UTC is already the next day in Madrid
    t = datetime(2026, 12, 9, 23, 30, tzinfo=UTC)
    assert f.expected_last_day(t, strict=True) == date(2026, 12, 10)


def test_freshness_error_when_tomorrow_missing_after_deadline():
    df = frame(days("2026-12-01", 9))  # up to 12-09, 12-10 missing at 16:00 Madrid
    issues = q.check_freshness(spec(), df, NOW)
    assert issues and issues[0].check == "freshness"
    df = frame(days("2026-12-01", 10))
    assert not q.check_freshness(spec(), df, NOW)


def test_freshness_tolerates_one_missing_quarter():
    df = frame(days("2026-12-01", 10)).iloc[:-1]
    assert not q.check_freshness(spec(), df, NOW)


# ----------------------------------------------------------------- revisions


def test_detect_revisions():
    old = frame(days("2026-12-01", 2))
    new = pd.concat([old, frame(days("2026-12-03", 1))], ignore_index=True)
    new.loc[5, "value"] = 60.0
    new.loc[100, "value"] = None
    revs = q.detect_revisions(old, new, ["delivery_start_utc", "resolution_min"], ["value"])
    assert revs.to_dict("records") == [
        {"delivery_date": date(2026, 12, 1), "n_changed": 1, "max_abs_change": 10.0},
        {"delivery_date": date(2026, 12, 2), "n_changed": 1, "max_abs_change": 0.0},
    ]
    same = q.detect_revisions(old, old, ["delivery_start_utc", "resolution_min"], ["value"])
    assert same.empty


# ----------------------------------------------------------------- runner, config


def test_exit_codes():
    assert q.exit_code([]) == 0
    assert q.exit_code([q.Issue(q.WARNING, "x", "revisions", "")]) == 0
    assert q.exit_code([q.Issue(q.ERROR, "x", "freshness", "")]) == 1
    assert q.exit_code([q.Issue(q.ERROR, "x", "freshness", ""),
                        q.Issue(q.ERROR, "x", "duplicates", "")]) == 2


def test_run_checks_clean_dataset_passes(tmp_path):
    df = frame(days("2026-11-20", 21))
    issues = q.run_checks({"toy": spec()}, CFG, NOW, frames={"toy": df},
                          snapshots_dir=tmp_path)
    assert q.exit_code(issues) == 0, issues


def test_load_config(tmp_path):
    p = tmp_path / "dq.yaml"
    p.write_text("recent_days: 7\nknown_gaps:\n"
                 "  - dataset: toy\n    series: ES\n    reason: outage\n"
                 "    days: [2025-04-28, 2025-04-29]\n")
    cfg = q.load_config(p)
    assert cfg.recent_days == 7
    assert cfg.known("toy", "ES", date(2025, 4, 29)) == "outage"
    assert cfg.known("toy", "FR", date(2025, 4, 29)) is None


def test_repo_config_parses():
    cfg = q.load_config()
    assert cfg.known("entsoe_load_actual", "ES", date(2025, 4, 28))


def test_report_markdown():
    md = q.to_markdown([q.Issue(q.ERROR, "toy", "range", "a|b")], NOW)
    assert "FAILED" in md and "a\\|b" in md


def test_snapshot_warning_after_gate_only():
    snap = frame([date(2026, 12, 10)])
    snap["checked_at_utc"] = pd.Timestamp("2026-12-09 09:17", tz="UTC")  # 10:17 Madrid
    assert not q.check_snapshots("esios_forecast_d1_snapshots", snap, NOW)
    late = snap.assign(checked_at_utc=pd.Timestamp("2026-12-09 12:17", tz="UTC"))
    issues = q.check_snapshots("esios_forecast_d1_snapshots", late, NOW)
    assert issues and issues[0].check == "snapshot" and issues[0].severity == q.WARNING
    morning = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)  # before the gate: nothing to say
    assert not q.check_snapshots("esios_forecast_d1_snapshots", late, morning)
