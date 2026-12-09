"""Naive models: repeat the price of an earlier day at the same Madrid clock time.

They are the benchmark for the whole project: the rMAE of any model is computed against
the "similar day" naive (Lago et al., 2021), which uses D-7 for Monday, Saturday and
Sunday and D-1 for Tuesday to Friday.

Period matching
---------------
Periods are matched by **Madrid clock time** (not by a fixed UTC offset), so that 08:15
on a Monday is forecast with 08:15 of the previous Monday even if there was a DST change
in between.

- 23 h reference day (02:00-02:59 missing): the gap takes the last earlier period.
- 25 h reference day (01:00-02:00 or 02:00-03:00 repeated): the first occurrence of the
  repeated hour is used.
- 25 h target day: both occurrences of the repeated hour get the same value.
- Hourly reference and quarter-hourly target (before 01/10/2025): each quarter takes the
  price of its hour.

Models only receive the history already filtered by the backtest (what was published
before the cutoff) and the delivery timestamps of the target day; they never see prices
of day D.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from aem.models.base import InsufficientHistoryError

MADRID = "Europe/Madrid"

#: Monday=0 ... Sunday=6. Days that use D-7 in the similar-day naive.
WEEKLY_LAG_WEEKDAYS = frozenset({0, 5, 6})


def similar_day_lag(delivery_day: date) -> int:
    """Lag in days of the similar-day naive: 7 for Mon/Sat/Sun, 1 for the rest."""
    return 7 if delivery_day.weekday() in WEEKLY_LAG_WEEKDAYS else 1


def _minutes_of_day(ts: pd.DatetimeIndex) -> pd.Index:
    """Minutes since local (Madrid) midnight for each UTC timestamp."""
    local = ts.tz_convert(MADRID)
    return pd.Index(local.hour * 60 + local.minute)


def _local_dates(ts: pd.DatetimeIndex) -> pd.Index:
    return pd.Index(ts.tz_convert(MADRID).date)


def _check_complete_day(starts: pd.DatetimeIndex, day: date) -> None:
    """Fail if the reference day has fewer periods than it should.

    The expected count comes from the actual length of the local day (23/24/25 h) and the
    day's own resolution, so the DST gap does not count as missing. This stops
    ``ffill``/``bfill`` from silently papering over a partial file.
    """
    if len(starts) < 2:
        raise InsufficientHistoryError(f"Reference day {day} has {len(starts)} periods")
    step = starts.sort_values().to_series().diff().min()
    begin = pd.Timestamp(day, tz=MADRID)
    end = pd.Timestamp(day + timedelta(days=1), tz=MADRID)
    expected = int((end - begin) / step)
    if starts.nunique() < expected:
        raise InsufficientHistoryError(
            f"Reference day {day} incomplete: {starts.nunique()} of {expected} periods"
        )


def lagged_same_clock_time(
    history: pd.DataFrame,
    target_utc: pd.DatetimeIndex,
    lag_days: int,
    price_col: str = "price_es",
) -> pd.Series:
    """Price of day ``D - lag_days`` at the same Madrid clock time.

    ``target_utc`` are the delivery starts (UTC) of a single local day D. Returns a series
    indexed by ``target_utc``. Raises ``InsufficientHistoryError`` if the reference day is
    not in ``history`` (it never fills in with data from another day).
    """
    if len(target_utc) == 0:
        return pd.Series(dtype=float, index=target_utc, name=price_col)
    days = set(_local_dates(target_utc))
    if len(days) != 1:
        raise ValueError(f"target_utc must cover a single local day, it covers {sorted(days)}")
    (day,) = days
    ref_day = day - timedelta(days=lag_days)

    if "delivery_date" in history.columns:
        ref = history.loc[history["delivery_date"] == ref_day]
    else:
        ref = history.loc[_local_dates(pd.DatetimeIndex(history["delivery_start_utc"])) == ref_day]
    if ref.empty:
        raise InsufficientHistoryError(f"No prices for reference day {ref_day}")

    ref_starts = pd.DatetimeIndex(ref["delivery_start_utc"])
    _check_complete_day(ref_starts, ref_day)
    by_minute = (
        pd.Series(ref[price_col].to_numpy(), index=_minutes_of_day(ref_starts))
        .sort_index(kind="stable")
    )
    # Repeated hour of a 25 h day: keep the first occurrence.
    by_minute = by_minute[~by_minute.index.duplicated(keep="first")]

    wanted = _minutes_of_day(target_utc)
    # ffill: the 23 h day gap and quarters with an hourly reference take the previous
    # period; bfill only covers the edge case of a first period with no predecessor. An
    # incomplete reference day has already been rejected in ``_check_complete_day``.
    # ``wanted`` has repeated minutes if D is a 25 h day: fill over the unique ones.
    filled = by_minute.reindex(by_minute.index.union(wanted.unique())).ffill().bfill()
    values = filled.loc[wanted].to_numpy()
    return pd.Series(values, index=target_utc, name=price_col)


class NaiveLag:
    """Naive with a fixed lag of ``lag_days`` days (D-1 or D-7)."""

    def __init__(self, lag_days: int, price_col: str = "price_es") -> None:
        self.lag_days = lag_days
        self.price_col = price_col
        self.name = f"naive_d{lag_days}"

    def fit(self, history: pd.DataFrame) -> NaiveLag:  # noqa: ARG002 - nothing to fit
        return self

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        return lagged_same_clock_time(history, target_utc, self.lag_days, self.price_col)


class NaiveSimilarDay:
    """Similar-day naive: D-7 for Monday, Saturday and Sunday; D-1 for the rest."""

    name = "naive_similar_day"

    def __init__(self, price_col: str = "price_es") -> None:
        self.price_col = price_col

    def fit(self, history: pd.DataFrame) -> NaiveSimilarDay:  # noqa: ARG002
        return self

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        (day,) = set(_local_dates(target_utc))
        return lagged_same_clock_time(history, target_utc, similar_day_lag(day), self.price_col)


def default_naive_models(price_col: str = "price_es") -> list:
    """The project's three naives, similar-day first (it is the reference)."""
    return [NaiveSimilarDay(price_col), NaiveLag(1, price_col), NaiveLag(7, price_col)]
