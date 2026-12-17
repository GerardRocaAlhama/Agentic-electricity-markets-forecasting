"""Quarter-hour design: clock-slot alignment with DST and the as-of rule for ESIOS."""

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "models"))
from qh_synthetic import day_starts, qh_market  # noqa: E402

from aem.data.availability import cutoff_utc  # noqa: E402
from aem.features.qh_design import (  # noqa: E402
    EsiosAsOf,
    build_design,
    feature_columns,
    interpolate_hourly,
    qh_price_matrix,
    slot_matrix,
)


def _frame(d: date, minutes: int = 15) -> pd.DataFrame:
    ts = day_starts(d, minutes)
    return pd.DataFrame({"delivery_start_utc": ts, "v": np.arange(len(ts), dtype=float)})


def test_short_dst_day_fills_the_missing_hour_with_the_previous_slot():
    mat = slot_matrix(_frame(date(2026, 3, 29)), "v")  # 92 quarters, 02:00-02:59 missing
    row = mat.loc[date(2026, 3, 29)]
    assert len(row) == 96
    assert (row.iloc[8:12] == row.iloc[7]).all()  # 02:00-02:45 take 01:45
    assert row.iloc[12] == 8  # 03:00 is the 9th real quarter


def test_long_dst_day_keeps_the_first_occurrence_of_the_repeated_hour():
    mat = slot_matrix(_frame(date(2025, 10, 26)), "v")  # 100 quarters
    row = mat.loc[date(2025, 10, 26)]
    assert row.iloc[8] == 8 and row.iloc[12] == 16  # second 02:00 (12) is dropped


def test_hourly_series_is_interpolated_between_hour_centres():
    d = date(2026, 1, 15)
    ts = day_starts(d, 60)
    frame = pd.DataFrame({"delivery_start_utc": ts, "v": np.arange(24) * 4.0})
    q = interpolate_hourly(slot_matrix(frame, "v", step_min=60)).loc[d]
    # hour h value at h + 0.5; quarter s centre at s/4 + 0.125
    assert np.isclose(q.iloc[2], 4 * (2 / 4 + 0.125 - 0.5))
    assert q.iloc[0] == 0 and q.iloc[95] == 92  # flat at the ends


def test_lags_are_same_clock_slot_on_d1_d2_d7():
    prices, _ = qh_market(20)
    mat = qh_price_matrix(prices)
    day = date(2025, 10, 15)
    rows = build_design(mat, [day]).frame
    for lag, col in ((1, "p_d1"), (2, "p_d2"), (7, "p_d7")):
        assert np.allclose(rows[col], mat.loc[day - timedelta(days=lag)].to_numpy())
    assert np.allclose(rows["y"], mat.loc[day].to_numpy())


def test_esios_day_published_after_the_gate_is_not_available():
    """Leakage: an ESIOS day counts only if all of it was published before the cutoff."""
    _, esios = qh_market(20)
    day = date(2025, 10, 15)
    late = esios.copy()
    of_d = late["delivery_start_utc"].dt.tz_convert("Europe/Madrid").dt.date == day
    late.loc[of_d, "published_at_utc"] = cutoff_utc(day) + pd.Timedelta(minutes=1)
    late.loc[of_d & (late.index % 24 == 0), "published_at_utc"] = cutoff_utc(day) - \
        pd.Timedelta(hours=3)  # one early row is not enough
    available = EsiosAsOf(late).as_of(day)["wind_mw"]
    assert day not in available.index
    assert day - timedelta(days=1) in available.index
    assert all(d < day for d in available.index)


def test_esios_on_time_for_d_is_available_for_d_but_not_d_plus_1():
    _, esios = qh_market(20)
    day = date(2025, 10, 15)
    available = EsiosAsOf(esios).as_of(day)["wind_mw"].index
    assert day in available and day + timedelta(days=1) not in available


def test_linear_feature_set_drops_exact_linear_combinations():
    cols = feature_columns(exog=True, d1_hourly=True, linear=True)
    assert "resid" not in cols and "p_d1_mean" not in cols and "d_resid" in cols
    assert "resid" in feature_columns(exog=True)
