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


def _lear(price_col: str) -> Model:
    # Imported lazily so the naive models still run if scikit-learn is missing.
    from aem.models.lear import LEAR

    return LEAR(price_col=price_col)


#: Factories ``price_col -> Model``. Order is the display order in the scoreboard.
LIVE_MODELS: list[Callable[[str], Model]] = [
    NaiveSimilarDay,
    lambda col: NaiveLag(1, col),
    lambda col: NaiveLag(7, col),
    _lear,
]


def live_models(price_col: str = "price_es") -> list[Model]:
    """Instantiate every live model for ``price_col``. Fails on duplicate names."""
    models = [factory(price_col) for factory in LIVE_MODELS]
    names = [m.name for m in models]
    if len(names) != len(set(names)):
        raise ValueError(f"Duplicate live model names: {names}")
    return models
