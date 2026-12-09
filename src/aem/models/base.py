"""Common model interface and the errors the backtest knows how to handle."""

from __future__ import annotations

from typing import Protocol

import pandas as pd


class InsufficientHistoryError(Exception):
    """History available at the cutoff is not enough to forecast the day (e.g. no D-7).

    The backtest records those days with a NaN forecast instead of aborting. Any other
    model error is propagated, so bugs are not hidden.
    """


class Model(Protocol):
    name: str

    def fit(self, history: pd.DataFrame) -> Model: ...

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series: ...
