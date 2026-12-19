"""Native quarter-hour models: forecast the 96 clock slots of D from 15-minute data only.

All models share the design of :mod:`aem.features.qh_design` (price lags 96/192/672 in
quarter steps = same clock slot on D-1/D-2/D-7, D-1 stats, ESIOS D+1 demand/wind/solar
forecasts for D, weekday) and are trained only on delivery days from 2025-10-01 on.

- :class:`SlotRegression` fits one linear model per clock slot (96 models), the classic
  ARX layout of the EPF literature (Weron, 2014):

  * ``arx_qh``: OLS on raw prices (ARX), with or without ESIOS inputs.
  * ``bayes_arx_qh``: Bayesian linear regression (``sklearn.BayesianRidge``: Gaussian
    likelihood, zero-mean Gaussian prior on the coefficients whose precision is learned
    by evidence maximisation). It also returns a predictive distribution (q10/q90).
  * ``lear_qh``: LEAR-style Lasso (lambda by AIC) on asinh-transformed prices, with the
    24 hourly means of D-1 as extra inputs.

- :class:`PooledLGBM` (``lgbm_qh``): one LightGBM model for all slots (slot is a feature),
  L1 loss. Pooling multiplies the rows by 96, which is the main defence against the short
  history; it is refitted every 7 days.

``predict`` raises ``InsufficientHistoryError`` when D's inputs are missing (e.g. the
ESIOS forecast for D is not published yet), never a degraded forecast.
"""

from __future__ import annotations

import warnings
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning

from aem.features.qh_design import (
    QH_START,
    SLOTS,
    EsiosAsOf,
    build_design,
    feature_columns,
    local_slot,
    qh_price_matrix,
    read_esios,
    target_day,
)
from aem.models.base import InsufficientHistoryError

Z90 = 1.2815515655446004  # standard normal 90 % quantile


class _Asinh:
    """Median/MAD normalisation + asinh (Uniejewski et al., 2018), fitted on train prices."""

    def __init__(self, values: np.ndarray) -> None:
        values = values[np.isfinite(values)]
        self.median = float(np.median(values))
        mad = float(np.median(np.abs(values - self.median))) / 0.6744897501960817
        self.scale = mad if mad > 1e-6 else max(float(np.std(values)), 1.0)

    def forward(self, x: np.ndarray) -> np.ndarray:
        return np.arcsinh((x - self.median) / self.scale)

    def inverse(self, z: np.ndarray) -> np.ndarray:
        return np.sinh(z) * self.scale + self.median


class _QHBase:
    """Shared data preparation: as-of design, training rows and target rows of D."""

    name: str

    def __init__(self, price_col: str = "price_es", esios: EsiosAsOf | None = None,
                 use_exog: bool = True, d1_hourly: bool = False,
                 window_days: int | None = None, min_train_days: int = 28,
                 linear: bool = False) -> None:
        self.price_col = price_col
        self.esios = esios
        self.use_exog = use_exog
        self.d1_hourly = d1_hourly
        self.window_days = window_days
        self.min_train_days = min_train_days
        self.features = feature_columns(use_exog, d1_hourly, linear)

    def fit(self, history: pd.DataFrame) -> _QHBase:  # noqa: ARG002 - fitted in predict
        return self

    def _esios(self) -> EsiosAsOf:
        if self.esios is None:
            self.esios = EsiosAsOf(read_esios())
        return self.esios

    def _design(self, history: pd.DataFrame, day: date) -> tuple[pd.DataFrame, pd.DataFrame]:
        """(training rows, the 96 rows of D). Only as-of inputs reach either."""
        prices = qh_price_matrix(history, self.price_col)
        prices = prices[prices.index < day]  # belt and braces: the backtest already cuts D
        exog = self._esios().as_of(day) if self.use_exog else None
        first = QH_START + timedelta(days=7)
        if self.window_days is not None:
            first = max(first, day - timedelta(days=self.window_days))
        train_days = [d for d in prices.index if first <= d < day]
        design = build_design(prices, [*train_days, day], exog, self.d1_hourly).frame
        cols = self.features
        target = design[design["day"] == day]
        if target[cols].isna().any().any():
            missing = sorted(c for c in cols if target[c].isna().any())
            raise InsufficientHistoryError(f"Inputs for {day} not available as of gate: {missing}")
        train = design[design["day"] < day].dropna(subset=[*cols, "y"])
        n_days = train["day"].nunique()
        if n_days < self.min_train_days:
            raise InsufficientHistoryError(f"Only {n_days} 15-min training days before {day}")
        return train, target

    @staticmethod
    def _to_target(values: np.ndarray, target_utc: pd.DatetimeIndex) -> pd.Series:
        """96 slot values -> forecast on the real delivery starts (92/96/100 with DST)."""
        return pd.Series(np.asarray(values)[local_slot(target_utc)], index=target_utc)


