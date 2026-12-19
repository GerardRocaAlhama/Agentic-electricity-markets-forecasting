"""Daily price matrix (local day × 24 hours) and lags for LEAR.

LEAR works with 24-hour days. DST-change days are normalised **using only data from the
day itself**, so no information leaks in from another day:

- 23 h day (local hour 02 missing): filled with the mean of hours 01 and 03.
- 25 h day (local hour 02 appears twice): the mean of the two is used.
- 15-min data: each local hour is the mean of its quarters.

``to_target_slots`` goes the other way: it spreads the 24 hourly forecasts over the
actual periods of the target day (92/96/100 quarters or 23/24/25 hours).
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

MADRID = "Europe/Madrid"
HOURS = list(range(24))
#: Lags in days used by LEAR (Lago et al., 2021).
PRICE_LAGS = (1, 2, 3, 7)


def daily_matrix(history: pd.DataFrame, price_col: str = "price_es") -> pd.DataFrame:
    """Prices by local day (rows, ``date``) and local hour 0-23 (columns).

    Incomplete days (some hour without data after normalising the DST change) are
    dropped: better to lose a training sample than to invent prices.
    """
    if history.empty:
        return pd.DataFrame(columns=HOURS, dtype=float)
    local = history["delivery_start_utc"].dt.tz_convert(MADRID)
    frame = pd.DataFrame(
        {"day": local.dt.date.to_numpy(), "hour": local.dt.hour.to_numpy(),
         "price": history[price_col].to_numpy(dtype=float)}
    )
    # mean per local hour: covers quarters and the repeated hour of the 25 h day
    mat = frame.pivot_table(index="day", columns="hour", values="price", aggfunc="mean")
    mat = mat.reindex(columns=HOURS)
    # gap of the 23 h day: mean of the neighbouring hours of the same day
    gap = mat[2].isna() & mat[1].notna() & mat[3].notna()
    mat.loc[gap, 2] = (mat.loc[gap, 1] + mat.loc[gap, 3]) / 2
    mat = mat.dropna()
    mat.index = pd.Index(mat.index, name="day")
    mat.columns = pd.Index(HOURS, name="hour")
    return mat.sort_index()


def lagged_inputs(
    mat: pd.DataFrame, day: date, lags: tuple[int, ...] = PRICE_LAGS
) -> np.ndarray | None:
    """Price input vector to forecast ``day``: 24 hours of each lag.

    Returns ``None`` if any lagged day is missing. Only reads rows ``day - lag`` with
    ``lag >= 1``: never the day itself.
    """
    if min(lags) < 1:
        raise ValueError("Lags must be >= 1 day")
    rows = []
    for lag in lags:
        key = day - timedelta(days=lag)
        if key not in mat.index or mat.loc[key].isna().any():
            return None
        rows.append(mat.loc[key].to_numpy(dtype=float))
    return np.concatenate(rows)


def weekday_dummies(day: date) -> np.ndarray:
    """7 day-of-week 0/1 variables (Monday = 0)."""
    out = np.zeros(7)
    out[day.weekday()] = 1.0
    return out


def to_target_slots(hourly_forecast: np.ndarray, target_utc: pd.DatetimeIndex) -> pd.Series:
    """Spread 24 forecasts per local hour over the actual periods of the target day."""
    hours = target_utc.tz_convert(MADRID).hour
    return pd.Series(np.asarray(hourly_forecast, dtype=float)[hours], index=target_utc)
