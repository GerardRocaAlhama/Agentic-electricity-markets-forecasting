"""Legacy hourly ensemble: waits for D's load forecast instead of degrading."""

import importlib.util
from datetime import timedelta

import pytest
from synthetic import START, synthetic_market, target_of

from aem.legacy.features.exog import AsOfDailyMatrix
from aem.legacy.models.ensemble import MedianEnsemble
from aem.legacy.models.gbm import LGBMForecaster
from aem.legacy.models.lear import LEAR
from aem.legacy.models.mlp import MLPForecaster
from aem.legacy.models.quarter_hour import QuarterHourModel
from aem.models.base import InsufficientHistoryError

HAS_LGBM = importlib.util.find_spec("lightgbm") is not None


@pytest.mark.skipif(not HAS_LGBM, reason="lightgbm not installed (extra gbm)")
def test_qh_ensemble_raises_until_load_of_d_is_published():
    """The first stored live forecast is final: no degraded forecast without D's load."""
    prices, load = synthetic_market(170)
    day = START + timedelta(days=160)
    late = load.copy()
    of_d = late["delivery_start_utc"].isin(target_of(prices, day))
    late = late[~of_d]  # not in the parquet yet
    mat = AsOfDailyMatrix(late, "load_mw")
    kw = dict(window_days=150, min_train_days=60)
    model = QuarterHourModel(MedianEnsemble([
        LEAR(windows=(56,), load=mat),
        LGBMForecaster(load=mat, n_estimators=20, **kw),
        MLPForecaster(load=mat, hidden=(16,), n_seeds=1, **kw),
    ]), name="ensemble_qh")
    history = prices[prices["delivery_date"] < day]
    with pytest.raises(InsufficientHistoryError, match="Only 0 ensemble members"):
        model.predict(history, target_of(prices, day))
