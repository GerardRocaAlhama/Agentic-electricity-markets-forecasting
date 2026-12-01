"""Interfaz común de los modelos y errores que el backtest sabe tratar."""

from __future__ import annotations

from typing import Protocol

import pandas as pd


class InsufficientHistoryError(Exception):
    """El histórico disponible al corte no basta para predecir el día (p. ej. falta D-7).

    El backtest registra esos días con previsión NaN en lugar de abortar. Cualquier otro
    error del modelo se propaga, para no esconder bugs.
    """


class Model(Protocol):
    name: str

    def fit(self, history: pd.DataFrame) -> Model: ...

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series: ...
