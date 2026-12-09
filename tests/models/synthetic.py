"""Synthetic hourly prices driven by a load forecast, for the model tests."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from aem.data.availability import local_time_on_day_before

MADRID = "Europe/Madrid"
START = date(2025, 1, 6)


def synthetic_market(days: int, seed: int = 0, start: date = START
                     ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(prices, load_forecast): price = daily profile + AR(1) level + 0.01 * load + noise.

    Winter dates without DST changes; the load forecast of D is published at 10:00 Madrid
    of D-1, like ENTSO-E.
    """
    rng = np.random.default_rng(seed)
    profile = 50 + 20 * np.sin(np.arange(24) / 24 * 2 * np.pi)
    load_profile = 25000 + 5000 * np.sin((np.arange(24) - 6) / 24 * 2 * np.pi)
    level, prices, loads = 0.0, [], []
    for i in range(days):
        d = start + timedelta(days=i)
        level = 0.8 * level + rng.normal(0, 5)
        load = load_profile + rng.normal(0, 2000)
        ts = pd.date_range(pd.Timestamp(d, tz=MADRID).tz_convert("UTC"), periods=24, freq="h")
        prices.append(pd.DataFrame({
            "delivery_start_utc": ts, "delivery_date": d,
            "price_es": profile + level + 0.01 * (load - 25000) + rng.normal(0, 1, 24)}))
        loads.append(pd.DataFrame({
            "delivery_start_utc": ts, "load_mw": load,
            "published_at_utc": local_time_on_day_before(d, 10)}))
    return pd.concat(prices, ignore_index=True), pd.concat(loads, ignore_index=True)


def target_of(prices: pd.DataFrame, day: date) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(prices.loc[prices["delivery_date"] == day, "delivery_start_utc"])
