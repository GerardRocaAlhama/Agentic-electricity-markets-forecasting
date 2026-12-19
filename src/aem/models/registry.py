"""Registry of the models that run in the live daily forecast.

Every model here follows the common interface in ``aem.models.base.Model``:

- ``name``: a stable, unique string. It becomes the file name of the stored forecasts,
  so never rename a model that is already running live (add a new one instead).
- ``fit(history)`` and ``predict(history, target_utc)``: ``history`` holds only rows
  published before the auction gate closure of the target day, and ``target_utc`` are the
  delivery start times (UTC) of one Madrid delivery day. ``predict`` returns a Series
  indexed by ``target_utc`` in EUR/MWh, or raises ``InsufficientHistoryError``.

The live job runs every hour and retries a model until it has forecast the day, so a model
whose inputs for D are not published yet (e.g. the load forecast for D) must raise
``InsufficientHistoryError``, never fall back to a degraded forecast: the first stored
forecast is final.

To add a model to the live run, append a factory to ``LIVE_MODELS``. The daily job picks it
up the next morning; past days are never back-filled, so the live scoreboard only ever
contains forecasts that were really made in advance.
"""

from __future__ import annotations

from collections.abc import Callable

from aem.models.base import Model
from aem.models.naive import NaiveLag, NaiveSimilarDay

#: Model every live score is compared against (rMAE = 1 means "as good as naive").
REFERENCE_MODEL = "naive_similar_day"


def _qh(name: str) -> Callable[[str], Model]:
    """Factory for a native 15-min model of ``aem.models.qh`` (imported lazily).

    The models that use the ESIOS D+1 forecasts raise ``InsufficientHistoryError`` until
    the forecast for D is in ``data/processed/`` (published ~10:50 Madrid on D-1), so the
    hourly live run retries them until the gate.
    """

    def factory(price_col: str) -> Model:
        from aem.models.qh import build

        return build(name, price_col)

    return factory


#: Factories ``price_col -> Model``. Order is the display order in the scoreboard.
#: Native 15-min models only (``results/qh/README.md``); the hourly stack is retired to
#: ``aem.legacy``. ``arx_prices_qh`` needs no exogenous input, so it always forecasts.
LIVE_MODELS: list[Callable[[str], Model]] = [
    NaiveSimilarDay,
    lambda col: NaiveLag(1, col),
    lambda col: NaiveLag(7, col),
    _qh("arx_prices_qh"),
    _qh("arx_qh"),
    _qh("bayes_arx_qh"),
    _qh("lgbm_qh"),
]


def live_models(price_col: str = "price_es") -> list[Model]:
    """Instantiate every live model for ``price_col``. Fails on duplicate names."""
    models = [factory(price_col) for factory in LIVE_MODELS]
    names = [m.name for m in models]
    if len(names) != len(set(names)):
        raise ValueError(f"Duplicate live model names: {names}")
    return models
