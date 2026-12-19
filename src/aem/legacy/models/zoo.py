"""Model factories for the daily forecasting job and the comparison backtest.

Every factory takes ``price_col`` and returns an object with the
:class:`aem.models.base.Model` interface (``fit(history)``, ``predict(history,
target_utc)``). ``history`` is the OMIE price frame already filtered "as of" 12:00 Madrid
on D-1; ``target_utc`` are the delivery starts of D (hourly or 15-min). Models that use
the ENTSO-E load forecast read it themselves from ``data/processed/`` and filter it by
``published_at_utc`` against the cutoff of D, so the history argument does not change.

Names are stable: they become file names in the daily job and in ``results/``.

- ``*_qh`` names add the learned intra-hour profile to the hourly forecast (for 15-min
  targets); the plain names repeat the hourly value in the 4 quarters.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import cache
from pathlib import Path

from aem.legacy.features.exog import DEFAULT_LOAD_DIR, AsOfDailyMatrix, load_forecast_matrix
from aem.legacy.models.ensemble import MedianEnsemble
from aem.legacy.models.lear import LEAR
from aem.legacy.models.quarter_hour import QuarterHourModel
from aem.models.base import Model

#: Members of the median ensemble, chosen a priori (LEAR + boosting + network).
ENSEMBLE_MEMBERS = ("lear_load", "lgbm", "mlp")


@cache
def _load(directory: str = str(DEFAULT_LOAD_DIR)) -> AsOfDailyMatrix:
    return load_forecast_matrix(Path(directory))


def lear_prices(price_col: str = "price_es") -> Model:
    return LEAR(price_col=price_col)


def lear_load(price_col: str = "price_es") -> Model:
    return LEAR(price_col=price_col, load=_load())


def lgbm(price_col: str = "price_es") -> Model:
    from aem.legacy.models.gbm import LGBMForecaster

    return LGBMForecaster(price_col=price_col, load=_load())


def mlp(price_col: str = "price_es") -> Model:
    from aem.legacy.models.mlp import MLPForecaster

    return MLPForecaster(price_col=price_col, load=_load())


def ensemble(price_col: str = "price_es") -> Model:
    return MedianEnsemble([HOURLY_FACTORIES[m](price_col) for m in ENSEMBLE_MEMBERS])


#: Hourly-shape models (a 15-min target repeats the hour in its 4 quarters).
HOURLY_FACTORIES: dict[str, Callable[[str], Model]] = {
    "lear_prices": lear_prices,
    "lear_load": lear_load,
    "lgbm": lgbm,
    "mlp": mlp,
    "ensemble": ensemble,
}


def _with_profile(name: str) -> Callable[[str], Model]:
    def factory(price_col: str = "price_es") -> Model:
        return QuarterHourModel(HOURLY_FACTORIES[name](price_col), name=f"{name}_qh")

    return factory


#: Same models plus the intra-hour profile: use these for 15-min targets.
QH_FACTORIES: dict[str, Callable[[str], Model]] = {
    f"{name}_qh": _with_profile(name) for name in HOURLY_FACTORIES
}

ALL_FACTORIES: dict[str, Callable[[str], Model]] = {**HOURLY_FACTORIES, **QH_FACTORIES}


def build(name: str, price_col: str = "price_es") -> Model:
    """Model by its stable name (see ``ALL_FACTORIES``)."""
    try:
        return ALL_FACTORIES[name](price_col)
    except KeyError:
        raise KeyError(f"Unknown model {name!r}; known: {sorted(ALL_FACTORIES)}") from None