class SlotRegression(_QHBase):
    """One linear regression per clock slot (96 models), refitted every day."""

    def __init__(self, kind: str = "ols", name: str | None = None, asinh: bool = False,
                 **kwargs) -> None:
        if kind not in {"ols", "bayes", "lasso"}:
            raise ValueError(f"Unknown kind {kind!r}")
        if kind == "lasso":
            # LassoLarsIC needs more days than inputs per slot to estimate the noise.
            kwargs.setdefault("min_train_days", 60)
        super().__init__(linear=True, **kwargs)
        self.kind = kind
        self.asinh = asinh
        self.name = name or f"{kind}_qh"

    def _estimator(self):
        from sklearn.linear_model import BayesianRidge, LassoLarsIC, LinearRegression

        if self.kind == "ols":
            return LinearRegression()
        if self.kind == "bayes":
            return BayesianRidge(compute_score=False)
        return LassoLarsIC(criterion="aic")

    def _fit_predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex
                     ) -> tuple[np.ndarray, np.ndarray | None]:
        day = target_day(target_utc)
        train, target = self._design(history, day)
        price_cols = [c for c in self.features if c.startswith("p_d")]
        tf = _Asinh(train["y"].to_numpy()) if self.asinh else None

        def transform(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
            x = frame[self.features].to_numpy(dtype=float).copy()
            y = frame["y"].to_numpy(dtype=float)
            if tf is not None:
                pi = [self.features.index(c) for c in price_cols]
                x[:, pi] = tf.forward(x[:, pi])
                y = tf.forward(y)
            return x, y

        x_tr, y_tr = transform(train)
        x_te, _ = transform(target)
        slots_tr = train["slot"].to_numpy()
        mean = np.empty(SLOTS)
        std = np.empty(SLOTS) if self.kind == "bayes" else None
        with warnings.catch_warnings():
            # LARS warns about near-degenerate paths with collinear lags; it still returns
            # the AIC-optimal fit (same behaviour as the epftoolbox LEAR).
            warnings.simplefilter("ignore", category=ConvergenceWarning)
            for s in range(SLOTS):
                mean[s], sd_s = self._fit_slot(x_tr[slots_tr == s], y_tr[slots_tr == s],
                                               x_te[s:s + 1])
                if std is not None:
                    std[s] = sd_s
        if tf is not None:
            mean = tf.inverse(mean)
        return mean, std

    def _fit_slot(self, x: np.ndarray, y: np.ndarray, xt: np.ndarray
                  ) -> tuple[float, float]:
        mu, sd = x.mean(axis=0), x.std(axis=0)
        keep = sd > 1e-9  # e.g. solar at night: constant inputs carry nothing
        mu, sd = mu[keep], sd[keep]
        est = self._estimator().fit((x[:, keep] - mu) / sd, y)
        xt = (xt[:, keep] - mu) / sd
        if self.kind == "bayes":
            pm, ps = est.predict(xt, return_std=True)
            return float(pm[0]), float(ps[0])
        return float(est.predict(xt)[0]), float("nan")

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        mean, _ = self._fit_predict(history, target_utc)
        return self._to_target(mean, target_utc)


class BayesianSlotARX(SlotRegression):
    """Per-slot Bayesian ARX with Gaussian predictive quantiles (q10, q50, q90)."""

    def __init__(self, name: str = "bayes_arx_qh", **kwargs) -> None:
        super().__init__(kind="bayes", name=name, **kwargs)

    def predict_quantiles(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex,
                          ) -> pd.DataFrame:
        mean, std = self._fit_predict(history, target_utc)
        out = {0.1: mean - Z90 * std, 0.5: mean, 0.9: mean + Z90 * std}
        return pd.DataFrame({q: self._to_target(v, target_utc) for q, v in out.items()})


class PooledLGBM(_QHBase):
    """One LightGBM for the 96 slots (slot as a feature), L1 loss, refitted every 7 days."""

    def __init__(self, name: str = "lgbm_qh", refit_every: int = 7, n_estimators: int = 600,
                 learning_rate: float = 0.03, num_leaves: int = 31,
                 min_child_samples: int = 100, seed: int = 0, n_jobs: int = 1,
                 **kwargs) -> None:
        super().__init__(**kwargs)
        self.name = name
        self.refit_every = refit_every
        self.params = dict(objective="l1", n_estimators=n_estimators,
                           learning_rate=learning_rate, num_leaves=num_leaves,
                           min_child_samples=min_child_samples, subsample=0.8,
                           subsample_freq=1, colsample_bytree=0.8, random_state=seed,
                           n_jobs=n_jobs, verbose=-1)
        self.features = [*self.features, "slot"]
        self._model = None
        self._fit_day: date | None = None

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        import lightgbm as lgb

        day = target_day(target_utc)
        train, target = self._design(history, day)
        stale = (self._fit_day is None or day <= self._fit_day
                 or (day - self._fit_day).days >= self.refit_every)
        if stale:
            self._model = lgb.LGBMRegressor(**self.params).fit(
                train[self.features], train["y"])
            self._fit_day = day
        pred = self._model.predict(target[self.features])
        return self._to_target(pred, target_utc)


def build(name: str, price_col: str = "price_es", esios: EsiosAsOf | None = None):
    """Native 15-min model by its stable name (see ``QH_MODELS``)."""
    kw = dict(price_col=price_col, esios=esios)
    factories = {
        "arx_qh": lambda: SlotRegression("ols", name="arx_qh", **kw),
        "arx_prices_qh": lambda: SlotRegression("ols", name="arx_prices_qh", use_exog=False,
                                                **kw),
        "bayes_arx_qh": lambda: BayesianSlotARX(**kw),
        "lear_qh": lambda: SlotRegression("lasso", name="lear_qh", asinh=True,
                                          d1_hourly=True, **kw),
        "lgbm_qh": lambda: PooledLGBM(**kw),
    }
    try:
        return factories[name]()
    except KeyError:
        raise KeyError(f"Unknown model {name!r}; known: {sorted(factories)}") from None


#: Stable names (they become file names in ``results/`` and the live forecasts).
QH_MODELS = ("arx_prices_qh", "arx_qh", "bayes_arx_qh", "lear_qh", "lgbm_qh")
