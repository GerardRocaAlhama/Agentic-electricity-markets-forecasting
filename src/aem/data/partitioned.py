"""Parquets particionados por mes: ``data/processed/<fuente>_<dataset>/AAAA-MM.parquet``.

Por qué: el pipeline diario sube los parquets a git. Con un único fichero por dataset,
cada actualización reescribe todo el histórico (decenas de MB) y el repositorio crece sin
control. Con un fichero por mes (hora de Madrid del inicio de la entrega) solo cambian los
meses tocados. Se leen igual con ``pd.read_parquet(directorio)`` o con DuckDB
(``read_parquet('data/processed/entsoe_flows/*.parquet')``).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd

MADRID = "Europe/Madrid"


def month_of(ts: pd.Series) -> pd.Series:
    """Mes (``AAAA-MM``) de cada marca de tiempo UTC, en hora de Madrid."""
    return ts.dt.tz_convert(MADRID).dt.strftime("%Y-%m")


def read_dataset(directory: Path) -> pd.DataFrame:
    files = sorted(directory.glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No hay parquets en {directory}")
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def upsert(directory: Path, new: pd.DataFrame, unique: Sequence[str],
           time_col: str = "delivery_start_utc") -> list[str]:
    """Une ``new`` con los meses ya guardados (gana lo nuevo) y reescribe solo esos meses.

    Devuelve los meses que cambiaron.
    """
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for month, part in new.groupby(month_of(new[time_col])):
        path = directory / f"{month}.parquet"
        old = pd.read_parquet(path) if path.exists() else None
        merged = pd.concat([old, part], ignore_index=True) if old is not None else part
        merged = (
            merged.drop_duplicates(subset=list(unique), keep="last")
            .sort_values(list(unique))
            .reset_index(drop=True)
        )
        if old is not None and _same(old, merged):
            continue
        merged.to_parquet(path, index=False, compression="zstd")
        written.append(month)
    return written


def _same(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    if list(a.columns) != list(b.columns) or len(a) != len(b):
        return False
    try:
        pd.testing.assert_frame_equal(a.reset_index(drop=True), b, check_dtype=False)
    except AssertionError:
        return False
    return True
