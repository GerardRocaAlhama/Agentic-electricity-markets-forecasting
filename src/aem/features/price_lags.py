"""Matriz diaria de precios (día local × 24 horas) y retardos para LEAR.

LEAR trabaja con días de 24 horas. Los días de cambio de hora se normalizan **usando solo
datos del propio día**, así que no se cuela información de otro día:

- Día de 23 h (falta la hora local 02): se rellena con la media de las horas 01 y 03.
- Día de 25 h (la hora local 02 aparece dos veces): se usa la media de las dos.
- Datos a 15 min: cada hora local es la media de sus cuartos.

``to_target_slots`` hace el camino inverso: reparte las 24 previsiones horarias en los
periodos reales del día objetivo (92/96/100 cuartos o 23/24/25 horas).
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

MADRID = "Europe/Madrid"
HOURS = list(range(24))
#: Retardos en días que usa LEAR (Lago et al., 2021).
PRICE_LAGS = (1, 2, 3, 7)


def daily_matrix(history: pd.DataFrame, price_col: str = "price_es") -> pd.DataFrame:
    """Precios por día local (filas, ``date``) y hora local 0-23 (columnas).

    Los días incompletos (alguna hora sin dato tras normalizar el cambio de hora) se
    descartan: mejor perder una muestra de entrenamiento que inventar precios.
    """
    if history.empty:
        return pd.DataFrame(columns=HOURS, dtype=float)
    local = history["delivery_start_utc"].dt.tz_convert(MADRID)
    frame = pd.DataFrame(
        {"day": local.dt.date.to_numpy(), "hour": local.dt.hour.to_numpy(),
         "price": history[price_col].to_numpy(dtype=float)}
    )
    # media por hora local: cubre cuartos y la hora repetida del día de 25 h
    mat = frame.pivot_table(index="day", columns="hour", values="price", aggfunc="mean")
    mat = mat.reindex(columns=HOURS)
    # hueco del día de 23 h: media de las horas vecinas del mismo día
    gap = mat[2].isna() & mat[1].notna() & mat[3].notna()
    mat.loc[gap, 2] = (mat.loc[gap, 1] + mat.loc[gap, 3]) / 2
    mat = mat.dropna()
    mat.index = pd.Index(mat.index, name="day")
    mat.columns = pd.Index(HOURS, name="hour")
    return mat.sort_index()


def lagged_inputs(
    mat: pd.DataFrame, day: date, lags: tuple[int, ...] = PRICE_LAGS
) -> np.ndarray | None:
    """Vector de entradas de precios para predecir ``day``: 24 horas de cada retardo.

    Devuelve ``None`` si falta algún día retardado. Solo lee filas ``day - lag`` con
    ``lag >= 1``: nunca el propio día.
    """
    if min(lags) < 1:
        raise ValueError("Los retardos deben ser >= 1 día")
    rows = []
    for lag in lags:
        key = day - timedelta(days=lag)
        if key not in mat.index or mat.loc[key].isna().any():
            return None
        rows.append(mat.loc[key].to_numpy(dtype=float))
    return np.concatenate(rows)


def weekday_dummies(day: date) -> np.ndarray:
    """7 variables 0/1 del día de la semana (lunes = 0)."""
    out = np.zeros(7)
    out[day.weekday()] = 1.0
    return out


def to_target_slots(hourly_forecast: np.ndarray, target_utc: pd.DatetimeIndex) -> pd.Series:
    """Reparte 24 previsiones por hora local en los periodos reales del día objetivo."""
    hours = target_utc.tz_convert(MADRID).hour
    return pd.Series(np.asarray(hourly_forecast, dtype=float)[hours], index=target_utc)
