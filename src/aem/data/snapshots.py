"""As-of forecast snapshots: what a forecaster really had at the 12:00 gate.

ENTSO-E and ESIOS only return the *latest* version of a forecast. If the source revises a
forecast for D after 12:00 on D-1, the stored value is later than the gate and a backtest
that uses it leaks a little. The hourly pipeline therefore keeps copies of the D+1 values
as they stand at each probe, with ``checked_at_utc`` = when we looked:

* ``data/processed/entsoe_probe_snapshots/`` (long: ``dataset``, ``psr_type``, ``value``),
  taken between 07:00 and 12:00 Madrid: ENTSO-E load forecast, wind/solar forecast,
  prices and actual load;
* ``data/processed/esios_forecast_d1_snapshots/`` (wide: ``demand_mw``, ``wind_mw``,
  ``solar_pv_mw``), taken every hour from 08:00 to 20:00 Madrid.

``as_of`` returns, for one delivery day, the rows of the last snapshot taken strictly
before that day's gate. Snapshots start on 2026-12-01 (ENTSO-E) and 2026-12-09 (ESIOS);
for earlier days only the latest-version datasets exist.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import pandas as pd

from aem.data.availability import cutoff_utc
from aem.data.partitioned import MADRID
from aem.data.quality import day_minutes


def as_of(snapshots: pd.DataFrame, delivery_day: date,
          keys: Sequence[str] = (), time_col: str = "checked_at_utc",
          value_cols: Sequence[str] | None = None) -> pd.DataFrame:
    """Rows for ``delivery_day`` from the last *complete* snapshot taken before its gate.

    ``keys`` are the columns that identify a series inside the snapshot table (for
    ENTSO-E: ``("dataset", "psr_type")``; ``psr_type`` is empty for most datasets, so
    empty keys are kept as a group). Each series gets its own latest copy. A copy counts
    only if it covers the whole Madrid day (23/24/25 hours, DST-aware) with no empty value
    in ``value_cols`` (default: every float column); otherwise the previous copy is used.
    Returns an empty frame when no complete copy was taken before the gate.
    """
    if snapshots.empty:
        return snapshots
    day = snapshots["delivery_start_utc"].dt.tz_convert(MADRID).dt.date
    sel = snapshots[(day == delivery_day) & (snapshots[time_col] < cutoff_utc(delivery_day))]
    if sel.empty:
        return sel
    if value_cols is None:
        value_cols = [c for c in sel.columns if pd.api.types.is_float_dtype(sel[c])]
    need = day_minutes(delivery_day)
    keys = list(keys)
    best = []
    groups = sel.groupby(keys, dropna=False) if keys else [((), sel)]
    for _, g in groups:
        for _, copy in sorted(g.groupby(time_col), key=lambda kv: kv[0], reverse=True):
            full = int(copy["resolution_min"].sum()) == need
            if full and not copy[list(value_cols)].isna().any().any():
                best.append(copy)
                break
    if not best:
        return sel.iloc[0:0]
    return (pd.concat(best).sort_values([*keys, "delivery_start_utc"])
            .reset_index(drop=True))


def days_with_snapshot(snapshots: pd.DataFrame, time_col: str = "checked_at_utc"
                       ) -> list[date]:
    """Delivery days that have at least one snapshot taken before their gate."""
    if snapshots.empty:
        return []
    day = snapshots["delivery_start_utc"].dt.tz_convert(MADRID).dt.date
    cut = day.map(cutoff_utc)
    return sorted(set(day[snapshots[time_col] < cut]))
