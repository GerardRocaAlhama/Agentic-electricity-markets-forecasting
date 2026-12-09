"""LEAR horario solo con precios (Lago et al., 2021), con ensemble de ventanas.

Para cada día D y cada ventana de calibrado ``w`` (por defecto 56, 84, 728 y 1456 días):

1. Muestras de entrenamiento: los días ``t`` en ``[D - w, D - 1]`` que tienen precios y
   los retardos ``t-1, t-2, t-3, t-7`` completos. Todos son anteriores a D, y el backtest
   ya ha filtrado el histórico al corte de las 12:00 de D-1.
2. Entradas (103): 24 precios de cada retardo y 7 dummies de día de la semana.
3. Transformación: ``asinh((x - mediana) / (MAD / 0,6745))``, con mediana y MAD de los
   precios objetivo **de la ventana de entrenamiento** (nunca del test).
4. 24 regresiones Lasso, una por hora local; λ por LARS + AIC (``LassoLarsIC``).
5. Se deshace la transformación y se promedian las ventanas (LEAR-ens).

El AIC necesita la varianza del ruido. Con ventanas largas se estima con MCO completo
(como sklearn); cuando ``n <= p + 1`` (ventanas de 56 y 84 días) se usa el residuo de una
regresión de la hora ``h`` sobre la misma hora de D-1 (2 parámetros, siempre
identificable). Todo en la escala transformada.

Si la ventana pide más días de los que hay (p. ej. 1456 días en 2022), se usa lo que haya;
una ventana con menos de ``min_train_days`` muestras no participa en la media.

Exogenous variant (``lear_load``)
---------------------------------
With ``load`` (an :class:`aem.features.exog.AsOfDailyMatrix` of the ENTSO-E load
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

from aem.features.daily_design import daily_design
from aem.features.exog import AsOfDailyMatrix
from aem.features.price_lags import (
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
    """Matriz X (retardos + dummies) e Y (24 horas) para cada día con retardos completos."""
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
    """Normalización mediana/MAD + asinh, ajustada con los datos de entrenamiento."""

    def __init__(self, values: np.ndarray) -> None:
        self.median = float(np.median(values))
        mad = float(np.median(np.abs(values - self.median))) / MAD_TO_STD
        self.scale = mad if mad > 1e-6 else max(float(np.std(values)), 1.0)

    def forward(self, x: np.ndarray) -> np.ndarray:
        return np.arcsinh((x - self.median) / self.scale)

    def inverse(self, z: np.ndarray) -> np.ndarray:
        return np.sinh(z) * self.scale + self.median


def _noise_variances(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Varianza del ruido de cada hora para el AIC (una sola descomposición para las 24).

    Con ``n > p + 1``: residuo de MCO con todas las entradas (lo que hace sklearn, pero sin
    repetir 24 veces la misma factorización). Con ``n <= p + 1``: residuo de
    ``y_h ~ a + b·y_h(D-1)``, que siempre es identificable.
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
    """LEAR-ens horario solo con precios. Predice cualquier resolución (repite la hora)."""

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
        # El ajuste depende del día objetivo (ventana hasta D-1): se hace en predict.
        return self

    def predict_hourly(self, history: pd.DataFrame, day: date) -> np.ndarray:
        """24 previsiones por hora local de ``day`` (media de las ventanas)."""
        mat = daily_matrix(history, self.price_col)
        mat = mat[mat.index < day]  # defensa extra: nada del propio día ni posterior
        if mat.empty:
            raise InsufficientHistoryError(f"Sin precios antes de {day}")
        if self.load is not None:
            return self._predict_hourly_exog(mat, day)
        mat.loc[day] = np.nan  # fila del día objetivo: solo para construir sus retardos
        days, x_all, y_all = _design(mat.sort_index(), self.lags)
        x_target = self._target_inputs(mat, day)
        if x_target is None:
            raise InsufficientHistoryError(f"Faltan retardos de precios para {day}")

        preds = []
        for w in self.windows:
            start = pd.Timestamp(day - timedelta(days=w))
            sel = (days >= start) & (days < pd.Timestamp(day))
            if sel.sum() < self.min_train_days:
                continue
            preds.append(self._fit_predict(x_all[sel], y_all[sel], x_target))
        if not preds:
            raise InsufficientHistoryError(f"Ninguna ventana con datos suficientes para {day}")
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
            raise InsufficientHistoryError(f"Ninguna ventana con datos suficientes para {day}")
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
