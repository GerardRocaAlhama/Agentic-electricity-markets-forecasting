"""Tests de LEAR: aprende un proceso sencillo, usa solo el pasado y no mira el día D."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from aem.evaluation.backtest import run_backtest
from aem.models.base import InsufficientHistoryError
from aem.models.lear import LEAR, _Asinh

MADRID = "Europe/Madrid"


def synthetic(days: int, seed: int = 0, start: date = date(2025, 6, 1)) -> pd.DataFrame:
    """Precio horario = perfil diario + nivel AR(1) por día + ruido (sin cambio de hora)."""
    rng = np.random.default_rng(seed)
    profile = 50 + 20 * np.sin(np.arange(24) / 24 * 2 * np.pi)
    level, parts = 0.0, []
    for i in range(days):
        d = start + timedelta(days=i)
        level = 0.8 * level + rng.normal(0, 5)
        ts = pd.date_range(pd.Timestamp(d, tz=MADRID).tz_convert("UTC"), periods=24, freq="h")
        parts.append(pd.DataFrame({"delivery_start_utc": ts, "delivery_date": d,
                                   "price_es": profile + level + rng.normal(0, 1, 24)}))
    return pd.concat(parts, ignore_index=True)


def test_asinh_roundtrip_and_train_only_stats():
    y = np.array([-10.0, 0.0, 5.0, 50.0, 300.0])
    tf = _Asinh(y)
    assert np.allclose(tf.inverse(tf.forward(y)), y)
    assert tf.median == 5.0


def test_lear_beats_naive_on_ar_process():
    prices = synthetic(150)
    start = date(2025, 6, 1) + timedelta(days=120)
    end = start + timedelta(days=14)
    from aem.models.naive import NaiveLag

    fc = run_backtest(prices, [LEAR(windows=(56, 84)), NaiveLag(1)], start, end)
    err = fc.assign(ae=(fc["forecast"] - fc["actual"]).abs()).groupby("model")["ae"].mean()
    assert err["lear_prices"] < err["naive_d1"]


def test_lear_ignores_prices_of_d_and_later():
    prices = synthetic(110)
    day = date(2025, 6, 1) + timedelta(days=100)
    model = LEAR(windows=(56,))
    base = run_backtest(prices, [model], day, day)
    shocked = prices.copy()
    shocked.loc[shocked["delivery_date"] >= day, "price_es"] *= 50
    alt = run_backtest(shocked, [model], day, day)
    pd.testing.assert_series_equal(base["forecast"], alt["forecast"])


def test_lear_drops_rows_of_d_even_if_given():
    """Aunque alguien le pase el día D en el histórico, LEAR no lo usa."""
    prices = synthetic(110)
    day = date(2025, 6, 1) + timedelta(days=100)
    target = pd.DatetimeIndex(prices.loc[prices["delivery_date"] == day, "delivery_start_utc"])
    clean = prices[prices["delivery_date"] < day]
    leaky = prices[prices["delivery_date"] <= day].copy()
    leaky.loc[leaky["delivery_date"] == day, "price_es"] = 1e6
    model = LEAR(windows=(56,))
    pd.testing.assert_series_equal(model.predict(clean, target), model.predict(leaky, target))


def test_lear_needs_enough_history():
    prices = synthetic(20)
    day = date(2025, 6, 1) + timedelta(days=19)
    target = pd.DatetimeIndex(prices.loc[prices["delivery_date"] == day, "delivery_start_utc"])
    with pytest.raises(InsufficientHistoryError):
        LEAR(windows=(56,)).predict(prices[prices["delivery_date"] < day], target)
