"""Reglas de disponibilidad: qué información existía antes del cierre de la subasta.

Para predecir el día de entrega D (hora de Madrid) solo vale lo publicado antes de las
12:00 hora local de Madrid de D-1 (cierre del mercado diario SDAC/OMIE). En invierno es
11:00 UTC y en verano 10:00 UTC; usamos la hora local, que en verano es más estricta que
"12:00 CET" fijo.

Cada fuente guarda ``published_at_utc`` por fila (la hora real de publicación o una cota
superior documentada en ``docs/decisions.md``). Este módulo solo compara contra el corte.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

MADRID = ZoneInfo("Europe/Madrid")
GATE_CLOSURE_LOCAL = time(12, 0)


def cutoff_utc(delivery_day: date) -> pd.Timestamp:
    """Cierre de la subasta del día ``delivery_day``: 12:00 de Madrid de D-1, en UTC."""
    d1 = delivery_day - timedelta(days=1)
    local = datetime.combine(d1, GATE_CLOSURE_LOCAL, tzinfo=MADRID)
    return pd.Timestamp(local.astimezone(UTC))


def local_time_on_day_before(delivery_day: date, hh: int, mm: int = 0) -> pd.Timestamp:
    """HH:MM hora de Madrid (= Bruselas) del día anterior a ``delivery_day``, en UTC."""
    d1 = delivery_day - timedelta(days=1)
    return pd.Timestamp(datetime.combine(d1, time(hh, mm), tzinfo=MADRID).astimezone(UTC))


def available_as_of(df: pd.DataFrame, delivery_day: date) -> pd.DataFrame:
    """Filas publicadas estrictamente antes del cierre de la subasta de ``delivery_day``."""
    if "published_at_utc" not in df.columns:
        raise KeyError("El DataFrame no tiene published_at_utc: no se puede filtrar fugas")
    return df[df["published_at_utc"] < cutoff_utc(delivery_day)]
