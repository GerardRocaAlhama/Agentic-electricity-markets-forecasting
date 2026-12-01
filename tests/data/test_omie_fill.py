"""Relleno de días ausentes de OMIE con precios de ENTSO-E."""

from datetime import date

import pandas as pd
import pytest

from aem.data.omie import COLUMNS, rows_from_entsoe


def entsoe_prices(d: date, res: int, n: int) -> pd.DataFrame:
    start = pd.Timestamp(d).tz_localize("Europe/Madrid").tz_convert("UTC")
    t = pd.date_range(start, periods=n, freq=f"{res}min")
    frames = []
    for zone, base in (("ES", 100.0), ("PT", 90.0), ("FR", 10.0)):
        frames.append(pd.DataFrame({"delivery_start_utc": t, "delivery_date": d,
                                    "resolution_min": res, "zone": zone,
                                    "price_eur_mwh": base + pd.RangeIndex(n)}))
    return pd.concat(frames, ignore_index=True)


def test_fill_quarter_hour_day_from_entsoe():
    d = date(2025, 10, 30)
    out = rows_from_entsoe(entsoe_prices(d, 15, 96), d)
    assert list(out.columns) == COLUMNS
    assert len(out) == 96
    assert out["price_es"].iloc[0] == 100.0 and out["price_pt"].iloc[0] == 90.0
    assert (out["source"] == "entsoe").all()
    assert out["period"].tolist() == list(range(1, 97))


def test_fill_refuses_incomplete_day():
    d = date(2025, 10, 30)
    with pytest.raises(ValueError):
        rows_from_entsoe(entsoe_prices(d, 15, 95), d)


def test_fill_hourly_day_before_qh_switch():
    d = date(2024, 3, 31)  # 23 horas
    out = rows_from_entsoe(entsoe_prices(d, 60, 23), d)
    assert len(out) == 23
