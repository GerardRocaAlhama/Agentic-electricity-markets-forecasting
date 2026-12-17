"""As-of filter of exogenous forecasts and the shared daily design."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from aem.data.availability import cutoff_utc, local_time_on_day_before
from aem.legacy.features.daily_design import daily_design
from aem.legacy.features.exog import AsOfDailyMatrix
from aem.legacy.features.price_lags import daily_matrix

MADRID = "Europe/Madrid"


def load_frame(days: list[date], pub_hour: int = 10) -> pd.DataFrame:
    parts = []
    for d in days:
        ts = pd.date_range(pd.Timestamp(d, tz=MADRID).tz_convert("UTC"), periods=24, freq="h")
        parts.append(pd.DataFrame({"delivery_start_utc": ts, "load_mw": float(d.day),
                                   "published_at_utc": local_time_on_day_before(d, pub_hour)}))
    return pd.concat(parts, ignore_index=True)


def test_load_of_d_published_before_cutoff_is_available():
    d = date(2025, 1, 20)
    mat = AsOfDailyMatrix(load_frame([d - timedelta(days=1), d]), "load_mw")
    assert d in mat.as_of(d).index


def test_forecast_published_after_cutoff_is_excluded():
    """Wind/solar style: published 18:00 on D-1, after the 12:00 gate closure."""
    d = date(2025, 1, 20)
    mat = AsOfDailyMatrix(load_frame([d - timedelta(days=1), d], pub_hour=18), "load_mw")
    out = mat.as_of(d)
    assert d not in out.index
    assert d - timedelta(days=1) in out.index


def test_partly_late_day_is_dropped_whole():
    d = date(2025, 1, 20)
    frame = load_frame([d])
    frame.loc[frame.index[-1], "published_at_utc"] = cutoff_utc(d)  # one late row
    assert AsOfDailyMatrix(frame, "load_mw").as_of(d).empty


def test_missing_published_at_is_refused():
    with pytest.raises(KeyError):
        AsOfDailyMatrix(load_frame([date(2025, 1, 20)]).drop(columns="published_at_utc"),
                        "load_mw")


def test_daily_design_alignment_and_no_target_row_in_training():
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(20)]
    prices = load_frame(days).rename(columns={"load_mw": "price_es"})
    mat = daily_matrix(prices)
    day = date(2025, 1, 21)
    load = AsOfDailyMatrix(load_frame([*days, day]), "load_mw").as_of(day)
    design = daily_design(mat, day, (1, 7), {"load": (load, (0, 1))})
    # price lag 1 of the target = prices of D-1 (value = day of month 20)
    assert np.all(design.x_target[design.blocks["price_l1"]] == 20)
    assert np.all(design.x_target[design.blocks["price_l7"]] == 14)
    assert np.all(design.x_target[design.blocks["load_s0"]] == 21)  # forecast for D
    assert np.all(design.x_target[design.blocks["load_s1"]] == 20)
    assert design.days.max() < pd.Timestamp(day)


def test_daily_design_refuses_prices_of_target_day():
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(10)]
    mat = daily_matrix(load_frame(days).rename(columns={"load_mw": "price_es"}))
    with pytest.raises(ValueError):
        daily_design(mat, days[-1], (1,))
