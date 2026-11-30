"""Tests de ENTSO-E: parseo de XML, curvas A03, cambios de hora, UTC y no-fuga."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from aem.data.availability import available_as_of, cutoff_utc
from aem.data.entsoe import ZONES, parse_document, to_dataset

FIX = Path(__file__).parent / "fixtures"


def gl_doc(start: str, end: str, res: str, n: int, *, zone_tag="outBiddingZone_Domain",
           zone=ZONES["ES"], psr: str | None = None, extra_domain: str = "") -> str:
    """Documento GL mínimo con ``n`` puntos consecutivos (valor = posición)."""
    psr_xml = f"<MktPSRType><psrType>{psr}</psrType></MktPSRType>" if psr else ""
    points = "".join(f"<Point><position>{i}</position><quantity>{i}</quantity></Point>"
                     for i in range(1, n + 1))
    return f"""<GL_MarketDocument xmlns="urn:x">
      <TimeSeries><mRID>1</mRID><businessType>A04</businessType>
        <{zone_tag}.mRID>{zone}</{zone_tag}.mRID>{extra_domain}
        <curveType>A01</curveType>{psr_xml}
        <Period><timeInterval><start>{start}</start><end>{end}</end></timeInterval>
          <resolution>{res}</resolution>{points}</Period>
      </TimeSeries></GL_MarketDocument>"""


def test_prices_a03_forward_fill_and_utc():
    long = parse_document((FIX / "entsoe_a44_es_a03.xml").read_bytes())
    df = to_dataset("da_prices", long)
    assert list(df["price_eur_mwh"]) == [50.0, 50.0, 55.5, 55.5]
    assert (df["resolution_min"] == 15).all()
    assert (df["zone"] == "ES").all()
    assert str(df["delivery_start_utc"].dt.tz) == "UTC"
    # 23:00 UTC del 04/11 es medianoche del 05/11 en Madrid
    assert df["delivery_date"].iloc[0] == date(2025, 11, 5)
    # precios del día D: publicados a las 13:00 de Madrid de D-1 (12:00 UTC en invierno)
    assert df["published_at_utc"].iloc[0] == pd.Timestamp("2025-11-04 12:00", tz="UTC")


def test_load_forecast_a01_gap_is_nan_and_published_10h_d_minus_1():
    long = parse_document((FIX / "entsoe_a65_load_forecast.xml").read_bytes())
    df = to_dataset("load_forecast", long)
    assert len(df) == 3
    assert df["load_mw"].iloc[0] == 25000
    assert pd.isna(df["load_mw"].iloc[1])  # A01: punto ausente = hueco, no se rellena
    assert (df["zone"] == "ES").all()
    assert (df["published_at_utc"] == pd.Timestamp("2024-01-14 09:00", tz="UTC")).all()


def test_generation_wide_types_and_consumption():
    long = parse_document((FIX / "entsoe_a75_generation.xml").read_bytes())
    df = to_dataset("generation_actual", long)
    assert len(df) == 2  # una fila por cuarto de hora
    assert list(df["solar_mw"]) == [15000, 15200]
    assert list(df["hydro_pumped_storage_consumption_mw"]) == [3000, 3100]
    assert (df["zone"] == "ES").all()
    # dato real (cota conservadora): 01:00 de Madrid del día siguiente = 23:00 UTC en verano
    assert (df["published_at_utc"] == pd.Timestamp("2025-06-01 23:00", tz="UTC")).all()


def test_prices_keep_only_day_ahead_not_intraday_auctions():
    # ES publica en A44 la subasta diaria (contrato A01) y las IDA (A07, posición 1-3)
    long = parse_document((FIX / "entsoe_a44_es_with_ida.xml").read_bytes())
    assert set(long["contract_type"]) == {"A01", "A07"}
    df = to_dataset("da_prices", long)
    assert len(df) == 4
    assert list(df["price_eur_mwh"]) == [35.01, 30.0, 30.0, 29.07]


def test_acknowledgement_is_empty():
    assert parse_document((FIX / "entsoe_acknowledgement.xml").read_bytes()).empty


def test_flows_direction():
    xml = gl_doc("2024-01-14T23:00Z", "2024-01-15T01:00Z", "PT60M", 2,
                 zone_tag="out_Domain", zone=ZONES["ES"],
                 extra_domain=f"<in_Domain.mRID>{ZONES['FR']}</in_Domain.mRID>")
    df = to_dataset("flows", parse_document(xml))
    assert set(df["from_zone"]) == {"ES"} and set(df["to_zone"]) == {"FR"}
    assert list(df["flow_mw"]) == [1, 2]


def test_autumn_dst_day_100_quarters():
    # 26/10/2025 en Madrid: 25 horas, de 22:00 UTC del 25 a 23:00 UTC del 26
    xml = gl_doc("2025-10-25T22:00Z", "2025-10-26T23:00Z", "PT15M", 100)
    df = to_dataset("load_forecast", parse_document(xml))
    assert len(df) == 100
    assert df["delivery_start_utc"].is_unique
    assert set(df["delivery_date"]) == {date(2025, 10, 26)}
    # 10:00 CEST del 25/10 = 08:00 UTC
    assert (df["published_at_utc"] == pd.Timestamp("2025-10-25 08:00", tz="UTC")).all()


def test_spring_dst_day_23_hours():
    xml = gl_doc("2025-03-29T23:00Z", "2025-03-30T22:00Z", "PT60M", 23)
    df = to_dataset("load_forecast", parse_document(xml))
    assert len(df) == 23
    assert set(df["delivery_date"]) == {date(2025, 3, 30)}


def test_unsupported_resolution_fails():
    xml = gl_doc("2025-01-01T00:00Z", "2025-01-02T00:00Z", "P1D", 1)
    with pytest.raises(ValueError):
        parse_document(xml)


# ------------------------------------------------------------------- no-fuga


def _two_days(dataset: str, psr: str | None = None) -> pd.DataFrame:
    """Días 14 y 15/01/2024 (invierno) a resolución horaria."""
    tag = "inBiddingZone_Domain" if dataset != "load_forecast" else "outBiddingZone_Domain"
    xml = gl_doc("2024-01-13T23:00Z", "2024-01-15T23:00Z", "PT60M", 48, zone_tag=tag,
                 psr=psr)
    return to_dataset(dataset, parse_document(xml))


def test_no_leak_load_forecast_of_d_is_available():
    d = date(2024, 1, 15)
    df = _two_days("load_forecast")
    sel = available_as_of(df, d)
    assert (sel["published_at_utc"] < cutoff_utc(d)).all()
    assert (sel["delivery_date"] == d).sum() == 24  # la de D sí existe a las 12:00 de D-1


def test_no_leak_wind_solar_forecast_of_d_is_not_available():
    d = date(2024, 1, 15)
    sel = available_as_of(_two_days("ws_forecast", psr="B19"), d)
    assert (sel["published_at_utc"] < cutoff_utc(d)).all()
    assert (sel["delivery_date"] == d).sum() == 0  # se publica a las 17:00 de D-1
    assert (sel["delivery_date"] == d - pd.Timedelta(days=1)).sum() == 24
    # Art. 14.2.d: 18:00 de Bruselas de D-1 (17:00 UTC en invierno)
    df = _two_days("ws_forecast", psr="B19")
    assert (df.loc[df["delivery_date"] == d, "published_at_utc"]
            == pd.Timestamp("2024-01-14 17:00", tz="UTC")).all()


@pytest.mark.parametrize("dataset", ["generation_actual", "load_actual", "flows"])
def test_no_leak_actuals_only_up_to_d_minus_2(dataset):
    # Días 13, 14 y 15/01/2024: para D = 15 solo vale el 13 (cota conservadora, los
    # reales de D-1 se revisan después y no se usan hasta verificar el retraso).
    d = date(2024, 1, 15)
    extra = f"<in_Domain.mRID>{ZONES['FR']}</in_Domain.mRID>" if dataset == "flows" else ""
    xml = gl_doc("2024-01-12T23:00Z", "2024-01-15T23:00Z", "PT60M", 72,
                 zone_tag="out_Domain" if dataset == "flows" else "inBiddingZone_Domain",
                 psr="B16" if dataset == "generation_actual" else None, extra_domain=extra)
    df = to_dataset(dataset, parse_document(xml))
    sel = available_as_of(df, d)
    assert (sel["published_at_utc"] < cutoff_utc(d)).all()
    assert set(sel["delivery_date"]) == {date(2024, 1, 13)}
    assert len(sel) == 24


def test_no_leak_prices_of_d_not_available():
    d = date(2025, 11, 5)
    df = to_dataset("da_prices", parse_document((FIX / "entsoe_a44_es_a03.xml").read_bytes()))
    assert available_as_of(df, d).empty
    assert len(available_as_of(df, date(2025, 11, 6))) == 4


def test_incomplete_days_flags_dst_day_with_missing_quarters():
    from aem.data.entsoe import incomplete_days

    xml = gl_doc("2025-10-25T22:00Z", "2025-10-26T23:00Z", "PT15M", 100)
    df = to_dataset("load_actual", parse_document(xml))
    assert incomplete_days(df) == []
    assert incomplete_days(df.iloc[:98]) == [(date(2025, 10, 26), 15, 98)]
