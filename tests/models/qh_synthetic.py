"""Synthetic 15-min market driven by an ESIOS-like wind forecast, for the native models."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from aem.data.availability import local_time_on_day_before

MADRID = "Europe/Madrid"
START = date(2025, 10, 1)


def day_starts(d: date, minutes: int) -> pd.DatetimeIndex:
    start = pd.Timestamp(d, tz=MADRID).tz_convert("UTC")
    end = pd.Timestamp(d + timedelta(days=1), tz=MADRID).tz_convert("UTC")
    return pd.date_range(start, end, freq=f"{minutes}min", inclusive="left")


def qh_market(days: int, seed: int = 0, start: date = START
              ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(prices, esios): price = slot profile + AR(1) level - 0.004 * wind + noise.

    Covers the 2025-10-26 DST change (100 quarters). ESIOS forecasts for D are hourly and
    published at 11:00 Madrid on D-1, like the real indicators 1775/1777/1779.
    """
    rng = np.random.default_rng(seed)
    level, prices, esios = 0.0, [], []
    for i in range(days):
        d = start + timedelta(days=i)
        level = 0.8 * level + rng.normal(0, 5)
        hours = day_starts(d, 60)
        wind_h = np.clip(8000 + 4000 * rng.normal() + rng.normal(0, 500, len(hours)), 0, None)
        esios.append(pd.DataFrame({
            "delivery_start_utc": hours, "demand_mw": 28000.0, "wind_mw": wind_h,
            "solar_pv_mw": 0.0, "published_at_utc": local_time_on_day_before(d, 11)}))
        qs = day_starts(d, 15)
        loc = qs.tz_convert(MADRID)
        slot = (loc.hour * 60 + loc.minute) // 15
        wind_q = np.repeat(wind_h, 4)
        price = (60 + 20 * np.sin(slot / 96 * 2 * np.pi) + level - 0.004 * (wind_q - 8000)
                 + rng.normal(0, 1, len(qs)))
        prices.append(pd.DataFrame({"delivery_start_utc": qs, "delivery_date": d,
                                    "resolution_min": 15, "price_es": price}))
    return pd.concat(prices, ignore_index=True), pd.concat(esios, ignore_index=True)


def target_of(prices: pd.DataFrame, day: date) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(prices.loc[prices["delivery_date"] == day, "delivery_start_utc"])
