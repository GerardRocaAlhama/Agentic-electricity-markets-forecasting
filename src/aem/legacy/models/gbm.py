"""LightGBM quantile model on the daily design, in long format (one row per day and hour).

Literature step 7 (``docs/research/literature-review.md``): gradient boosting does well
with short windows and is a good partner for LEAR in a median ensemble.

Design choices (fixed a priori, nothing tuned on the test period):

- One global model for the 24 hours (hour as a feature), one booster per quantile
  (10 %, 50 %, 90 %). The **median is the point forecast**: it is the MAE-optimal
  forecast, and MAE is the project's main metric.
- Features of row (t, h): hour, weekday; prices of t-1, t-2, t-3, t-7 at hour h;
  the 24 prices of t-1 and their mean/min/max/std; with ``load``: the load forecast
  for t and t-1 at hour h, its daily mean/min/max for t and the change h vs t-1.
- Target and price inputs go through the same median/MAD + asinh transform as LEAR,
  fitted on the training window only (robust to the 2022 price level).
- Rolling window of 728 days, retrained every 7 days (weekly refit is allowed for
  costlier models by the backtest protocol; inputs are still rebuilt every day).
- Quantile crossing is removed by sorting the three predictions of each hour.

Requires the optional dependency ``lightgbm`` (extra ``gbm``).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from aem.legacy.features.daily_design import DailyDesign
from aem.legacy.models.daily_profile import DailyProfileModel
from aem.legacy.models.lear import _Asinh

DEFAULT_QUANTILES = (0.1, 0.5, 0.9)


def long_features(x: np.ndarray, design: DailyDesign, lags: tuple[int, ...],
                  tf: _Asinh, tf_load: _Asinh | None) -> np.ndarray:
    """(n_days, n_inputs) daily rows -> (n_days * 24, n_features) hourly rows.

    Row order is day-major: rows ``24 * i .. 24 * i + 23`` are the hours of day ``i``.
    """
    x = np.atleast_2d(x)
    n = x.shape[0]
    hours = np.tile(np.arange(24), n)
    rep = np.repeat(np.arange(n), 24)
    weekday = x[:, design.blocks["weekday"]].argmax(axis=1)[rep]
    cols = [hours, weekday]
    for lag in lags:
        block = tf.forward(x[:, design.blocks[f"price_l{lag}"]])
        cols.append(block[rep, hours])
    d1 = tf.forward(x[:, design.blocks[f"price_l{min(lags)}"]])
    cols += [d1.mean(axis=1)[rep], d1.min(axis=1)[rep], d1.max(axis=1)[rep],
             d1.std(axis=1)[rep]]
    out = np.column_stack(cols)
    out = np.hstack([out, d1[rep]])  # whole profile of D-1 (cross-hour information)
    if tf_load is not None and "load_s0" in design.blocks:
        l0 = tf_load.forward(x[:, design.blocks["load_s0"]])
        extra = [l0[rep, hours], l0.mean(axis=1)[rep], l0.min(axis=1)[rep],
                 l0.max(axis=1)[rep]]
        if "load_s1" in design.blocks:
            l1 = tf_load.forward(x[:, design.blocks["load_s1"]])
            extra += [l1[rep, hours], (l0 - l1)[rep, hours]]
        out = np.hstack([out, np.column_stack(extra)])
    return out


class LGBMForecaster(DailyProfileModel):
    """LightGBM with quantile loss; ``predict`` gives the median."""

    def __init__(
        self,
        price_col: str = "price_es",
        load=None,
        quantiles: tuple[float, ...] = DEFAULT_QUANTILES,
        n_estimators: int = 400,
        learning_rate: float = 0.05,
        num_leaves: int = 31,
        min_child_samples: int = 40,
        seed: int = 0,
        name: str | None = None,
        **kwargs,
    ) -> None:
        super().__init__(price_col=price_col, load=load, **kwargs)
        if 0.5 not in quantiles:
            raise ValueError("quantiles must include 0.5 (the point forecast)")
        self.quantiles = tuple(sorted(quantiles))
        self.params = dict(n_estimators=n_estimators, learning_rate=learning_rate,
                           num_leaves=num_leaves, min_child_samples=min_child_samples,
                           subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                           random_state=seed, n_jobs=1, verbose=-1)
        self.name = name or ("lgbm" if load is not None else "lgbm_prices")

    def predict_quantiles(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex
                          ) -> pd.DataFrame:
        """Columns = quantile levels (0.1, 0.5, 0.9), index = ``target_utc``."""
        return self._quantile_frame(history, target_utc)

    def _train(self, x: np.ndarray, y: np.ndarray, design: DailyDesign) -> None:
        import lightgbm as lgb

        self._tf = _Asinh(y.ravel())
        self._tf_load = None
        if "load_s0" in design.blocks:
            self._tf_load = _Asinh(x[:, design.blocks["load_s0"]].ravel())
        feats = long_features(x, design, self.lags, self._tf, self._tf_load)
        target = self._tf.forward(y).ravel()  # day-major, same order as feats
        self._boosters = []
        for q in self.quantiles:
            booster = lgb.LGBMRegressor(objective="quantile", alpha=q, **self.params)
            booster.fit(feats, target)
            self._boosters.append(booster)

    def _infer(self, x_target: np.ndarray, design: DailyDesign) -> np.ndarray:
        feats = long_features(x_target, design, self.lags, self._tf, self._tf_load)
        z = np.column_stack([b.predict(feats) for b in self._boosters])
        z.sort(axis=1)  # no quantile crossing
        return self._tf.inverse(z)  # (24, n_quantiles); asinh is monotone
