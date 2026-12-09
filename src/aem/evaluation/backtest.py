"""Backtest walk-forward día a día con corte de información a las 12:00 de Madrid de D-1.

Para cada día de entrega D (fecha local de Madrid):

1. Se construye el histórico "a fecha de": solo filas con ``published_at_utc`` anterior al
   cierre de la subasta de D (``aem.data.availability.available_as_of``).
2. Se ajusta el modelo con ese histórico (recalibrado diario) y se predicen los periodos
   de D.
3. Se guarda la previsión con ``published_at_utc`` = cierre de D (la hora simulada a la que
   se habría emitido) y el precio real de D, que el modelo nunca ve.

Los precios OMIE no traen hora de publicación. Se usa una cota conservadora: los precios
del día D se publican a las **13:00 de Madrid de D-1** (el cierre es a las 12:00 y OMIE
publica hacia las 12:45-13:00; ver ``docs/decisions.md``). Con esa regla, para predecir D
el último día de precios disponible es D-1, publicado el día D-2.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

import pandas as pd

from aem.data.availability import available_as_of, cutoff_utc, local_time_on_day_before
from aem.models.base import InsufficientHistoryError, Model

#: Hora local (Madrid) de D-1 a la que se consideran publicados los precios de D.
PRICE_PUBLICATION_LOCAL_HOUR = 13


def quantile_column(q: float) -> str:
    """Column name of a quantile forecast in the backtest output (0.1 -> ``q10``)."""
    return f"q{round(q * 100):02d}"


class LeakageError(RuntimeError):
    """El histórico entregado a un modelo contiene información posterior al corte."""


def with_price_publication(prices: pd.DataFrame) -> pd.DataFrame:
    """Añade ``published_at_utc`` a los precios: 13:00 de Madrid del día anterior a la entrega."""
    out = prices.copy()
    pub = {
        d: local_time_on_day_before(d, PRICE_PUBLICATION_LOCAL_HOUR)
        for d in out["delivery_date"].unique()
    }
    out["published_at_utc"] = out["delivery_date"].map(pub)
    out["published_at_utc"] = pd.to_datetime(out["published_at_utc"], utc=True)
    return out


def add_local_delivery_date(prices: pd.DataFrame) -> pd.DataFrame:
    """Añade ``delivery_date`` (fecha local de Madrid) si falta (p. ej. en la tabla horaria)."""
    if "delivery_date" in prices.columns:
        return prices
    out = prices.copy()
    out["delivery_date"] = out["delivery_start_utc"].dt.tz_convert("Europe/Madrid").dt.date
    return out


def check_no_leakage(history: pd.DataFrame, delivery_day: date) -> None:
    """Falla si el histórico tiene algo publicado tras el corte o algún periodo de D o posterior."""
    cut = cutoff_utc(delivery_day)
    if len(history) and history["published_at_utc"].max() >= cut:
        raise LeakageError(f"Histórico de {delivery_day} con datos publicados tras {cut}")
    if len(history) and (history["delivery_date"] >= delivery_day).any():
        raise LeakageError(f"Histórico de {delivery_day} con periodos del propio día o posteriores")


def run_backtest(
    prices: pd.DataFrame,
    models: Iterable[Model],
    start: date,
    end: date,
    price_col: str = "price_es",
) -> pd.DataFrame:
    """Previsiones día a día entre ``start`` y ``end`` (ambos incluidos, fechas locales).

    ``prices`` debe tener ``delivery_start_utc``, ``delivery_date`` y ``price_col``; si no
    trae ``published_at_utc`` se añade con la regla de publicación de OMIE. Los días sin
    precios reales (o en los que el modelo no puede predecir por falta de referencia) se
    saltan y se registran con ``forecast`` NaN para no ocultarlos.

    Models with ``predict_quantiles`` (probabilistic) are called once; their median is the
    ``forecast`` and the other quantiles go to extra columns (``q10``, ``q90``...).
    """
    models = list(models)
    if "published_at_utc" not in prices.columns:
        prices = with_price_publication(prices)
    prices = prices.sort_values("delivery_start_utc").reset_index(drop=True)
    by_day = {d: g for d, g in prices.groupby("delivery_date", sort=True)}

    frames = []
    day = start
    while day <= end:
        target = by_day.get(day)
        if target is not None:
            history = available_as_of(prices, day)
            check_no_leakage(history, day)
            target_utc = pd.DatetimeIndex(target["delivery_start_utc"])
            for model in models:
                quantiles = None
                try:
                    model.fit(history)
                    if hasattr(model, "predict_quantiles"):
                        quantiles = model.predict_quantiles(history, target_utc)
                        fc = quantiles[0.5]
                    else:
                        fc = model.predict(history, target_utc)
                except InsufficientHistoryError:
                    fc = pd.Series(float("nan"), index=target_utc)
                frame = pd.DataFrame(
                    {
                        "delivery_start_utc": target_utc,
                        "delivery_date": day,
                        "model": model.name,
                        "forecast": fc.reindex(target_utc).to_numpy(),
                        "actual": target[price_col].to_numpy(),
                        "published_at_utc": cutoff_utc(day),
                    }
                )
                if quantiles is not None:
                    for q in quantiles.columns:
                        if q != 0.5:
                            frame[quantile_column(q)] = quantiles[q].reindex(target_utc).to_numpy()
                frames.append(frame)
        day += timedelta(days=1)
    if not frames:
        return pd.DataFrame(
            columns=["delivery_start_utc", "delivery_date", "model", "forecast", "actual",
                     "published_at_utc"]
        )
    return pd.concat(frames, ignore_index=True)
