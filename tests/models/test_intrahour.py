"""Tests del modelo de forma: aprende la forma, respeta el nivel y no mira el día D."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from aem.data.availability import cutoff_utc
from aem.evaluation.backtest import run_backtest
from aem.models.base import InsufficientHistoryError
from aem.models.intrahour import IntrahourShape, LevelFlat, LevelProfile28

MADRID = "Europe/Madrid"
DAYS = [date(2025, 12, 1) + timedelta(days=i) for i in range(45)]


def slots(day: date) -> pd.DatetimeIndex:
    start = pd.Timestamp(day, tz=MADRID).tz_convert("UTC")
    end = pd.Timestamp(day + timedelta(days=1), tz=MADRID).tz_convert("UTC")
    return pd.date_range(start, end, freq="15min", inclusive="left")


def make_data(seed: int = 0):
    """Precio = nivel horario + forma que sube con la pendiente del nivel + ruido."""
    rng = np.random.default_rng(seed)
    prices, level = [], []
    for d in DAYS:
        ts = slots(d)
        hours = ts.floor("h").unique()
        lvl = pd.Series(80 + 30 * np.sin(np.arange(len(hours)) / 4) + rng.normal(0, 3),
                        index=hours)
        slope = np.gradient(lvl.to_numpy())
        pos = ts.minute // 15
        shape = (pos - 1.5) * 0.5 * slope[np.searchsorted(hours, ts.floor("h"))]
        p = lvl.reindex(ts.floor("h")).to_numpy() + shape + rng.normal(0, 0.5, len(ts))
        prices.append(pd.DataFrame({"delivery_start_utc": ts, "delivery_date": d,
                                    "price_es": p}))
        level.append(pd.DataFrame({"delivery_start_utc": hours, "delivery_date": d,
                                   "model": "lear_prices", "forecast": lvl.to_numpy(),
                                   "published_at_utc": cutoff_utc(d)}))
    return pd.concat(prices, ignore_index=True), pd.concat(level, ignore_index=True)


def test_shape_beats_flat_and_keeps_hourly_level():
    prices, level = make_data()
    fc = run_backtest(prices, [IntrahourShape(level), LevelFlat(level), LevelProfile28(level)],
                      DAYS[35], DAYS[-1])
    err = fc.assign(ae=(fc["forecast"] - fc["actual"]).abs()).groupby("model")["ae"].mean()
    assert err["lear_shape"] < err["lear_flat"]
    wide = fc.pivot_table(index="delivery_start_utc", columns="model", values="forecast")
    hourly = wide.groupby(wide.index.floor("h")).mean()
    assert np.allclose(hourly["lear_shape"], hourly["lear_flat"])
    assert np.allclose(hourly["lear_profile28"], hourly["lear_flat"])


def test_shape_ignores_prices_of_d_and_later():
    prices, level = make_data()
    day = DAYS[40]
    base = run_backtest(prices, [IntrahourShape(level)], day, day)
    shocked = prices.copy()
    later = shocked["delivery_date"] >= day
    shocked.loc[later, "price_es"] += 1000 * (shocked.loc[later].index % 4)
    alt = run_backtest(shocked, [IntrahourShape(level)], day, day)
    pd.testing.assert_series_equal(base["forecast"], alt["forecast"])


def test_shape_drops_rows_of_d_even_if_given():
    prices, level = make_data()
    day = DAYS[40]
    target = slots(day)
    clean = prices[prices["delivery_date"] < day]
    leaky = prices[prices["delivery_date"] <= day].copy()
    leaky.loc[leaky["delivery_date"] == day, "price_es"] = 1e6
    m = IntrahourShape(level)
    pd.testing.assert_series_equal(m.predict(clean, target), m.predict(leaky, target))


def test_level_published_after_cutoff_is_rejected():
    prices, level = make_data()
    day = DAYS[40]
    late = level.copy()
    late.loc[late["delivery_date"] == day, "published_at_utc"] += pd.Timedelta(minutes=1)
    with pytest.raises(InsufficientHistoryError):
        LevelFlat(late).predict(prices, slots(day))


def test_needs_min_training_days():
    prices, level = make_data()
    with pytest.raises(InsufficientHistoryError):
        IntrahourShape(level).predict(prices[prices["delivery_date"] < DAYS[10]],
                                      slots(DAYS[10]))
