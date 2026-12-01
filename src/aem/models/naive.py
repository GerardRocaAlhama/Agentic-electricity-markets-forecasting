"""Modelos ingenuos: repetir el precio de un día anterior a la misma hora de Madrid.

Son la referencia de todo el proyecto: el rMAE de cualquier modelo se calcula frente al
ingenuo de "día similar" (Lago et al., 2021), que usa D-7 para lunes, sábado y domingo
y D-1 para martes a viernes.

Emparejamiento de periodos
--------------------------
Se empareja por **hora de reloj de Madrid** (no por desplazamiento fijo en UTC), para que
el 08:15 de un lunes se prediga con el 08:15 del lunes anterior aunque haya cambio de hora
entre medias.

- Día de referencia de 23 h (falta 02:00-02:59): el hueco toma el último periodo anterior.
- Día de referencia de 25 h (01:00-02:00 o 02:00-03:00 repetida): se usa la primera
  aparición de la hora repetida.
- Día objetivo de 25 h: las dos apariciones de la hora repetida reciben el mismo valor.
- Referencia horaria y objetivo cuartohorario (antes del 01/10/2025): cada cuarto toma el
  precio de su hora.

Los modelos reciben solo el histórico ya filtrado por el backtest (lo publicado antes del
corte) y los instantes de entrega del día objetivo; nunca ven precios del día D.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from aem.models.base import InsufficientHistoryError

MADRID = "Europe/Madrid"

#: lunes=0 ... domingo=6. Días que usan D-7 en el ingenuo de día similar.
WEEKLY_LAG_WEEKDAYS = frozenset({0, 5, 6})


def similar_day_lag(delivery_day: date) -> int:
    """Retardo en días del ingenuo de día similar: 7 para lun/sáb/dom, 1 para el resto."""
    return 7 if delivery_day.weekday() in WEEKLY_LAG_WEEKDAYS else 1


def _minutes_of_day(ts: pd.DatetimeIndex) -> pd.Index:
    """Minutos desde la medianoche local (Madrid) de cada instante UTC."""
    local = ts.tz_convert(MADRID)
    return pd.Index(local.hour * 60 + local.minute)


def _local_dates(ts: pd.DatetimeIndex) -> pd.Index:
    return pd.Index(ts.tz_convert(MADRID).date)


def _check_complete_day(starts: pd.DatetimeIndex, day: date) -> None:
    """Falla si el día de referencia tiene menos periodos de los que le tocan.

    El número esperado sale de la duración real del día local (23/24/25 h) y de la
    resolución del propio día, así que el hueco del cambio de hora no cuenta como falta.
    Evita que ``ffill``/``bfill`` tapen en silencio un fichero parcial.
    """
    if len(starts) < 2:
        raise InsufficientHistoryError(f"Día de referencia {day} con {len(starts)} periodos")
    step = starts.sort_values().to_series().diff().min()
    begin = pd.Timestamp(day, tz=MADRID)
    end = pd.Timestamp(day + timedelta(days=1), tz=MADRID)
    expected = int((end - begin) / step)
    if starts.nunique() < expected:
        raise InsufficientHistoryError(
            f"Día de referencia {day} incompleto: {starts.nunique()} de {expected} periodos"
        )


def lagged_same_clock_time(
    history: pd.DataFrame,
    target_utc: pd.DatetimeIndex,
    lag_days: int,
    price_col: str = "price_es",
) -> pd.Series:
    """Precio del día ``D - lag_days`` a la misma hora de reloj de Madrid.

    ``target_utc`` son los inicios de entrega (UTC) de un único día local D. Devuelve una
    serie indexada por ``target_utc``. Lanza ``InsufficientHistoryError`` si el día de
    referencia no está en ``history`` (nunca rellena con datos de otro día).
    """
    if len(target_utc) == 0:
        return pd.Series(dtype=float, index=target_utc, name=price_col)
    days = set(_local_dates(target_utc))
    if len(days) != 1:
        raise ValueError(f"target_utc debe cubrir un único día local, cubre {sorted(days)}")
    (day,) = days
    ref_day = day - timedelta(days=lag_days)

    if "delivery_date" in history.columns:
        ref = history.loc[history["delivery_date"] == ref_day]
    else:
        ref = history.loc[_local_dates(pd.DatetimeIndex(history["delivery_start_utc"])) == ref_day]
    if ref.empty:
        raise InsufficientHistoryError(f"No hay precios del día de referencia {ref_day}")

    ref_starts = pd.DatetimeIndex(ref["delivery_start_utc"])
    _check_complete_day(ref_starts, ref_day)
    by_minute = (
        pd.Series(ref[price_col].to_numpy(), index=_minutes_of_day(ref_starts))
        .sort_index(kind="stable")
    )
    # Hora repetida de un día de 25 h: nos quedamos con la primera aparición.
    by_minute = by_minute[~by_minute.index.duplicated(keep="first")]

    wanted = _minutes_of_day(target_utc)
    # ffill: hueco del día de 23 h y cuartos con referencia horaria toman el periodo
    # anterior; bfill solo cubre el caso límite de un primer periodo sin anterior. Un día
    # de referencia incompleto ya se ha rechazado en ``_check_complete_day``.
    # ``wanted`` tiene minutos repetidos si D es de 25 h: se rellena sobre los únicos.
    filled = by_minute.reindex(by_minute.index.union(wanted.unique())).ffill().bfill()
    values = filled.loc[wanted].to_numpy()
    return pd.Series(values, index=target_utc, name=price_col)


class NaiveLag:
    """Ingenuo con retardo fijo de ``lag_days`` días (D-1 o D-7)."""

    def __init__(self, lag_days: int, price_col: str = "price_es") -> None:
        self.lag_days = lag_days
        self.price_col = price_col
        self.name = f"naive_d{lag_days}"

    def fit(self, history: pd.DataFrame) -> NaiveLag:  # noqa: ARG002 - nada que ajustar
        return self

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        return lagged_same_clock_time(history, target_utc, self.lag_days, self.price_col)


class NaiveSimilarDay:
    """Ingenuo de día similar: D-7 para lunes, sábado y domingo; D-1 el resto."""

    name = "naive_similar_day"

    def __init__(self, price_col: str = "price_es") -> None:
        self.price_col = price_col

    def fit(self, history: pd.DataFrame) -> NaiveSimilarDay:  # noqa: ARG002
        return self

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        (day,) = set(_local_dates(target_utc))
        return lagged_same_clock_time(history, target_utc, similar_day_lag(day), self.price_col)


def default_naive_models(price_col: str = "price_es") -> list:
    """Los tres ingenuos del proyecto, el de día similar primero (es la referencia)."""
    return [NaiveSimilarDay(price_col), NaiveLag(1, price_col), NaiveLag(7, price_col)]
