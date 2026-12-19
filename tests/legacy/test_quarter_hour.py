"""Quarter-hour wrapper: the learned profile recovers a known shape and only looks back."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from aem.evaluation.backtest import run_backtest
from aem.legacy.models.quarter_hour import IntrahourProfile, QuarterHourModel
from aem.models.naive import NaiveLag

MADRID = "Europe/Madrid"
SHAPE = np.array([-3.0, -1.0, 1.0, 3.0])  # ramp inside every hour


def qh_prices(days: int, start: date = date(2025, 11, 3)) -> pd.DataFrame:
    parts = []
    rng = np.random.default_rng(1)
    for i in range(days):
        d = start + timedelta(days=i)
        ts = pd.date_range(pd.Timestamp(d, tz=MADRID).tz_convert("UTC"), periods=96,
                           freq="15min")
        hourly = 50 + rng.normal(0, 5, 24)
        parts.append(pd.DataFrame({"delivery_start_utc": ts, "delivery_date": d,
                                   "resolution_min": 15,
                                   "price_es": np.repeat(hourly, 4) + np.tile(SHAPE, 24)}))
    return pd.concat(parts, ignore_index=True)


def test_profile_recovers_shape_and_keeps_hourly_mean():
    prices = qh_prices(40)
    day = date(2025, 11, 3) + timedelta(days=39)
    fc = run_backtest(prices, [QuarterHourModel(NaiveLag(1))], day, day)
    f = fc["forecast"].to_numpy().reshape(24, 4)
    assert np.allclose(f - f.mean(axis=1, keepdims=True), SHAPE)
    assert fc["model"].iloc[0] == "naive_d1+profile"


def test_profile_ignores_day_d():
    prices = qh_prices(40)
    day = date(2025, 11, 3) + timedelta(days=39)
    target = pd.DatetimeIndex(prices.loc[prices["delivery_date"] == day, "delivery_start_utc"])
    model = IntrahourProfile()
    clean = model.predict(prices[prices["delivery_date"] < day], target)
    shocked = prices.copy()
    shocked.loc[shocked["delivery_date"] == day, "price_es"] *= -100
    assert np.allclose(clean, model.predict(shocked, target))
