"""Quarter-hour wrapper: any hourly model + a simple intra-hour profile, usable live.

(Named ``quarter_hour`` so it does not clash with ``models/intrahour.py`` of the open
shape-model PR, whose Lasso shape is more accurate but needs stored level forecasts.
``IntrahourProfile`` here is the same idea as its ``LevelProfile28`` benchmark, but takes
the as-of price history directly, so the daily job can call it without stored forecasts.)

Intra-hour shape: how the 4 quarters of an hour deviate from the hourly mean.

Since 01/10/2025 the Spanish day-ahead market clears in 15-minute periods. The hourly
models predict the hourly mean; this module adds the **shape** of the quarters inside
each hour (literature step 4, benchmark "mean profile of the last 28 days" of [10]).

``IntrahourProfile`` learns, from the last ``window_days`` complete 15-minute days of the
as-of history, the mean deviation of each quarter from its hour's mean, by local hour and
minute (0/15/30/45). Deviations sum to ~0 within an hour, so adding them to an hourly
forecast keeps its hourly mean. Days still at hourly resolution are ignored.

``QuarterHourModel`` wraps any hourly model: ``predict`` = hourly forecast repeated in the
4 quarters + learned shape. It takes the mixed-resolution OMIE history (hourly before
October 2025, 15-min after), which the hourly models aggregate to local hours.
"""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from aem.evaluation.metrics import hourly_mean_deviation
from aem.legacy.models.daily_profile import target_day
from aem.models.base import InsufficientHistoryError, Model

MADRID = "Europe/Madrid"


class IntrahourProfile:
    """Mean quarter deviation by (local hour, minute) over the last ``window_days`` days."""

    name = "intrahour_profile"

    def __init__(self, price_col: str = "price_es", window_days: int = 28,
                 min_days: int = 7) -> None:
        self.price_col = price_col
        self.window_days = window_days
        self.min_days = min_days

    def shape(self, history: pd.DataFrame, day) -> pd.Series:
        """Deviation indexed by (hour, minute), from 15-min days in [D - window, D - 1]."""
        local = history["delivery_start_utc"].dt.tz_convert(MADRID)
        local_day = local.dt.date
        qh_days = local_day[history["resolution_min"] == 15] if "resolution_min" in history \
            else local_day
        lo = day - timedelta(days=self.window_days)
        keep = local_day.isin(set(qh_days)) & (local_day >= lo) & (local_day < day)
        sub = history.loc[keep, ["delivery_start_utc", self.price_col]]
        if sub.empty or local_day[keep].nunique() < self.min_days:
            raise InsufficientHistoryError(f"Fewer than {self.min_days} 15-min days before {day}")
        dev = hourly_mean_deviation(sub, self.price_col)
        loc = sub["delivery_start_utc"].dt.tz_convert(MADRID)
        return dev.groupby([loc.dt.hour.to_numpy(), loc.dt.minute.to_numpy()]).mean()

    def predict_deviation(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex
                          ) -> np.ndarray:
        prof = self.shape(history, target_day(target_utc))
        loc = target_utc.tz_convert(MADRID)
        keys = pd.MultiIndex.from_arrays([loc.hour, loc.minute])
        return prof.reindex(keys).fillna(0.0).to_numpy()

    # Model interface: the forecast is the deviation itself (used to evaluate the shape).
    def fit(self, history: pd.DataFrame) -> IntrahourProfile:  # noqa: ARG002
        return self

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        return pd.Series(self.predict_deviation(history, target_utc), index=target_utc)


class QuarterHourModel:
    """Hourly model + intra-hour profile, for 15-minute targets."""

    def __init__(self, hourly: Model, shape: IntrahourProfile | None = None,
                 name: str | None = None) -> None:
        self.hourly = hourly
        self.shape = shape or IntrahourProfile(getattr(hourly, "price_col", "price_es"))
        self.name = name or f"{hourly.name}+profile"

    def fit(self, history: pd.DataFrame) -> QuarterHourModel:
        self.hourly.fit(history)
        return self

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        base = self.hourly.predict(history, target_utc).reindex(target_utc)
        # Flatten to the hourly mean first, so a base that already has a shape (e.g. a
        # 15-min naive) does not get it twice.
        base = base.groupby(target_utc.floor("h")).transform("mean")
        return base + self.shape.predict_deviation(history, target_utc)
