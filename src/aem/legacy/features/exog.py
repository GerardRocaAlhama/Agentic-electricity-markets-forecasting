"""Exogenous inputs, always read "as of" the auction cutoff of the target day.

Only one exogenous series is used for now: the **ENTSO-E day-ahead load forecast for
Spain** (``data/processed/entsoe_load_forecast/``). Its ``published_at_utc`` is the legal
deadline of Reg. (EU) 543/2013 Art. 6.1.b (10:00 Madrid on D-1), which is before the
12:00 gate closure, so the forecast **for D itself** may be used to predict D. Wind and
solar forecasts are published at 18:00 on D-1 and are therefore *not* usable (see
``docs/decisions.md``).

The as-of rule is applied per delivery day: a day enters the matrix only if **every** row
of that day was published strictly before the cutoff. This is stricter than filtering row
by row and never leaves a half-published day in the inputs.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from aem.data.availability import cutoff_utc
from aem.legacy.features.price_lags import daily_matrix

MADRID = "Europe/Madrid"
DEFAULT_LOAD_DIR = Path("data/processed/entsoe_load_forecast")


class AsOfDailyMatrix:
    """Day x 24 local-hour matrix of an exogenous forecast, filtered by publication time.

    The full matrix and the latest publication time of each delivery day are computed
    once; ``as_of(day)`` then only keeps the days fully published before the cutoff of
    ``day``. This makes the daily backtest cheap without weakening the rule.
    """

    def __init__(self, frame: pd.DataFrame, value_col: str) -> None:
        if "published_at_utc" not in frame.columns:
            raise KeyError("Exogenous frame without published_at_utc: cannot rule out leakage")
        self.value_col = value_col
        local_day = frame["delivery_start_utc"].dt.tz_convert(MADRID).dt.date
        self._published = (
            pd.to_datetime(frame["published_at_utc"], utc=True).groupby(local_day.to_numpy()).max()
        )
        self._matrix = daily_matrix(frame, value_col)

    def as_of(self, day: date) -> pd.DataFrame:
        """Rows (delivery days) whose whole forecast was published before ``cutoff_utc(day)``."""
        cut = cutoff_utc(day)
        ok_days = self._published.index[self._published < cut]
        return self._matrix.loc[self._matrix.index.isin(ok_days)]


def load_forecast_frame(directory: Path = DEFAULT_LOAD_DIR, zone: str = "ES") -> pd.DataFrame:
    """Reads the processed ENTSO-E load forecast (one parquet per month)."""
    files = sorted(Path(directory).glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No load forecast parquets in {directory}")
    frame = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    if "zone" in frame.columns:
        frame = frame[frame["zone"] == zone]
    return frame[["delivery_start_utc", "load_mw", "published_at_utc"]].reset_index(drop=True)


def load_forecast_matrix(directory: Path = DEFAULT_LOAD_DIR) -> AsOfDailyMatrix:
    """Convenience: the ES load forecast as an :class:`AsOfDailyMatrix`."""
    return AsOfDailyMatrix(load_forecast_frame(directory), "load_mw")
