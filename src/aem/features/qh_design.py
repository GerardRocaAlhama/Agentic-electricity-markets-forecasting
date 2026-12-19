"""Quarter-hour design: endogenous lags and ESIOS D+1 forecasts, all as of the gate of D.

Since 2025-10-01 the OMIE day-ahead market clears 96 quarter-hours per day. This module
turns the as-of price history and the ESIOS D+1 forecasts into a long design table with
one row per (delivery day, clock slot), which every native 15-min model shares.

Clock slots
-----------
A day is indexed by 96 **Madrid clock slots** (slot = minutes since local midnight // 15),
the same matching as the naive models: lag 96 is "same clock quarter on D-1", lag 192 is
D-2 and lag 672 is D-7. On a 23 h day the missing 02:00-02:45 slots take 01:45; on a 25 h
day the repeated hour keeps its first occurrence, and both occurrences of a 25 h target
day get the same forecast.

What is known at the gate of D (12:00 Madrid on D-1)
----------------------------------------------------
- OMIE prices up to D-1 (published 13:00 on D-2); the backtest already cuts them.
- ESIOS / REE D+1 forecasts of peninsular demand, wind and solar PV for **D** (indicators
  1775/1777/1779, hourly, ``published_at_utc`` = 11:00 Madrid on D-1, see
  ``docs/decisions.md``) and, a fortiori, for D-1.

An ESIOS day enters the design only if **every** row of it was published strictly before
the cutoff of the target day (as in the legacy load matrix). Hourly ESIOS values are
interpolated linearly to the quarter centres, inside the day only.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from aem.data.availability import cutoff_utc

MADRID = "Europe/Madrid"
SLOTS = 96
#: First delivery day of the 15-minute day-ahead market.
QH_START = date(2025, 10, 1)
DEFAULT_ESIOS_DIR = Path("data/processed/esios_forecast_d1")
ESIOS_COLS = ("demand_mw", "wind_mw", "solar_pv_mw")

#: Spanish national public holidays (BOE). Treated as Sundays in the calendar dummies:
#: with ~14 months of data a separate holiday effect cannot be estimated.
NATIONAL_HOLIDAYS = frozenset(
    date.fromisoformat(d)
    for d in (
        "2025-10-12", "2025-11-01", "2025-12-06", "2025-12-08", "2025-12-25",
        "2026-01-01", "2026-01-06", "2026-04-03", "2026-05-01", "2026-08-15",
        "2026-10-12", "2026-11-01", "2026-12-08", "2026-12-25",
        "2027-01-01", "2027-01-06", "2027-03-26", "2027-05-01", "2027-08-15",
        "2027-10-12", "2027-11-01", "2027-12-06", "2027-12-08", "2027-12-25",
    )
)

PRICE_FEATURES = ["p_d1", "p_d2", "p_d7", "p_d1_mean", "p_d1_min", "p_d1_max", "p_d1_last"]
EXOG_FEATURES = [
    "demand", "wind", "solar", "resid",
    "demand_mean", "wind_mean", "solar_mean", "resid_mean", "d_resid",
]
CALENDAR_FEATURES = [f"dow_{k}" for k in range(1, 7)]
#: The 24 hourly means of D-1 (LEAR-style "whole previous day" input).
D1_HOURLY_FEATURES = [f"p_d1_h{h:02d}" for h in range(24)]


def local_slot(ts: pd.DatetimeIndex) -> np.ndarray:
    """Madrid clock slot (0..95) of each UTC delivery start."""
    loc = ts.tz_convert(MADRID)
    return np.asarray((loc.hour * 60 + loc.minute) // 15)


def target_day(target_utc: pd.DatetimeIndex) -> date:
    days = set(target_utc.tz_convert(MADRID).date)
    if len(days) != 1:
        raise ValueError(f"target_utc must cover a single Madrid day, it covers {sorted(days)}")
    return days.pop()


def slot_matrix(frame: pd.DataFrame, value_col: str, step_min: int = 15) -> pd.DataFrame:
    """Day x 96 matrix (Madrid date x clock slot) of a series with ``delivery_start_utc``.

    ``step_min`` is the series' resolution: 15 for OMIE quarters, 60 for hourly series,
    whose value is spread over the 4 quarters of its hour. DST is handled as described in
    the module docstring. Days with fewer than ~90 % of their slots are dropped.
    """
    if frame.empty:
        return pd.DataFrame(columns=range(SLOTS), dtype=float)
    ts = pd.DatetimeIndex(frame["delivery_start_utc"])
    loc = ts.tz_convert(MADRID)
    long = pd.DataFrame({
        "day": loc.date,
        "slot": local_slot(ts),
        "v": frame[value_col].to_numpy(dtype=float),
    })
    # Repeated hour of a 25 h day: keep the first occurrence (the frame is time-sorted).
    long = long.iloc[np.argsort(ts.asi8, kind="stable")]
    long = long.drop_duplicates(["day", "slot"], keep="first")
    mat = long.pivot(index="day", columns="slot", values="v")
    if step_min == 60:
        mat = mat.reindex(columns=range(0, SLOTS, 4))
        mat = mat.reindex(columns=range(SLOTS)).ffill(axis=1)
    mat = mat.reindex(columns=range(SLOTS))
    min_obs = int(0.9 * SLOTS / (step_min // 15))
    counts = long.groupby("day").size()
    mat = mat.loc[counts.reindex(mat.index).fillna(0) >= min_obs]
    return mat.ffill(axis=1).bfill(axis=1).sort_index()


def interpolate_hourly(mat_hourly: pd.DataFrame) -> pd.DataFrame:
    """Hourly values (held over the 4 quarters by ``slot_matrix``) -> linear at quarter centres.

    Each hourly value is taken as the value at the middle of its hour; quarter centres are
    interpolated linearly between hour centres of the same day (flat at both ends).
    """
    hours = mat_hourly.to_numpy()[:, ::4]
    x_hour = np.arange(24) + 0.5
    x_slot = np.arange(SLOTS) / 4 + 0.125
    out = np.vstack([np.interp(x_slot, x_hour, row) for row in hours]) if len(hours) else \
        np.empty((0, SLOTS))
    return pd.DataFrame(out, index=mat_hourly.index, columns=range(SLOTS))


class EsiosAsOf:
    """ESIOS D+1 forecasts as slot matrices, filtered by publication time per target day."""

    def __init__(self, frame: pd.DataFrame) -> None:
        if "published_at_utc" not in frame.columns:
            raise KeyError("ESIOS frame without published_at_utc: cannot rule out leakage")
        frame = frame.sort_values("delivery_start_utc")
        local_day = frame["delivery_start_utc"].dt.tz_convert(MADRID).dt.date
        self._published = (
            pd.to_datetime(frame["published_at_utc"], utc=True).groupby(local_day.to_numpy()).max()
        )
        self._mats = {
            col: interpolate_hourly(slot_matrix(frame, col, step_min=60)) for col in ESIOS_COLS
        }

    def as_of(self, day: date) -> dict[str, pd.DataFrame]:
        """Matrices restricted to delivery days fully published before ``cutoff_utc(day)``."""
        ok = set(self._published.index[self._published < cutoff_utc(day)])
        return {c: m.loc[m.index.isin(ok)] for c, m in self._mats.items()}


def read_esios(directory: Path = DEFAULT_ESIOS_DIR, since: date = QH_START,
               zone: str = "ES") -> pd.DataFrame:
    """Processed ESIOS D+1 forecasts (one parquet per month) from about ``since`` on."""
    files = sorted(Path(directory).glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No ESIOS parquets in {directory}")
    first = f"{since - timedelta(days=40):%Y-%m}"
    frame = pd.concat([pd.read_parquet(f) for f in files if f.stem >= first], ignore_index=True)
    if "zone" in frame.columns:
        frame = frame[frame["zone"] == zone]
    return frame[["delivery_start_utc", *ESIOS_COLS, "published_at_utc"]]


def qh_price_matrix(history: pd.DataFrame, price_col: str = "price_es") -> pd.DataFrame:
    """Slot matrix of the 15-minute days of the history (hourly days are ignored)."""
    if "resolution_min" in history.columns:
        history = history[history["resolution_min"] == 15]
    else:
        day = history["delivery_start_utc"].dt.tz_convert(MADRID).dt.date
        history = history[day >= QH_START]
    return slot_matrix(history, price_col, step_min=15)


def _shift(mat: pd.DataFrame, days: pd.Index, lag: int) -> np.ndarray:
    """Rows of ``mat`` for ``day - lag`` for each day in ``days`` (NaN if missing)."""
    ref = [d - timedelta(days=lag) for d in days]
    return mat.reindex(ref).to_numpy()


@dataclass
class Design:
    """Long design: one row per (day, slot); ``y`` is NaN where the price is unknown."""

    frame: pd.DataFrame  # columns: day, slot, features..., y

    def rows(self, day: date) -> pd.DataFrame:
        return self.frame[self.frame["day"] == day]


def build_design(
    prices: pd.DataFrame,
    days: list[date],
    exog: dict[str, pd.DataFrame] | None = None,
    d1_hourly: bool = False,
) -> Design:
    """Design rows for ``days`` from a price slot matrix and optional ESIOS matrices.

    ``prices`` must only hold what is known at the gate of the latest day in ``days``
    (the caller passes the as-of history). Features of day d use prices of d-1, d-2 and
    d-7 and ESIOS forecasts of d and d-1; the target ``y`` is the price of d if known.
    Rows with a missing feature are kept with NaN: the models drop them.
    """
    idx = pd.Index(days)
    n = len(idx)
    p1, p2, p7 = (_shift(prices, idx, k) for k in (1, 2, 7))
    y = prices.reindex(idx).to_numpy()
    cols: dict[str, np.ndarray] = {
        "day": np.repeat(np.asarray(days, dtype=object), SLOTS),
        "slot": np.tile(np.arange(SLOTS), n),
        "p_d1": p1.ravel(),
        "p_d2": p2.ravel(),
        "p_d7": p7.ravel(),
    }
    for name, fn in (("mean", np.mean), ("min", np.min), ("max", np.max)):
        cols[f"p_d1_{name}"] = np.repeat(fn(p1, axis=1), SLOTS)
    cols["p_d1_last"] = np.repeat(p1[:, -1], SLOTS)
    if d1_hourly:
        hourly = p1.reshape(n, 24, 4).mean(axis=2)
        for h in range(24):
            cols[f"p_d1_h{h:02d}"] = np.repeat(hourly[:, h], SLOTS)
    if exog is not None:
        src = {"demand": "demand_mw", "wind": "wind_mw", "solar": "solar_pv_mw"}
        e = {k: exog[c].reindex(idx).to_numpy() for k, c in src.items()}
        resid = e["demand"] - e["wind"] - e["solar"]
        demand_d1 = _shift(exog["demand_mw"], idx, 1)
        resid_d1 = (demand_d1 - _shift(exog["wind_mw"], idx, 1)
                    - _shift(exog["solar_pv_mw"], idx, 1))
        for k, v in (*e.items(), ("resid", resid)):
            cols[k] = v.ravel()
            cols[f"{k}_mean"] = np.repeat(v.mean(axis=1), SLOTS)
        cols["d_resid"] = (resid - resid_d1).ravel()
    dow = np.array([6 if d in NATIONAL_HOLIDAYS else d.weekday() for d in days])
    for k in range(1, 7):
        cols[f"dow_{k}"] = np.repeat((dow == k).astype(float), SLOTS)
    cols["y"] = y.ravel()
    return Design(pd.DataFrame(cols))


#: Exact linear combinations of other columns: useful to trees, redundant for a linear
#: model (and they break the LARS path of the Lasso).
LINEAR_REDUNDANT = frozenset({"resid", "resid_mean"})


def feature_columns(exog: bool, d1_hourly: bool = False, linear: bool = False) -> list[str]:
    """Feature names for a model. ``linear`` drops exact linear combinations."""
    cols = list(PRICE_FEATURES)
    if d1_hourly:
        cols += D1_HOURLY_FEATURES
        if linear:
            cols.remove("p_d1_mean")  # = mean of the 24 hourly means
    if exog:
        cols += EXOG_FEATURES
    cols += CALENDAR_FEATURES
    if linear:
        cols = [c for c in cols if c not in LINEAR_REDUNDANT]
    return cols
