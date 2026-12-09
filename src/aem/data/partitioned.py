"""Parquets partitioned by month: ``data/processed/<source>_<dataset>/YYYY-MM.parquet``.

Why: the daily pipeline commits the parquets to git. With a single file per dataset,
every update rewrites the whole history (tens of MB) and the repository grows without
bound. With one file per month (Madrid time of the delivery start) only the months
touched change. They read the same with ``pd.read_parquet(directory)`` or with DuckDB
(``read_parquet('data/processed/entsoe_flows/*.parquet')``).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd

MADRID = "Europe/Madrid"


def month_of(ts: pd.Series) -> pd.Series:
    """Month (``YYYY-MM``) of each UTC timestamp, in Madrid time."""
    return ts.dt.tz_convert(MADRID).dt.strftime("%Y-%m")


def read_dataset(directory: Path) -> pd.DataFrame:
    files = sorted(directory.glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No parquets in {directory}")
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def upsert(directory: Path, new: pd.DataFrame, unique: Sequence[str],
           time_col: str = "delivery_start_utc") -> list[str]:
    """Merge ``new`` into the months already stored (new rows win) and rewrite only those.

    Returns the months that changed.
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
