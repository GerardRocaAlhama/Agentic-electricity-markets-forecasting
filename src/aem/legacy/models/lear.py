"""Hourly price-only LEAR (Lago et al., 2021), with an ensemble of windows.

For each day D and each calibration window ``w`` (by default 56, 84, 728 and 1456 days):

1. Training samples: the days ``t`` in ``[D - w, D - 1]`` that have prices and complete
   lags ``t-1, t-2, t-3, t-7``. All of them are before D, and the backtest has already
   filtered the history to the 12:00 cutoff of D-1.
2. Inputs (103): 24 prices for each lag and 7 day-of-week dummies.
3. Transform: ``asinh((x - median) / (MAD / 0.6745))``, with the median and MAD of the
   target prices **of the training window** (never of the test).
4. 24 Lasso regressions, one per local hour; λ chosen by LARS + AIC (``LassoLarsIC``).
5. The transform is undone and the windows are averaged (LEAR-ens).

The AIC needs the noise variance. With long windows it is estimated with full OLS (as
sklearn does); when ``n <= p + 1`` (56 and 84-day windows) the residual of a regression
of hour ``h`` on the same hour of D-1 is used (2 parameters, always identifiable).
Everything is on the transformed scale.

If the window asks for more days than exist (e.g. 1456 days in 2022), whatever is
available is used; a window with fewer than ``min_train_days`` samples is left out of
the average.

Exogenous variant (``lear_load``)
---------------------------------
With ``load`` (an :class:`aem.legacy.features.exog.AsOfDailyMatrix` of the ENTSO-E load
forecast), 48 inputs are added: the load forecast for D and for D-1 (24 local hours each),
as in the epftoolbox LEAR. The matrix is filtered "as of" the cutoff of D, so only
forecasts published before 12:00 Madrid on D-1 are used. Load inputs get their own
median/MAD + asinh transform, fitted on the training window only.
"""

from __future__ import annotations

import warnings
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LassoLarsIC

from aem.legacy.features.daily_design import daily_design
from aem.legacy.features.exog import AsOfDailyMatrix
from aem.legacy.features.price_lags import (
    HOURS,
    MADRID,
    PRICE_LAGS,
    daily_matrix,
    lagged_inputs,
    to_target_slots,
    weekday_dummies,
)
from aem.models.base import InsufficientHistoryError

DEFAULT_WINDOWS = (56, 84, 728, 1456)
MAD_TO_STD = 0.6745


def _design(mat: pd.DataFrame, lags: tuple[int, ...]) -> tuple[pd.DatetimeIndex, np.ndarray,
                                                                np.ndarray]:
    """X matrix (lags + dummies) and Y (24 hours) for every day with complete lags."""
    days = pd.date_range(mat.index.min(), mat.index.max(), freq="D")
    full = mat.copy()
    full.index = pd.to_datetime(full.index)
    full = full.reindex(days)
    blocks = [full.shift(lag).to_numpy() for lag in lags]
    x_prices = np.hstack(blocks)
    dummies = np.zeros((len(days), 7))
    dummies[np.arange(len(days)), days.weekday] = 1.0
    y = full.to_numpy()
    ok = ~np.isnan(x_prices).any(axis=1) & ~np.isnan(y).any(axis=1)
    return days[ok], np.hstack([x_prices[ok], dummies[ok]]), y[ok]


class _Asinh:
    """Median/MAD normalisation + asinh, fitted on the training data."""

    def __init__(self, values: np.ndarray) -> None:
        self.median = float(np.median(values))
        mad = float(np.median(np.abs(values - self.median))) / MAD_TO_STD
        self.scale = mad if mad > 1e-6 else max(float(np.std(values)), 1.0)

    def forward(self, x: np.ndarray) -> np.ndarray:
        return np.arcsinh((x - self.median) / self.scale)

    def inverse(self, z: np.ndarray) -> np.ndarray:
        return np.sinh(z) * self.scale + self.median


