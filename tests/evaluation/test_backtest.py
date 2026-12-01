"""Tests del backtest: corte de información y ausencia de fugas."""

from datetime import date, timedelta

import pandas as pd
import pytest

from aem.data.availability import cutoff_utc
from aem.evaluation.backtest import (
    LeakageError,
    check_no_leakage,
    run_backtest,
    with_price_publication,
)
from aem.models.naive import default_naive_models

MADRID = "Europe/Madrid"


def prices_for(days: list[date]) -> pd.DataFrame:
    """Precios sintéticos a 15 min (mismo generador que ``tests/models/test_naive.py``)."""
    frames = []
    for d in days:
        start = pd.Timestamp(d, tz=MADRID).tz_convert("UTC")
        end = pd.Timestamp(d + timedelta(days=1), tz=MADRID).tz_convert("UTC")
        ts = pd.date_range(start, end, freq="15min", inclusive="left")
        local = ts.tz_convert(MADRID)
        frames.append(pd.DataFrame({
            "delivery_start_utc": ts,
            "delivery_date": d,
            "price_es": d.day * 1000 + local.hour * 60 + local.minute,
        }))
    return pd.concat(frames, ignore_index=True)


class SpyModel:
    """Guarda lo que ve en cada llamada y predice la media del histórico."""

    name = "spy"

    def __init__(self) -> None:
        self.seen: list[tuple[date, pd.Timestamp, pd.Timestamp]] = []

    def fit(self, history):
        return self

    def predict(self, history, target_utc):
        day = target_utc.tz_convert("Europe/Madrid")[0].date()
        self.seen.append((day, history["delivery_start_utc"].max(),
                          history["published_at_utc"].max()))
        return pd.Series(history["price_es"].mean(), index=target_utc)


DAYS = [date(2025, 12, 1) + timedelta(days=i) for i in range(20)]


def test_price_publication_is_1300_madrid_of_day_before():
    p = with_price_publication(prices_for([date(2025, 12, 10)]))
    assert (p["published_at_utc"] == pd.Timestamp("2025-12-09 12:00", tz="UTC")).all()


def test_history_stops_at_d_minus_1_and_before_cutoff():
    spy = SpyModel()
    run_backtest(prices_for(DAYS), [spy], DAYS[8], DAYS[-1])
    assert len(spy.seen) == len(DAYS) - 8
    for day, last_start, last_pub in spy.seen:
        start_of_day = pd.Timestamp(day, tz="Europe/Madrid").tz_convert("UTC")
        assert last_start < start_of_day
        assert last_start.tz_convert("Europe/Madrid").date() == day - timedelta(days=1)
        assert last_pub < cutoff_utc(day)


def test_forecasts_do_not_depend_on_prices_of_d():
    prices = prices_for(DAYS)
    models = default_naive_models() + [SpyModel()]
    base = run_backtest(prices, models, DAYS[8], DAYS[12])
    # Cambiar precios de D y posteriores no puede cambiar la previsión de D
    shocked = prices.copy()
    later = shocked["delivery_date"] >= DAYS[12]
    shocked.loc[later, "price_es"] += 10_000
    alt = run_backtest(shocked, models, DAYS[8], DAYS[12])
    pd.testing.assert_series_equal(base["forecast"], alt["forecast"])
    assert (alt["actual"] != base["actual"]).any()


def test_output_schema_and_published_at():
    out = run_backtest(prices_for(DAYS), default_naive_models(), DAYS[8], DAYS[9])
    assert set(out["model"]) == {"naive_similar_day", "naive_d1", "naive_d7"}
    assert len(out) == 3 * 2 * 96
    for day, g in out.groupby("delivery_date"):
        assert (g["published_at_utc"] == cutoff_utc(day)).all()


def test_missing_reference_gives_nan_not_crash():
    out = run_backtest(prices_for(DAYS), default_naive_models(), DAYS[1], DAYS[1])
    d7 = out[out["model"] == "naive_d7"]
    assert d7["forecast"].isna().all()
    assert out[out["model"] == "naive_d1"]["forecast"].notna().all()


def test_check_no_leakage_rejects_late_rows():
    day = DAYS[10]
    hist = with_price_publication(prices_for(DAYS[:11]))
    with pytest.raises(LeakageError):
        check_no_leakage(hist, day)
