"""Daily design matrix shared by the daily-profile models (LEAR with exogenous, MLP, LightGBM).

One row per local delivery day ``t``; the target is the 24 local-hour prices of ``t``.
Inputs are blocks of 24 values:

- prices of ``t - lag`` for each ``lag`` in ``lags`` (all ``>= 1``),
- for each exogenous matrix, its values for ``t - shift`` (``shift = 0`` is allowed: an
  exogenous *forecast* for ``t`` published before the cutoff, such as the load forecast),
- plus 7 weekday dummies.

Leakage control is the caller's job **and** is re-checked here: the price matrix must not
contain the target day or later, and the exogenous matrices must already be filtered
"as of" the cutoff of the target day (:class:`aem.legacy.features.exog.AsOfDailyMatrix`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd


@dataclass
class DailyDesign:
    """Training rows (days before the target) and the input row of the target day."""

    days: pd.DatetimeIndex  # training days (all < target day)
    x: np.ndarray  # (n_days, n_inputs)
    y: np.ndarray  # (n_days, 24)
    x_target: np.ndarray | None  # (n_inputs,) or None if an input is missing
    blocks: dict[str, slice]  # column ranges: "price_l1", ..., "<exog>_s0", ..., "weekday"


def _as_daily(mat: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    out = mat.copy()
    out.index = pd.to_datetime(out.index)
    return out.reindex(days)


def daily_design(
    price_mat: pd.DataFrame,
    day: date,
    lags: tuple[int, ...],
    exog: dict[str, tuple[pd.DataFrame, tuple[int, ...]]] | None = None,
) -> DailyDesign:
    """Builds the design for predicting ``day`` from a day x 24 price matrix.

    ``exog`` maps a name to ``(matrix, shifts)``. Raises ``ValueError`` if the price matrix
    holds the target day or later, or if a lag is ``< 1``.
    """
    if min(lags) < 1:
        raise ValueError("Price lags must be >= 1 day")
    if len(price_mat) and max(price_mat.index) >= day:
        raise ValueError(f"Price matrix contains {day} or later: leakage")
    exog = exog or {}
    start = min(price_mat.index) if len(price_mat) else day
    days = pd.date_range(pd.Timestamp(start), pd.Timestamp(day), freq="D")
    prices = _as_daily(price_mat, days)

    parts: list[np.ndarray] = []
    blocks: dict[str, slice] = {}
    col = 0

    def add(name: str, arr: np.ndarray) -> None:
        nonlocal col
        parts.append(arr)
        blocks[name] = slice(col, col + arr.shape[1])
        col += arr.shape[1]

    for lag in lags:
        add(f"price_l{lag}", prices.shift(lag).to_numpy(dtype=float))
    for name, (mat, shifts) in exog.items():
        full = _as_daily(mat, days)
        for s in shifts:
            if s < 0:
                raise ValueError("Exogenous shifts must be >= 0")
            add(f"{name}_s{s}", full.shift(s).to_numpy(dtype=float))
    dummies = np.zeros((len(days), 7))
    dummies[np.arange(len(days)), days.weekday] = 1.0
    add("weekday", dummies)

    x_all = np.hstack(parts)
    y_all = prices.to_numpy(dtype=float)
    is_target = days == pd.Timestamp(day)
    ok = ~np.isnan(x_all).any(axis=1) & ~np.isnan(y_all).any(axis=1) & ~is_target
    x_target = x_all[is_target][0]
    return DailyDesign(
        days=days[ok],
        x=x_all[ok],
        y=y_all[ok],
        x_target=None if np.isnan(x_target).any() else x_target,
        blocks=blocks,
    )


def window(design: DailyDesign, day: date, window_days: int) -> tuple[np.ndarray, np.ndarray]:
    """Training rows of the last ``window_days`` days before ``day``."""
    start = pd.Timestamp(day) - pd.Timedelta(days=window_days)
    sel = (design.days >= start) & (design.days < pd.Timestamp(day))
    return design.x[sel], design.y[sel]
