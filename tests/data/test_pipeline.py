"""Tests for the pipeline planner (which source runs when). No network."""

from __future__ import annotations

from datetime import UTC, datetime

from aem.data import pipeline

NIGHT = datetime(2026, 12, 9, 1, 0, tzinfo=UTC)  # 02:00 Madrid: outside the probe window
MORNING = datetime(2026, 12, 9, 8, 0, tzinfo=UTC)  # 09:00 Madrid: probe window


def names(steps):
    return [(s.name, s.argv) for s in steps]


def test_nothing_due_nothing_runs():
    assert pipeline.plan([], NIGHT) == []


def test_probe_windows():
    # ENTSO-E probe only before the gate; ESIOS probe from 08:00 to 20:00 Madrid.
    assert names(pipeline.plan([], MORNING)) == [("entsoe", ("probe",)), ("esios", ("probe",))]
    noon = datetime(2026, 12, 9, 11, 0, tzinfo=UTC)  # 12:00 Madrid: gate closed
    assert names(pipeline.plan([], noon)) == [("esios", ("probe",))]
    evening = datetime(2026, 12, 9, 19, 0, tzinfo=UTC)  # 20:00 Madrid
    assert pipeline.plan([], evening) == []


def test_esios_update_when_due():
    assert names(pipeline.plan(["esios_forecast_d1"], NIGHT)) == [
        ("esios", ("update", "--days", "7"))]


def test_only_due_entsoe_datasets_are_updated_then_gaps_filled():
    steps = names(pipeline.plan(["entsoe_da_prices", "entsoe_ws_forecast"], NIGHT))
    assert steps == [
        ("entsoe", ("--datasets", "da_prices,ws_forecast", "update", "--days", "7")),
        ("omie", ("fill-gaps",)),
    ]


def test_omie_and_meteo():
    steps = names(pipeline.plan(["omie_da_prices", "meteo_forecast"], NIGHT))
    assert steps == [
        ("omie", ("update", "--days", "7")),
        ("omie", ("fill-gaps",)),
        ("meteo", ("update", "--days", "7")),
    ]


def test_force_runs_every_source():
    sources = {s.name for s in pipeline.plan([], NIGHT, force=True)}
    assert sources == {"omie", "entsoe", "esios", "meteo"}


def test_failed_step_does_not_stop_the_rest(monkeypatch):
    calls = []

    def boom(argv):
        calls.append(("boom", argv))
        raise RuntimeError("secret-url?token=x")

    def ok(argv):
        calls.append(("ok", argv))

    monkeypatch.setattr(pipeline, "_entry", lambda src: boom if src == "entsoe" else ok)
    failed = pipeline.execute([pipeline.Step("entsoe", ("update",)),
                               pipeline.Step("meteo", ("update",))])
    assert failed == ["entsoe update"]
    assert [c[0] for c in calls] == ["boom", "ok"]


def test_failure_message_hides_exception_text(monkeypatch, capsys):
    def boom(argv):
        raise RuntimeError("https://api?securityToken=abc")

    monkeypatch.setattr(pipeline, "_entry", lambda src: boom)
    pipeline.execute([pipeline.Step("entsoe", ("update",))])
    out = capsys.readouterr().out
    assert "securityToken" not in out and "RuntimeError" in out


def test_secrets_status_reports_presence_only():
    status = pipeline.secrets_status({"ENTSOE_API_KEY": "abc", "ESIOS_API_KEY": "  "})
    assert status == {"ENTSOE_API_KEY": True, "ESIOS_API_KEY": False}
    assert "abc" not in repr(status)


def test_wait_for_load_forecast_window():
    # Winter: 10:05 Madrid = 09:05 UTC.
    assert pipeline.seconds_to_load_forecast(datetime(2026, 12, 15, 4, 59, tzinfo=UTC)) == 0
    six_madrid = datetime(2026, 12, 15, 5, 0, tzinfo=UTC)
    assert pipeline.seconds_to_load_forecast(six_madrid) == 4 * 3600 + 301
    assert pipeline.seconds_to_load_forecast(MORNING) == 3901  # 09:00 Madrid
    assert pipeline.seconds_to_load_forecast(datetime(2026, 12, 15, 9, 5, tzinfo=UTC)) == 0
    assert pipeline.seconds_to_load_forecast(NIGHT) == 0


def test_wait_for_load_forecast_window_summer():
    # Summer: 10:05 Madrid = 08:05 UTC.
    assert pipeline.seconds_to_load_forecast(datetime(2026, 7, 1, 7, 0, tzinfo=UTC)) == 3901
    assert pipeline.seconds_to_load_forecast(datetime(2026, 7, 1, 8, 5, tzinfo=UTC)) == 0