def _noise_variances(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Noise variance of each hour for the AIC (a single decomposition for all 24).

    With ``n > p + 1``: OLS residual with all inputs (what sklearn does, but without
    repeating the same factorisation 24 times). With ``n <= p + 1``: residual of
    ``y_h ~ a + b·y_h(D-1)``, which is always identifiable.
    """
    n, p = x.shape
    if n > p + 1:
        a = np.column_stack([np.ones(n), x])
        coef, *_ = np.linalg.lstsq(a, y, rcond=None)
        resid = y - a @ coef
        var = (resid**2).sum(axis=0) / (n - p - 1)
    else:
        var = np.empty(y.shape[1])
        for h in range(y.shape[1]):
            a = np.column_stack([np.ones(n), x[:, h]])
            coef, *_ = np.linalg.lstsq(a, y[:, h], rcond=None)
            resid = y[:, h] - a @ coef
            var[h] = (resid**2).sum() / max(n - 2, 1)
    return np.maximum(var, 1e-6)


class LEAR:
    """Hourly price-only LEAR-ens. Predicts any resolution (repeats the hour)."""

    def __init__(
        self,
        windows: tuple[int, ...] = DEFAULT_WINDOWS,
        price_col: str = "price_es",
        lags: tuple[int, ...] = PRICE_LAGS,
        min_train_days: int = 28,
        name: str | None = None,
        load: AsOfDailyMatrix | None = None,
        load_shifts: tuple[int, ...] = (0, 1),
    ) -> None:
        self.windows = windows
        self.price_col = price_col
        self.lags = lags
        self.min_train_days = min_train_days
        self.load = load
        self.load_shifts = load_shifts
        self.name = name or ("lear_prices" if load is None else "lear_load")

    def fit(self, history: pd.DataFrame) -> LEAR:
        # Fitting depends on the target day (window up to D-1), so it happens in predict.
        return self

    def predict_hourly(self, history: pd.DataFrame, day: date) -> np.ndarray:
        """24 forecasts, one per local hour of ``day`` (average over the windows)."""
        mat = daily_matrix(history, self.price_col)
        mat = mat[mat.index < day]  # extra guard: nothing from the day itself or later
        if mat.empty:
            raise InsufficientHistoryError(f"No prices before {day}")
        if self.load is not None:
            return self._predict_hourly_exog(mat, day)
        mat.loc[day] = np.nan  # target-day row: only used to build its lags
        days, x_all, y_all = _design(mat.sort_index(), self.lags)
        x_target = self._target_inputs(mat, day)
        if x_target is None:
            raise InsufficientHistoryError(f"Missing price lags for {day}")

        preds = []
        for w in self.windows:
            start = pd.Timestamp(day - timedelta(days=w))
            sel = (days >= start) & (days < pd.Timestamp(day))
            if sel.sum() < self.min_train_days:
                continue
            preds.append(self._fit_predict(x_all[sel], y_all[sel], x_target))
        if not preds:
            raise InsufficientHistoryError(f"No window with enough data for {day}")
        return np.mean(preds, axis=0)

    def _predict_hourly_exog(self, mat: pd.DataFrame, day: date) -> np.ndarray:
        """Same ensemble of windows, with the load forecast (as of the cutoff) as input."""
        load = self.load.as_of(day)
        design = daily_design(mat, day, self.lags, {"load": (load, self.load_shifts)})
        if design.x_target is None:
            raise InsufficientHistoryError(f"Missing price lags or load forecast for {day}")
        n_price = 24 * len(self.lags)
        n_load = 24 * len(self.load_shifts)
        preds = []
        for w in self.windows:
            start = pd.Timestamp(day - timedelta(days=w))
            sel = (design.days >= start) & (design.days < pd.Timestamp(day))
            if sel.sum() < self.min_train_days:
                continue
            preds.append(self._fit_predict(design.x[sel], design.y[sel], design.x_target,
                                           n_load=n_load, n_price=n_price))
        if not preds:
            raise InsufficientHistoryError(f"No window with enough data for {day}")
        return np.mean(preds, axis=0)

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        (day,) = set(target_utc.tz_convert(MADRID).date)
        return to_target_slots(self.predict_hourly(history, day), target_utc)

    def _target_inputs(self, mat: pd.DataFrame, day: date) -> np.ndarray | None:
        prices = lagged_inputs(mat, day, self.lags)
        return None if prices is None else np.concatenate([prices, weekday_dummies(day)])

    def _fit_predict(self, x: np.ndarray, y: np.ndarray, x_target: np.ndarray,
                     n_load: int = 0, n_price: int | None = None) -> np.ndarray:
        """Fits the 24 hourly Lasso on one window. Columns: prices, [load], dummies."""
        n_price = 24 * len(self.lags) if n_price is None else n_price
        tf = _Asinh(y.ravel())
        xt = x.copy()
        xt[:, :n_price] = tf.forward(x[:, :n_price])
        yt = tf.forward(y)
        x_new = x_target.copy()
        x_new[:n_price] = tf.forward(x_target[:n_price])
        if n_load:
            lo = slice(n_price, n_price + n_load)
            tf_load = _Asinh(x[:, lo].ravel())  # training window only
            xt[:, lo] = tf_load.forward(x[:, lo])
            x_new[lo] = tf_load.forward(x_target[lo])
        noise = _noise_variances(xt, yt)
        out = np.empty(24)
        for h in HOURS:
            model = LassoLarsIC(criterion="aic", max_iter=2500, noise_variance=noise[h])
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ConvergenceWarning)
                model.fit(xt, yt[:, h])
            out[h] = model.predict(x_new.reshape(1, -1))[0]
        return tf.inverse(out)
