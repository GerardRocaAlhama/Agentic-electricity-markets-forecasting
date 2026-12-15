"""Tests of the live forecast: issued before gate closure, no leakage, write-once, scoring."""

from datetime import date, timedelta

import pandas as pd
import pytest

from aem.data.availability import cutoff_utc
from aem.evaluation.backtest import with_price_publication
from aem.evaluation.live import (
    LateForecastError,
    delivery_slots_utc,
    forecast_path,
    is_urgent,
    load_live_forecasts,
    make_forecasts,
    next_delivery_day,
    open_target_days,
    run_forecast,
    write_once,
)
from aem.evaluation.scoreboard import daily_scores, scoreboard, scored_forecasts
from aem.models.naive import NaiveLag, NaiveSimilarDay

MADRID = "Europe/Madrid"


def prices_for(days: list[date], offset: float = 0.0) -> pd.DataFrame:
    """Synthetic 15-min prices: distinct per day and per period."""
    frames = []
    for d in days:
        ts = delivery_slots_utc(d)
        local = ts.tz_convert(MADRID)
        frames.append(pd.DataFrame({
            "delivery_start_utc": ts,
            "delivery_date": d,
            "price_es": d.day * 1000 + local.hour * 60 + local.minute + offset,
        }))
    return pd.concat(frames, ignore_index=True)


def span(start: date, n: int) -> list[date]:
    return [start + timedelta(days=i) for i in range(n)]


class SpyModel:
    name = "spy"

    def __init__(self) -> None:
        self.max_published = None
        self.max_delivery = None

    def fit(self, history):
        return self

    def predict(self, history, target_utc):
        self.max_published = history["published_at_utc"].max()
        self.max_delivery = history["delivery_start_utc"].max()
        return pd.Series(1.0, index=target_utc)


def test_delivery_slots_handle_dst():
    assert len(delivery_slots_utc(date(2026, 3, 29))) == 92
    assert len(delivery_slots_utc(date(2026, 10, 25))) == 100
    assert len(delivery_slots_utc(date(2026, 12, 10))) == 96


def test_next_delivery_day_uses_madrid_date():
    # 23:30 UTC on 9 Dec is already 10 Dec in Madrid: tomorrow is 11 Dec.
    assert next_delivery_day(pd.Timestamp("2026-12-09 23:30", tz="UTC")) == date(2026, 12, 11)
    assert next_delivery_day(pd.Timestamp("2026-12-09 09:00", tz="UTC")) == date(2026, 12, 10)


def test_open_target_days():
    # 09:00 UTC = 10:00 Madrid: tomorrow's gate (12:00 today) is still open.
    assert open_target_days(pd.Timestamp("2026-12-09 09:00", tz="UTC")) == [
        date(2026, 12, 10), date(2026, 12, 11)]
    # 11:00 UTC = 12:00 Madrid: tomorrow's gate just closed.
    assert open_target_days(pd.Timestamp("2026-12-09 11:00", tz="UTC")) == [date(2026, 12, 11)]
    # Summer: the gate is at 10:00 UTC.
    assert open_target_days(pd.Timestamp("2026-07-01 10:30", tz="UTC")) == [date(2026, 7, 3)]


def test_model_sees_nothing_after_gate_closure():
    # Prices exist up to and including D (as they would after OMIE publishes at 13:00).
    day = date(2026, 12, 10)
    prices = with_price_publication(prices_for(span(date(2026, 11, 20), 21)))
    spy = SpyModel()
    make_forecasts(prices, [spy], day, cutoff_utc(day) - pd.Timedelta(hours=2))
    assert spy.max_published < cutoff_utc(day)
    # Latest delivery seen is D-1 (published on D-2), never D.
    assert spy.max_delivery.tz_convert(MADRID).date() == day - timedelta(days=1)


def test_model_sees_nothing_after_issue_time():
    day = date(2026, 12, 10)
    prices = with_price_publication(prices_for(span(date(2026, 11, 20), 21)))
    spy = SpyModel()
    issued = pd.Timestamp("2026-12-08 11:00", tz="UTC")  # before D-1 prices are published
    make_forecasts(prices, [spy], day, issued)
    assert spy.max_published <= issued
    assert spy.max_delivery.tz_convert(MADRID).date() == day - timedelta(days=2)


def test_late_forecast_is_refused():
    day = date(2026, 12, 10)
    prices = with_price_publication(prices_for(span(date(2026, 11, 20), 20)))
    with pytest.raises(LateForecastError):
        make_forecasts(prices, [SpyModel()], day, cutoff_utc(day))


def test_write_once_never_overwrites(tmp_path):
    path = tmp_path / "f.parquet"
    write_once(pd.DataFrame({"a": [1]}), path)
    with pytest.raises(FileExistsError):
        write_once(pd.DataFrame({"a": [2]}), path)
    assert pd.read_parquet(path)["a"].tolist() == [1]


