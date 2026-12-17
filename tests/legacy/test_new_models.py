"""LEAR with load, LightGBM, MLP and the median ensemble: learning, and no leakage."""

import importlib.util
from datetime import timedelta

import numpy as np
import pandas as pd
import pytest
from synthetic import START, synthetic_market, target_of

from aem.data.availability import cutoff_utc
from aem.evaluation.backtest import run_backtest
from aem.legacy.features.exog import AsOfDailyMatrix
from aem.legacy.models.ensemble import MedianEnsemble, median_of_forecasts
from aem.legacy.models.gbm import LGBMForecaster
from aem.legacy.models.lear import LEAR
from aem.legacy.models.mlp import MLPForecaster
from aem.models.base import InsufficientHistoryError
from aem.models.naive import NaiveLag

HAS_LGBM = importlib.util.find_spec("lightgbm") is not None
needs_lgbm = pytest.mark.skipif(not HAS_LGBM, reason="lightgbm not installed (extra gbm)")
DAYS = 170
DAY = START + timedelta(days=160)


def small_models(load: AsOfDailyMatrix) -> list:
    """Fast versions of lear_load, mlp and (if installed) lgbm, in that order."""
    models = [
        LEAR(windows=(56, 84), load=load),
        MLPForecaster(load=load, hidden=(32,), n_seeds=1, window_days=150, min_train_days=60),
    ]
    if HAS_LGBM:
        models.append(LGBMForecaster(load=load, n_estimators=60, window_days=150,
                                     min_train_days=60))
    return models


IDX = [0, 1, pytest.param(2, marks=needs_lgbm)]


@pytest.fixture(scope="module")
def market():
    return synthetic_market(DAYS)


def test_models_with_load_beat_naive(market):
    prices, load = market
    models = small_models(AsOfDailyMatrix(load, "load_mw"))
    fc = run_backtest(prices, [*models, NaiveLag(1)], DAY - timedelta(days=6), DAY)
    err = fc.assign(ae=(fc["forecast"] - fc["actual"]).abs()).groupby("model")["ae"].mean()
    for m in ("lear_load", "mlp", *(("lgbm",) if HAS_LGBM else ())):
        assert err[m] < err["naive_d1"], err


@pytest.mark.parametrize("idx", IDX)
def test_ignore_prices_of_d_and_later(market, idx):
    prices, load = market
    base = run_backtest(prices, [small_models(AsOfDailyMatrix(load, "load_mw"))[idx]], DAY, DAY)
    shocked = prices.copy()
    shocked.loc[shocked["delivery_date"] >= DAY, "price_es"] *= 50
    alt = run_backtest(shocked, [small_models(AsOfDailyMatrix(load, "load_mw"))[idx]], DAY, DAY)
    pd.testing.assert_series_equal(base["forecast"], alt["forecast"])


@pytest.mark.parametrize("idx", IDX)
def test_ignore_load_published_after_cutoff(market, idx):
    """Load forecasts for D+1 onwards (published after the cutoff of D) are never used."""
    prices, load = market
    base = run_backtest(prices, [small_models(AsOfDailyMatrix(load, "load_mw"))[idx]], DAY, DAY)
    late = load.copy()
    late.loc[late["published_at_utc"] >= cutoff_utc(DAY), "load_mw"] = 1e7
    alt = run_backtest(prices, [small_models(AsOfDailyMatrix(late, "load_mw"))[idx]], DAY, DAY)
    pd.testing.assert_series_equal(base["forecast"], alt["forecast"])


@pytest.mark.parametrize("idx", IDX)
def test_load_of_d_published_late_means_no_forecast(market, idx):
    prices, load = market
    late = load.copy()
    of_d = late["delivery_start_utc"].isin(target_of(prices, DAY))
    late.loc[of_d, "published_at_utc"] = cutoff_utc(DAY) + pd.Timedelta(minutes=1)
    model = small_models(AsOfDailyMatrix(late, "load_mw"))[idx]
    history = prices[prices["delivery_date"] < DAY]
    with pytest.raises(InsufficientHistoryError):
        model.predict(history, target_of(prices, DAY))


@needs_lgbm
def test_lgbm_quantiles_are_ordered_and_backtest_keeps_them(market):
    prices, load = market
    model = small_models(AsOfDailyMatrix(load, "load_mw"))[2]
    fc = run_backtest(prices, [model], DAY - timedelta(days=2), DAY)
    assert {"q10", "q90"} <= set(fc.columns)
    assert (fc["q10"] <= fc["forecast"]).all() and (fc["forecast"] <= fc["q90"]).all()


@needs_lgbm
def test_refit_cadence_reuses_model_between_refits(market):
    prices, load = market
    model = LGBMForecaster(load=AsOfDailyMatrix(load, "load_mw"), n_estimators=20,
                           window_days=150, min_train_days=60, refit_every=7)
    run_backtest(prices, [model], DAY - timedelta(days=6), DAY)
    assert model._fitted_on == DAY - timedelta(days=6)
    run_backtest(prices, [model], DAY + timedelta(days=1), DAY + timedelta(days=1))
    assert model._fitted_on == DAY + timedelta(days=1)


class Const:
    def __init__(self, value: float, name: str, fail: bool = False) -> None:
        self.value, self.name, self.fail = value, name, fail

    def fit(self, history):
        return self

    def predict(self, history, target_utc):
        if self.fail:
            raise InsufficientHistoryError("no")
        return pd.Series(self.value, index=target_utc)


def test_median_ensemble_and_posthoc_version_agree(market):
    prices, _ = market
    members = [Const(1.0, "a"), Const(5.0, "b"), Const(100.0, "c")]
    fc = run_backtest(prices, [*members, MedianEnsemble(members)], DAY, DAY)
    live = fc[fc["model"] == "ensemble"]["forecast"].to_numpy()
    post = median_of_forecasts(fc, ["a", "b", "c"])["forecast"].to_numpy()
    assert np.all(live == 5.0) and np.all(post == 5.0)


def test_median_ensemble_skips_failing_member_but_needs_two(market):
    prices, _ = market
    target = target_of(prices, DAY)
    ok = MedianEnsemble([Const(1.0, "a"), Const(3.0, "b"), Const(0, "c", fail=True)])
    assert np.all(ok.predict(prices, target) == 2.0)
    bad = MedianEnsemble([Const(1.0, "a"), Const(0, "b", fail=True)])
    with pytest.raises(InsufficientHistoryError):
        bad.predict(prices, target)
