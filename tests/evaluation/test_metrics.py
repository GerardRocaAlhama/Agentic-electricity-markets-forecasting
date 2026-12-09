"""Tests de las métricas y del test de Diebold-Mariano."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from aem.evaluation.metrics import diebold_mariano, mae, rmse, smape, summarize


def test_point_metrics_known_values():
    y, f = np.array([10.0, 20.0, 0.0]), np.array([12.0, 16.0, 0.0])
    assert mae(y, f) == pytest.approx(2.0)
    assert rmse(y, f) == pytest.approx(np.sqrt(20 / 3))
    # el término 0/0 cuenta como 0
    assert smape(y, f) == pytest.approx(100 * (4 / 22 + 8 / 36) / 3)


def test_dm_sign_and_pvalue():
    rng = np.random.default_rng(0)
    good = pd.Series(rng.uniform(0, 1, 300))
    bad = good + 0.5 + rng.normal(0, 0.1, 300)
    stat, p = diebold_mariano(good, bad)
    assert stat < 0 and p < 0.01
    stat, p = diebold_mariano(bad, good)
    assert stat > 0 and p > 0.99


def test_summarize_rmae_and_common_periods():
    ts = pd.date_range("2025-12-01 23:00", periods=8, freq="15min", tz="UTC")
    rows = []
    for model, err in [("ref", 2.0), ("m", 1.0)]:
        rows.append(pd.DataFrame({"delivery_start_utc": ts, "delivery_date": date(2025, 12, 2),
                                  "model": model, "actual": 50.0, "forecast": 50.0 + err}))
    fc = pd.concat(rows, ignore_index=True)
    fc.loc[(fc.model == "m") & (fc.index % 8 == 7), "forecast"] = np.nan  # hueco de "m"
    out = summarize(fc, "ref").set_index("model")
    assert out.loc["ref", "rmae"] == 1.0
    assert out.loc["m", "rmae"] == pytest.approx(0.5)
    assert (out["n"] == 7).all()  # ambos se evalúan sobre los mismos 7 periodos
    assert out.loc["m", "shape_mae"] == pytest.approx(0.0)


def test_dm_hac_shrinks_statistic_with_autocorrelated_differences():
    rng = np.random.default_rng(1)
    shock = rng.normal(0, 1, 400)
    d = np.convolve(shock, np.ones(5), mode="same") - 0.4  # diferencias persistentes
    a, b = pd.Series(d), pd.Series(np.zeros(400))
    plain, _ = diebold_mariano(a, b, hac_lags=0)
    hac, _ = diebold_mariano(a, b, hac_lags=7)
    assert plain < 0 and hac < 0 and abs(hac) < abs(plain)


def test_daily_losses_use_common_periods():
    from aem.evaluation.metrics import daily_losses

    ts = pd.date_range("2025-12-01 23:00", periods=4, freq="15min", tz="UTC")
    fc = pd.DataFrame({
        "delivery_start_utc": list(ts) * 2, "delivery_date": date(2025, 12, 2),
        "model": ["a"] * 4 + ["b"] * 4, "actual": 0.0,
        "forecast": [1, 1, 1, 100, 2, 2, 2, np.nan],
    })
    out = daily_losses(fc)
    assert out.loc[date(2025, 12, 2), "a"] == pytest.approx(1.0)  # sin el periodo con NaN


def test_interval_metrics_and_pinball():
    from aem.evaluation.metrics import interval_metrics, pinball

    y = np.array([0.0, 10.0, 20.0])
    out = interval_metrics(y, np.array([-1.0, 0.0, 0.0]), np.array([1.0, 5.0, 30.0]), 0.8)
    assert out["coverage"] == 2 / 3
    assert out["mean_width"] == (2 + 5 + 30) / 3
    # the miss of 5 EUR above the interval costs (2 / 0.2) * 5 = 50
    assert out["winkler"] == (2 + 5 + 30 + 50) / 3
    assert pinball(np.array([10.0]), np.array([0.0]), 0.9) == 9.0
    assert pinball(np.array([0.0]), np.array([10.0]), 0.9) == pytest.approx(1.0)
