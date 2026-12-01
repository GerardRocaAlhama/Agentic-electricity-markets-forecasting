"""Tests de las variables de forma intrahoraria."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from aem.features.intrahour import (
    deviation_features,
    features_for_day,
    level_slope,
    quarter_deviations,
)

MADRID = "Europe/Madrid"


def slots(day: date, minutes: int = 15) -> pd.DatetimeIndex:
    start = pd.Timestamp(day, tz=MADRID).tz_convert("UTC")
    end = pd.Timestamp(day + timedelta(days=1), tz=MADRID).tz_convert("UTC")
    return pd.date_range(start, end, freq=f"{minutes}min", inclusive="left")


def qh_prices(days: list[date], shape=(-3.0, -1.0, 1.0, 3.0), base: float = 50.0):
    parts = []
    for d in days:
        ts = slots(d)
        parts.append(pd.DataFrame({
            "delivery_start_utc": ts, "delivery_date": d,
            "price_es": base + d.day + np.array(shape)[ts.minute // 15],
        }))
    return pd.concat(parts, ignore_index=True)


def test_deviation_is_shape_and_ignores_level():
    dev = quarter_deviations(qh_prices([date(2025, 12, 1), date(2025, 12, 2)]))
    assert dev.shape == (2, 96)
    assert list(dev.iloc[0, :4]) == [-3.0, -1.0, 1.0, 3.0]


def test_hourly_days_have_no_shape():
    hourly = pd.DataFrame({"delivery_start_utc": slots(date(2025, 9, 1), 60),
                           "delivery_date": date(2025, 9, 1), "price_es": 10.0})
    assert quarter_deviations(hourly).empty


def test_features_use_only_previous_days():
    days = [date(2025, 12, 1) + timedelta(days=i) for i in range(10)]
    prices = qh_prices(days)
    # el último día tiene otra forma: no puede aparecer en sus propias variables
    last = prices["delivery_date"] == days[-1]
    prices.loc[last, "price_es"] += 100 * (prices.loc[last, "delivery_start_utc"].dt.minute)
    feats = deviation_features(quarter_deviations(prices))
    x = features_for_day(feats, days[-1], slots(days[-1]), pd.Series(dtype=float))
    assert (x["dev_d1"].iloc[:4] == [-3.0, -1.0, 1.0, 3.0]).all()
    assert (x["dev_mean28"].abs() <= 3.0).all()
    # y se pueden pedir las variables del día siguiente al último con datos
    nxt = days[-1] + timedelta(days=1)
    x2 = features_for_day(feats, nxt, slots(nxt), pd.Series(dtype=float))
    assert x2["dev_d1"].abs().max() > 3.0


def test_dst_days_map_by_local_clock():
    days = [date(2026, 3, 28), date(2026, 3, 29), date(2026, 3, 30)]
    feats = deviation_features(quarter_deviations(qh_prices(days)))
    x = features_for_day(feats, date(2026, 3, 30), slots(date(2026, 3, 30)),
                         pd.Series(dtype=float))
    local = x.index.tz_convert(MADRID)
    at2 = x[(local.hour == 2)]
    assert (at2["dev_d1"] == 0.0).all()  # 02:xx no existió el 29/03
    dev_cols = ["dev_d1", "dev_d7", "dev_mean7", "dev_mean28"]
    assert len(x) == 96 and not x[dev_cols].isna().any().any()


def test_slope_is_one_sided_at_day_edges():
    idx = pd.date_range("2025-12-01 23:00", periods=24, freq="h", tz="UTC")
    s = level_slope(pd.Series(np.arange(24.0) ** 2, index=idx))
    assert s.iloc[0] == 1.0  # 1 - 0, sin mirar el día anterior
    assert s.iloc[-1] == 23**2 - 22**2  # sin mirar D+1
    assert s.iloc[5] == (36 - 16) / 2
