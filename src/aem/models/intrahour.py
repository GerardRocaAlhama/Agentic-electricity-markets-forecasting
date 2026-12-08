"""Forma intrahoraria: nivel horario (LEAR) + desviación de cada cuarto respecto a su hora.

Modelos
-------
- ``LevelFlat``: repite la previsión horaria en los 4 cuartos (lo que hacía LEAR solo).
- ``LevelProfile28``: nivel + media de la desviación de la misma franja en los últimos 28
  días, recentrada para que sume 0 en cada hora.
- ``IntrahourShape``: nivel + forma predicha por 4 Lasso (uno por cuarto de la hora) con
  ``dev_d1, dev_d7, dev_mean7, dev_mean28`` y la pendiente del nivel horario. Se reentrena
  cada día con todos los días a 15 min anteriores a D. La forma se recentra en cada hora,
  así que la media horaria es exactamente la de LEAR.

El nivel horario son previsiones ya emitidas (p. ej. ``results/lear_prices``) con
``published_at_utc``. Para el día D solo se usa la previsión de D, emitida al corte de D
(``published_at_utc <= cutoff_utc(D)``; es nuestra propia previsión, hecha con datos
anteriores al corte), y para entrenar, las previsiones de días anteriores.
"""

from __future__ import annotations

import warnings
from datetime import date

import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LassoLarsIC

from aem.data.availability import cutoff_utc
from aem.features.intrahour import (
    DEV_FEATURES,
    deviation_features,
    features_for_day,
    quarter_deviations,
)
from aem.models.base import InsufficientHistoryError

MADRID = "Europe/Madrid"
FEATURES = (*DEV_FEATURES, "slope")


def _target_day(target_utc: pd.DatetimeIndex) -> date:
    (day,) = set(target_utc.tz_convert(MADRID).date)
    return day


def _recenter(values: pd.Series) -> pd.Series:
    """Resta a cada cuarto la media de su hora UTC: la forma suma 0 en cada hora."""
    hour = values.index.floor("h")
    return values - values.groupby(hour).transform("mean")


class _LevelSource:
    """Previsiones horarias de nivel, consultadas solo si se emitieron a tiempo."""

    def __init__(self, level_forecasts: pd.DataFrame, level_model: str) -> None:
        lf = level_forecasts[level_forecasts["model"] == level_model]
        if lf.empty:
            raise ValueError(f"No hay previsiones del modelo de nivel {level_model!r}")
        self._by_day = {
            d: g.set_index("delivery_start_utc").sort_index()
            for d, g in lf.groupby("delivery_date")
        }

    def for_day(self, day: date) -> pd.Series:
        g = self._by_day.get(day)
        if g is None:
            raise InsufficientHistoryError(f"Sin previsión de nivel para {day}")
        if (g["published_at_utc"] > cutoff_utc(day)).any():
            raise InsufficientHistoryError(f"Previsión de nivel de {day} emitida tras el corte")
        return g["forecast"]

    def days(self) -> set[date]:
        return set(self._by_day)


def _flat(level: pd.Series, target_utc: pd.DatetimeIndex) -> pd.Series:
    return pd.Series(level.reindex(target_utc.floor("h")).to_numpy(), index=target_utc)


class LevelFlat:
    """Nivel horario repetido en los 4 cuartos."""

    def __init__(self, level_forecasts: pd.DataFrame, level_model: str = "lear_prices",
                 name: str = "lear_flat") -> None:
        self.level = _LevelSource(level_forecasts, level_model)
        self.name = name

    def fit(self, history: pd.DataFrame) -> LevelFlat:
        return self

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        return _flat(self.level.for_day(_target_day(target_utc)), target_utc)


class LevelProfile28(LevelFlat):
    """Nivel + perfil medio de los últimos 28 días (recentrado por hora)."""

    def __init__(self, level_forecasts: pd.DataFrame, level_model: str = "lear_prices",
                 price_col: str = "price_es", name: str = "lear_profile28") -> None:
        super().__init__(level_forecasts, level_model, name)
        self.price_col = price_col

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        day = _target_day(target_utc)
        level = self.level.for_day(day)
        hist = history[history["delivery_date"] < day]
        feats = deviation_features(quarter_deviations(hist, self.price_col))
        x = features_for_day(feats, day, target_utc, level)
        return _flat(level, target_utc) + _recenter(x["dev_mean28"])


class IntrahourShape(LevelFlat):
    """Nivel + forma de 4 Lasso (uno por cuarto), reentrenados cada día."""

    def __init__(self, level_forecasts: pd.DataFrame, level_model: str = "lear_prices",
                 price_col: str = "price_es", min_train_days: int = 28,
                 name: str = "lear_shape") -> None:
        super().__init__(level_forecasts, level_model, name)
        self.price_col = price_col
        self.min_train_days = min_train_days

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        day = _target_day(target_utc)
        level = self.level.for_day(day)
        hist = history[history["delivery_date"] < day]  # defensa extra frente a fugas
        dev = quarter_deviations(hist, self.price_col)
        feats = deviation_features(dev)
        train = self._training_set(hist, dev, feats)
        if train["day"].nunique() < self.min_train_days:
            raise InsufficientHistoryError(f"Menos de {self.min_train_days} días a 15 min")
        x_new = features_for_day(feats, day, target_utc, level)
        shape = pd.Series(0.0, index=target_utc)
        for pos in range(4):
            tr = train[train["position"] == pos]
            model = LassoLarsIC(criterion="aic")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ConvergenceWarning)
                model.fit(tr[list(FEATURES)].to_numpy(), tr["dev"].to_numpy())
            mask = x_new["position"].to_numpy() == pos
            if mask.any():
                shape[mask] = model.predict(x_new.loc[mask, list(FEATURES)].to_numpy())
        return _flat(level, target_utc) + _recenter(shape)

    def _training_set(self, hist: pd.DataFrame, dev: pd.DataFrame,
                      feats: dict[str, pd.DataFrame]) -> pd.DataFrame:
        """Filas (día, cuarto) de días a 15 min anteriores a D con previsión de nivel."""
        rows = []
        level_days = self.level.days()
        by_day = {d: g for d, g in hist.groupby("delivery_date")}
        for t in dev.index:
            if t not in level_days:
                continue
            ts = pd.DatetimeIndex(by_day[t]["delivery_start_utc"]).sort_values()
            if len(ts) < 92:
                continue
            x = features_for_day(feats, t, ts, self.level.for_day(t))
            hour = ts.floor("h")
            prices = by_day[t].set_index("delivery_start_utc")[self.price_col].reindex(ts)
            x["dev"] = (prices - prices.groupby(hour).transform("mean")).to_numpy()
            x["day"] = t
            rows.append(x)
        if not rows:
            return pd.DataFrame(columns=[*FEATURES, "position", "dev", "day"])
        return pd.concat(rows, ignore_index=True)
