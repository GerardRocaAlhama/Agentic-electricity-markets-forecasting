"""Native 15-min models: they learn, they only look back, and they wait for ESIOS of D."""

import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from qh_synthetic import START, qh_market, target_of  # noqa: E402

from aem.data.availability import cutoff_utc  # noqa: E402
from aem.evaluation.backtest import run_backtest, with_price_publication  # noqa: E402
from aem.features.qh_design import EsiosAsOf  # noqa: E402
from aem.models.base import InsufficientHistoryError  # noqa: E402
from aem.models.naive import NaiveLag  # noqa: E402
from aem.models.qh import QH_MODELS, BayesianSlotARX, SlotRegression, build  # noqa: E402

HAS_LGBM = importlib.util.find_spec("lightgbm") is not None
DAYS = 100
DAY = START + timedelta(days=90)
NAMES = [n if n != "lgbm_qh" or HAS_LGBM else
         pytest.param(n, marks=pytest.mark.skip(reason="lightgbm not installed"))
         for n in QH_MODELS]


@pytest.fixture(scope="module")
def market():
    prices, esios = qh_market(DAYS)
    return with_price_publication(prices), esios


def _history(prices, day):
    return prices[prices["published_at_utc"] < cutoff_utc(day)]


@pytest.mark.parametrize("name", NAMES)
def test_model_beats_naive_d1(market, name):
    prices, esios = market
    model = build(name, esios=EsiosAsOf(esios))
    fc = run_backtest(prices, [model, NaiveLag(1)], DAY - timedelta(days=4), DAY)
    err = fc.assign(ae=(fc["forecast"] - fc["actual"]).abs()).groupby("model")["ae"].mean()
    assert fc["forecast"].notna().all()
    assert err[name] < err["naive_d1"], err


@pytest.mark.parametrize("name", NAMES)
def test_forecast_ignores_prices_of_d_and_later_and_esios_after_d(market, name):
    """Leakage: shocking anything not known at the gate of D leaves the forecast unchanged."""
    prices, esios = market
    target = target_of(prices, DAY)
    base = build(name, esios=EsiosAsOf(esios)).predict(_history(prices, DAY), target)
    shocked_p = prices.copy()
    later = shocked_p["delivery_date"] >= DAY
    shocked_p.loc[later, "price_es"] += 1000
    shocked_e = esios.copy()
    after = shocked_e["published_at_utc"] >= cutoff_utc(DAY)
    shocked_e.loc[after, "wind_mw"] *= 5
    again = build(name, esios=EsiosAsOf(shocked_e)).predict(_history(shocked_p, DAY), target)
    assert np.allclose(base.to_numpy(), again.to_numpy())


@pytest.mark.parametrize("name", [n for n in QH_MODELS if n != "arx_prices_qh"])
def test_waits_for_esios_of_d(market, name):
    """No degraded forecast: without ESIOS for D the model refuses (live retries later)."""
    prices, esios = market
    of_d = esios["delivery_start_utc"].dt.tz_convert("Europe/Madrid").dt.date == DAY
    model = build(name, esios=EsiosAsOf(esios[~of_d]))
    with pytest.raises(InsufficientHistoryError, match="not available as of gate"):
        model.predict(_history(prices, DAY), target_of(prices, DAY))


def test_price_only_arx_does_not_need_esios(market):
    prices, _ = market
    model = build("arx_prices_qh", esios=EsiosAsOf(qh_market(1)[1].iloc[0:0]))
    fc = model.predict(_history(prices, DAY), target_of(prices, DAY))
    assert fc.notna().all()


def test_long_dst_day_gets_100_forecasts(market):
    """2025-10-26 has 100 quarters: both 02:xx occurrences get the same slot forecast."""
    prices, esios = market
    day = date(2025, 10, 26)
    model = SlotRegression("ols", esios=EsiosAsOf(esios), min_train_days=10)
    target = target_of(prices, day)
    fc = model.predict(_history(prices, day), target)
    assert len(target) == 100 and fc.notna().all()
    assert np.allclose(fc.iloc[8:12].to_numpy(), fc.iloc[12:16].to_numpy())


def test_bayesian_quantiles_are_ordered_and_cover(market):
    prices, esios = market
    model = BayesianSlotARX(esios=EsiosAsOf(esios))
    fc = run_backtest(prices, [model], DAY - timedelta(days=4), DAY)
    assert (fc["q10"] < fc["forecast"]).all() and (fc["forecast"] < fc["q90"]).all()
    cover = ((fc["actual"] >= fc["q10"]) & (fc["actual"] <= fc["q90"])).mean()
    assert 0.5 < cover <= 1.0


def test_too_little_history_raises(market):
    prices, esios = market
    day = START + timedelta(days=20)
    with pytest.raises(InsufficientHistoryError, match="training days"):
        build("arx_qh", esios=EsiosAsOf(esios)).predict(_history(prices, day),
                                                         target_of(prices, day))
