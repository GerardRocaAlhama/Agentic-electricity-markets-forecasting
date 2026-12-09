"""Day-by-day walk-forward backtest with an information cutoff at 12:00 Madrid on D-1.

For each delivery day D (Madrid local date):

1. Build the "as of" history: only rows with ``published_at_utc`` before the auction
   close for D (``aem.data.availability.available_as_of``).
2. Fit the model on that history (daily recalibration) and forecast the periods of D.
3. Store the forecast with ``published_at_utc`` = close for D (the simulated time at which
   it would have been issued) and the actual price of D, which the model never sees.

OMIE prices carry no publication time. A conservative bound is used: prices for day D
are published at **13:00 Madrid on D-1** (the auction closes at 12:00 and OMIE publishes
around 12:45-13:00; see ``docs/decisions.md``). Under that rule, to forecast D the latest
day of prices available is D-1, published on day D-2.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

import pandas as pd

from aem.data.availability import available_as_of, cutoff_utc, local_time_on_day_before
from aem.models.base import InsufficientHistoryError, Model

#: Local (Madrid) hour on D-1 at which prices for D are considered published.
PRICE_PUBLICATION_LOCAL_HOUR = 13


def quantile_column(q: float) -> str:
    """Column name of a quantile forecast in the backtest output (0.1 -> ``q10``)."""
    return f"q{round(q * 100):02d}"


class LeakageError(RuntimeError):
    """The history handed to a model contains information from after the cutoff."""


def with_price_publication(prices: pd.DataFrame) -> pd.DataFrame:
    """Add ``published_at_utc`` to prices: 13:00 Madrid on the day before delivery."""
    out = prices.copy()
    pub = {
        d: local_time_on_day_before(d, PRICE_PUBLICATION_LOCAL_HOUR)
        for d in out["delivery_date"].unique()
    }
    out["published_at_utc"] = out["delivery_date"].map(pub)
    out["published_at_utc"] = pd.to_datetime(out["published_at_utc"], utc=True)
    return out


def add_local_delivery_date(prices: pd.DataFrame) -> pd.DataFrame:
    """Add ``delivery_date`` (Madrid local date) if missing (e.g. in the hourly table)."""
    if "delivery_date" in prices.columns:
        return prices
    out = prices.copy()
    out["delivery_date"] = out["delivery_start_utc"].dt.tz_convert("Europe/Madrid").dt.date
    return out


def check_no_leakage(history: pd.DataFrame, delivery_day: date) -> None:
    """Fail if the history holds anything published after the cutoff or any period of D or later."""
    cut = cutoff_utc(delivery_day)
    if len(history) and history["published_at_utc"].max() >= cut:
        raise LeakageError(f"History for {delivery_day} has data published after {cut}")
    if len(history) and (history["delivery_date"] >= delivery_day).any():
        raise LeakageError(f"History for {delivery_day} has periods from that day or later")


def run_backtest(
    prices: pd.DataFrame,
    models: Iterable[Model],
    start: date,
    end: date,
    price_col: str = "price_es",
) -> pd.DataFrame:
    """Day-by-day forecasts between ``start`` and ``end`` (both inclusive, local dates).

    ``prices`` must have ``delivery_start_utc``, ``delivery_date`` and ``price_col``; if it
    has no ``published_at_utc`` it is added with the OMIE publication rule. Days without
    actual prices are skipped; days where the model cannot forecast for lack of a reference
    are recorded with a NaN ``forecast`` so they are not hidden.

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
