"""Median ensemble of point forecasts (literature step 7: LEAR + LightGBM by median).

The median is robust to one member going astray (e.g. a network after a bad refit) and
needs no weights, so nothing is fitted on the test period. Members are chosen a priori
(``aem.legacy.models.zoo``), not by looking at their test results.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from aem.models.base import InsufficientHistoryError, Model


class MedianEnsemble:
    """Period-by-period median of its members' forecasts.

    If a member cannot predict (``InsufficientHistoryError``) the median of the others is
    used, as long as at least ``min_members`` remain.
    """

    def __init__(self, members: list[Model], name: str = "ensemble", min_members: int = 2
                 ) -> None:
        self.members = members
        self.name = name
        self.min_members = min_members

    def fit(self, history: pd.DataFrame) -> MedianEnsemble:
        for m in self.members:
            m.fit(history)
        return self

    def predict(self, history: pd.DataFrame, target_utc: pd.DatetimeIndex) -> pd.Series:
        preds = []
        for m in self.members:
            try:
                preds.append(m.predict(history, target_utc).reindex(target_utc).to_numpy())
            except InsufficientHistoryError:
                continue
        if len(preds) < self.min_members:
            raise InsufficientHistoryError(f"Only {len(preds)} ensemble members could predict")
        return pd.Series(np.median(np.vstack(preds), axis=0), index=target_utc)


def median_of_forecasts(forecasts: pd.DataFrame, members: list[str], name: str = "ensemble"
                        ) -> pd.DataFrame:
    """Post-hoc version for backtest output: same result as running ``MedianEnsemble``.

    ``forecasts`` is the long backtest frame. Periods where any member is missing get NaN
    (stricter than the live ensemble, so the comparison uses identical periods).
    """
    sub = forecasts[forecasts["model"].isin(members)]
    wide = sub.pivot_table(index="delivery_start_utc", columns="model", values="forecast",
                           aggfunc="first", dropna=False).reindex(columns=members)
    base = sub.drop_duplicates("delivery_start_utc").set_index("delivery_start_utc")
    out = base.loc[wide.index].reset_index()
    out["model"] = name
    out["forecast"] = np.median(wide.to_numpy(), axis=1)
    keep = ["delivery_start_utc", "delivery_date", "model", "forecast", "actual",
            "published_at_utc"]
    return out[keep]
