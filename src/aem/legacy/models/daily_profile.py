"""Shared skeleton for models that predict the 24 local hours of D from a daily design.

Subclasses (:mod:`aem.legacy.models.gbm`, :mod:`aem.legacy.models.mlp`) only implement
``_train`` and ``_infer``. This class handles:

- the price matrix (local day x 24 h) built from the as-of history the backtest passes,
  with a defensive drop of D and later;
- the exogenous load forecast, filtered as of the cutoff of D;
- the rolling training window (last ``window_days`` days before the refit day);
- the refit cadence: the model is retrained when ``refit_every`` days have passed since
  the last fit (``refit_every=1`` = daily recalibration). Between refits the stored model
  is reused, but the **inputs** of each day are always rebuilt from that day's as-of
  history. A model trained on day ``D0`` only saw data published before the cutoff of
  ``D0``, which is older than the cutoff of any later day, so reuse cannot leak.

``predict`` returns the point forecast (the median when the model is probabilistic) on
the real periods of D (23/24/25 hours or 92/96/100 quarters, each quarter repeating its
hour). Probabilistic subclasses expose ``predict_quantiles`` (see ``_quantile_frame``).
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from aem.legacy.features.daily_design import DailyDesign, daily_design
from aem.legacy.features.exog import AsOfDailyMatrix
from aem.legacy.features.price_lags import MADRID, PRICE_LAGS, daily_matrix
from aem.models.base import InsufficientHistoryError


def target_day(target_utc: pd.DatetimeIndex) -> date:
    days = set(target_utc.tz_convert(MADRID).date)
    if len(days) != 1:
        raise ValueError(f"target_utc must cover one local day, covers {sorted(days)}")
    return days.pop()


def slots(hourly: np.ndarray, target_utc: pd.DatetimeIndex) -> np.ndarray:
    """Index rows of a (24, ...) array by the local hour of each target period."""
    return np.asarray(hourly)[target_utc.tz_convert(MADRID).hour]


class DailyProfileModel:
    """Base class; see module docstring. Not usable on its own."""

    name = "daily_profile"
    quantiles: tuple[float, ...] = ()

    def __init__(
        self,
        price_col: str = "price_es",
        load: AsOfDailyMatrix | None = None,
        lags: tuple[int, ...] = PRICE_LAGS,
        load_shifts: tuple[int, ...] = (0, 1),
        window_days: int = 728,
        refit_every: int = 7,
        min_train_days: int = 112,
    ) -> None:
        self.price_col = price_col
        self.load = load
        self.lags = lags
        self.load_shifts = load_shifts
        self.window_days = window_days
        self.refit_every = refit_every
        self.min_train_days = min_train_days
        self._fitted_on: date | None = None

    # ------------------------------------------------------------------ hooks
    def _train(self, x: np.ndarray, y: np.ndarray, design: DailyDesign) -> None:
        raise NotImplementedError

    def _infer(self, x_target: np.ndarray, design: DailyDesign) -> np.ndarray:
        """(24,) point forecast or (24, n_quantiles) array."""
        raise NotImplementedError

    # ------------------------------------------------------------------ API
    def fit(self, history: pd.DataFrame) -> DailyProfileModel:  # noqa: ARG002
        # Training depends on the target day (window up to D-1): done lazily in predict.
        return self

    def _design(self, history: pd.DataFrame, day: date) -> DailyDesign:
        mat = daily_matrix(history, self.price_col)
        mat = mat[mat.index < day]  # defensive: never the target day or later
        if mat.empty:
            raise InsufficientHistoryError(f"No prices before {day}")
        exog = {}
        if self.load is not None:
            exog["load"] = (self.load.as_of(day), self.load_shifts)
        return daily_design(mat, day, self.lags, exog)

    def predict_hourly(self, history: pd.DataFrame, day: date) -> np.ndarray:
        design = self._design(history, day)
        if design.x_target is None:
            raise InsufficientHistoryError(f"Missing inputs (price lags or load) for {day}")
        due = (
            self._fitted_on is None
            or day < self._fitted_on
            or (day - self._fitted_on).days >= self.refit_every
        )
        if due:
            start = pd.Timestamp(day) - pd.Timedelta(days=self.window_days)
            sel = (design.days >= start) & (design.days < pd.Timestamp(day))
            if sel.sum() < self.min_train_days:
                raise InsufficientHistoryError(f"Only {sel.sum()} training days before {day}")
            self._train(design.x[sel], design.y[sel], design)
            self._fitted_on = day
        return self._infer(design.x_target, design)

    def _quantile_frame(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex
                        ) -> pd.DataFrame:
        """All quantiles on the target periods (for probabilistic subclasses)."""
        out = self.predict_hourly(history, target_day(target_utc))
        if out.ndim == 1:
            raise TypeError(f"{self.name} is not probabilistic")
        return pd.DataFrame(slots(out, target_utc), index=target_utc,
                            columns=list(self.quantiles))

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        out = self.predict_hourly(history, target_day(target_utc))
        if out.ndim == 2:
            out = out[:, self.quantiles.index(0.5)]
        return pd.Series(slots(out, target_utc), index=target_utc, name=self.price_col)