def test_run_forecast_stores_each_model_once(tmp_path):
    day = date(2026, 12, 10)
    prices = with_price_publication(prices_for(span(date(2026, 11, 20), 20)))
    models = [NaiveSimilarDay(), NaiveLag(1)]
    issued = cutoff_utc(day) - pd.Timedelta(hours=3)
    first = run_forecast(prices, models, day, issued, tmp_path, clock=lambda: issued)
    assert first.written == ["naive_similar_day", "naive_d1"] and not first.failed
    before = pd.read_parquet(forecast_path(tmp_path, day, "naive_d1"))

    later = issued + pd.Timedelta(hours=1)
    second = run_forecast(prices, models, day, later, tmp_path, clock=lambda: later)
    assert second.written == [] and second.skipped_existing == ["naive_similar_day", "naive_d1"]
    pd.testing.assert_frame_equal(before, pd.read_parquet(forecast_path(tmp_path, day,
                                                                        "naive_d1")))
    stored = load_live_forecasts(tmp_path)
    assert len(stored) == 2 * 96
    assert (stored["issued_at_utc"] < stored["cutoff_utc"]).all()


def test_forecast_finishing_after_gate_closure_is_not_stored(tmp_path):
    day = date(2026, 12, 10)
    prices = with_price_publication(prices_for(span(date(2026, 11, 20), 20)))
    cut = cutoff_utc(day)
    run = run_forecast(prices, [NaiveLag(1)], day, cut - pd.Timedelta(seconds=10), tmp_path,
                       clock=lambda: cut + pd.Timedelta(seconds=1))
    assert run.written == [] and "naive_d1" in run.failed
    assert not forecast_path(tmp_path, day, "naive_d1").exists()


def test_missing_history_is_reported_not_written(tmp_path):
    day = date(2026, 12, 10)
    # D-1 (9 Dec) missing: naive_d1 cannot forecast.
    days = [d for d in span(date(2026, 11, 20), 20) if d != date(2026, 12, 9)]
    prices = with_price_publication(prices_for(days))
    issued = cutoff_utc(day) - pd.Timedelta(hours=1)
    run = run_forecast(prices, [NaiveLag(1), NaiveLag(7)], day, issued, tmp_path,
                       clock=lambda: issued)
    assert run.written == ["naive_d7"]
    assert "naive_d1" in run.failed
    assert not forecast_path(tmp_path, day, "naive_d1").exists()


def test_scoreboard_rmae_against_reference(tmp_path):
    days = span(date(2026, 11, 1), 30)
    prices = with_price_publication(prices_for(days))
    for d in days[8:]:
        issued = cutoff_utc(d) - pd.Timedelta(hours=2)
        run_forecast(prices, [NaiveSimilarDay(), NaiveLag(1), NaiveLag(7)], d, issued,
                     tmp_path, clock=lambda issued=issued: issued)
    scored = scored_forecasts(load_live_forecasts(tmp_path), prices)
    board = scoreboard(scored)
    allw = board[board["window"] == "all"].set_index("model")
    assert allw.loc["naive_similar_day", "rmae"] == pytest.approx(1.0)
    # Synthetic prices are day*1000 + minute: the error of lag k is 1000*k (no month wrap).
    assert allw.loc["naive_d1", "mae"] == pytest.approx(1000.0)
    assert allw.loc["naive_d7", "mae"] == pytest.approx(7000.0)
    assert set(board["window"]) == {"last_7_days", "last_30_days", "all"}
    assert len(daily_scores(scored)) == 3 * 22


def test_late_rows_are_not_scored():
    ts = delivery_slots_utc(date(2026, 12, 10))
    cut = cutoff_utc(date(2026, 12, 10))
    fc = pd.DataFrame({"delivery_start_utc": ts, "delivery_date": date(2026, 12, 10),
                       "model": "m", "forecast": 1.0, "issued_at_utc": cut, "cutoff_utc": cut})
    prices = prices_for([date(2026, 12, 10)])
    assert scored_forecasts(fc, prices).empty


def test_missing_forecast_not_urgent_before_load_forecast_is_published():
    """Runs before 10:00 Madrid on D-1 (load forecast not out yet) must not fail."""
    gate = cutoff_utc(date(2026, 12, 16))  # 11:00 UTC on 2026-12-15 (winter)
    published = pd.Timestamp("2026-12-15 09:00", tz="UTC")  # 10:00 Madrid
    assert not is_urgent(gate, pd.Timestamp("2026-12-15 08:58", tz="UTC"))
    assert not is_urgent(gate, published)
    assert is_urgent(gate, pd.Timestamp("2026-12-15 10:01", tz="UTC"))


def test_urgency_window_is_after_summer_load_forecast_publication():
    gate = cutoff_utc(date(2026, 7, 2))  # 10:00 UTC on 2026-07-01 (summer)
    assert not is_urgent(gate, pd.Timestamp("2026-07-01 08:30", tz="UTC"))
    assert is_urgent(gate, pd.Timestamp("2026-07-01 09:30", tz="UTC"))
