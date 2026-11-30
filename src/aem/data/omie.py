"""Ingesta de precios day-ahead de OMIE (mercado diario MIBEL, España y Portugal).

Fuente: ficheros públicos ``marginalpdbc`` de OMIE, sin token.

* Un fichero por día de entrega: ``marginalpdbc_YYYYMMDD.1``.
* Un zip por año (más rápido para el histórico): ``marginalpdbc_YYYY.zip``.

Formato de cada fichero (texto, separado por ``;``)::

    MARGINALPDBC;
    2024;01;15;1;80.00;80.00;
    2024;01;15;2;75.10;75.10;
    ...
    *

Columnas: año; mes; día; periodo; precio Portugal; precio España (EUR/MWh).

* Hasta el 30/09/2025 el periodo es horario: 24 periodos (23 o 25 en cambio de hora).
* Desde el 01/10/2025 es cuartohorario: 96 periodos (92 o 100 en cambio de hora).

Convenciones del proyecto: todo se guarda en UTC (``delivery_start_utc``) y la hora
local solo se usa para mostrar. Los crudos se guardan sin tocar en ``data/raw`` y la
limpieza se hace en un paso aparte (``parse_marginalpdbc``).
"""

from __future__ import annotations

import argparse
import io
import logging
import time
import zipfile
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

log = logging.getLogger(__name__)

MADRID = ZoneInfo("Europe/Madrid")
BASE_URL = "https://www.omie.es/es/file-download"
QH_START = date(2025, 10, 1)  # primer día de entrega a 15 minutos

ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = ROOT / "data" / "raw" / "omie" / "marginalpdbc"
PROCESSED_QH = ROOT / "data" / "processed" / "omie_da_prices.parquet"
PROCESSED_H = ROOT / "data" / "processed" / "omie_da_prices_hourly.parquet"

# Nombre genérico: no enviamos datos personales a servicios externos.
HEADERS = {"User-Agent": "aem-research/0.1 (+python-requests)"}

COLUMNS = [
    "delivery_start_utc",
    "delivery_end_utc",
    "delivery_date",
    "period",
    "resolution_min",
    "price_es",
    "price_pt",
    "source",  # "omie" o "entsoe" (relleno de huecos, ver fill_gaps_from_entsoe)
]


# --------------------------------------------------------------------------- URLs


def day_url(d: date, version: int = 1) -> str:
    return f"{BASE_URL}?parents%5B0%5D=marginalpdbc&filename=marginalpdbc_{d:%Y%m%d}.{version}"


def year_url(year: int) -> str:
    return f"{BASE_URL}?parents%5B0%5D=marginalpdbc&filename=marginalpdbc_{year}.zip"


# ----------------------------------------------------------------------- descarga


def _get(session: requests.Session, url: str, retries: int = 3) -> bytes | None:
    """GET con reintentos. Devuelve None si OMIE no tiene el fichero."""
    for attempt in range(1, retries + 1):
        try:
            r = session.get(url, headers=HEADERS, timeout=60)
        except requests.RequestException as exc:
            log.warning("Error de red en %s (%s), intento %d", url, exc, attempt)
            time.sleep(2**attempt)
            continue
        if r.status_code == 404:
            return None
        if r.status_code >= 500:
            time.sleep(2**attempt)
            continue
        r.raise_for_status()
        body = r.content
        # OMIE devuelve una página HTML cuando el fichero no existe.
        if body.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
            return None
        return body
    raise RuntimeError(f"No se pudo descargar {url} tras {retries} intentos")


# OMIE publica .1; .2, .3 aparecen si hay revisión y la más alta es la buena.
# Verificado: del 30/10/2025 solo existe la .3 (ver docs/decisions.md).
VERSIONS = (3, 2, 1)


def raw_path(d: date, version: int = 1) -> Path:
    """El nombre del crudo conserva la versión de OMIE."""
    return RAW_DIR / f"{d:%Y}" / f"marginalpdbc_{d:%Y%m%d}.{version}"


def existing_raw(d: date) -> Path | None:
    """Crudo ya descargado del día, en su versión más alta."""
    for version in VERSIONS:
        if raw_path(d, version).exists():
            return raw_path(d, version)
    return None


def download_day(d: date, session: requests.Session, overwrite: bool = False) -> Path | None:
    """Descarga la versión más alta publicada de un día y la guarda sin tocar."""
    have = existing_raw(d)
    if have is not None and not overwrite:
        return have
    for version in VERSIONS:
        body = _get(session, day_url(d, version))
        if body is not None:
            path = raw_path(d, version)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            return path
    log.info("OMIE aún no tiene %s", d)
    return None


def download_year_zip(year: int, session: requests.Session) -> int:
    """Descarga el zip anual y extrae cada día a data/raw. Devuelve nº de ficheros."""
    body = _get(session, year_url(year))
    if body is None:
        return 0
    n = 0
    with zipfile.ZipFile(io.BytesIO(body)) as zf:
        for name in zf.namelist():
            stem = Path(name).name
            if not stem.startswith("marginalpdbc_"):
                continue
            d = datetime.strptime(stem.split("_")[1][:8], "%Y%m%d").date()
            suffix = stem.rsplit(".", 1)[-1]
            path = raw_path(d, int(suffix) if suffix.isdigit() else 1)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(zf.read(name))
            n += 1
    return n


def download_range(start: date, end: date, use_zips: bool = True, overwrite: bool = False) -> None:
    """Descarga todos los días entre start y end (incluidos)."""
    session = requests.Session()
    today = date.today()
    years_done: set[int] = set()
    if use_zips:
        for year in range(start.year, end.year + 1):
            if year >= today.year:
                continue  # el año en curso no tiene zip completo
            year_days = _days(date(year, 1, 1), date(year, 12, 31))
            if all(existing_raw(d) is not None for d in year_days):
                years_done.add(year)
                continue
            n = download_year_zip(year, session)
            log.info("Zip %d: %d ficheros", year, n)
            if n >= 365:
                years_done.add(year)
    for d in _days(start, end):
        if d.year in years_done:
            continue
        if download_day(d, session, overwrite=overwrite) is not None:
            time.sleep(0.3)  # educados con el servidor de OMIE


def _days(start: date, end: date) -> Iterable[date]:
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


# ------------------------------------------------------------------------- parseo


def _to_float(s: str) -> float:
    return float(s.strip().replace(",", "."))


def _local_day_bounds_utc(d: date) -> tuple[datetime, datetime]:
    start = datetime(d.year, d.month, d.day, tzinfo=MADRID).astimezone(UTC)
    nxt = d + timedelta(days=1)
    end = datetime(nxt.year, nxt.month, nxt.day, tzinfo=MADRID).astimezone(UTC)
    return start, end


def parse_marginalpdbc(text: str) -> pd.DataFrame:
    """Convierte el texto de un fichero marginalpdbc en un DataFrame en UTC.

    Detecta la resolución (60 o 15 min) a partir del número de periodos y comprueba
    que cuadra con la duración del día local (23, 24 o 25 horas).
    """
    rows: list[tuple[date, int, float, float]] = []
    for line in text.splitlines():
        parts = [p for p in line.strip().split(";") if p.strip() != ""]
        if len(parts) < 6 or not parts[0].strip().isdigit():
            continue  # cabecera "MARGINALPDBC", fin "*", líneas vacías
        y, m, dd, period = (int(p) for p in parts[:4])
        price_pt, price_es = _to_float(parts[4]), _to_float(parts[5])
        rows.append((date(y, m, dd), period, price_es, price_pt))

    if not rows:
        return pd.DataFrame(columns=COLUMNS)

    out = []
    for d in sorted({r[0] for r in rows}):
        day_rows = sorted((r for r in rows if r[0] == d), key=lambda r: r[1])
        n = len(day_rows)
        start_utc, end_utc = _local_day_bounds_utc(d)
        day_minutes = int((end_utc - start_utc).total_seconds() // 60)
        if day_minutes % n != 0 or (day_minutes // n) not in (15, 60):
            raise ValueError(f"{d}: {n} periodos no cuadran con un día de {day_minutes} min")
        res = day_minutes // n
        periods = [r[1] for r in day_rows]
        if periods != list(range(1, n + 1)):
            raise ValueError(f"{d}: periodos no consecutivos {periods[:5]}...")
        for _, period, price_es, price_pt in day_rows:
            t0 = start_utc + timedelta(minutes=res * (period - 1))
            out.append((t0, t0 + timedelta(minutes=res), d, period, res, price_es, price_pt,
                        "omie"))

    df = pd.DataFrame(out, columns=COLUMNS)
    for c in ("delivery_start_utc", "delivery_end_utc"):
        df[c] = pd.to_datetime(df[c], utc=True)
    df["delivery_date"] = pd.to_datetime(df["delivery_date"]).dt.date
    return df


def read_raw(path: Path) -> pd.DataFrame:
    return parse_marginalpdbc(path.read_bytes().decode("latin-1"))


# --------------------------------------------------------------------- procesado


def to_hourly(df: pd.DataFrame) -> pd.DataFrame:
    """Serie horaria continua: media de los cuartos de hora (o el valor horario)."""
    if df.empty:
        return df
    hourly = (
        df.assign(hour_utc=df["delivery_start_utc"].dt.floor("h"))
        .groupby("hour_utc", as_index=False)
        .agg(price_es=("price_es", "mean"), price_pt=("price_pt", "mean"),
             n_periods=("period", "size"), resolution_min=("resolution_min", "min"))
        .rename(columns={"hour_utc": "delivery_start_utc"})
    )
    return hourly


def latest_versions(paths: Iterable[Path]) -> list[Path]:
    """Un crudo por día: el de versión más alta."""
    best: dict[str, tuple[int, Path]] = {}
    for path in paths:
        day, _, version = path.name.rpartition(".")
        if not version.isdigit():
            continue
        if day not in best or int(version) > best[day][0]:
            best[day] = (int(version), path)
    return [best[k][1] for k in sorted(best)]


def build_processed(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """Lee todos los crudos y escribe los parquets procesados."""
    files = latest_versions(raw_dir.rglob("marginalpdbc_*.[0-9]"))
    if not files:
        raise FileNotFoundError(f"No hay ficheros en {raw_dir}")
    frames = [read_raw(f) for f in files]
    df = pd.concat(frames, ignore_index=True)
    df = merge_with_existing(df)
    PROCESSED_QH.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(PROCESSED_QH, index=False)
    to_hourly(df).to_parquet(PROCESSED_H, index=False)
    log.info("Guardado %s (%d filas, %s a %s)", PROCESSED_QH.name, len(df),
             df["delivery_date"].min(), df["delivery_date"].max())
    return df


def merge_with_existing(new: pd.DataFrame) -> pd.DataFrame:
    """Une con el parquet ya procesado (así el pipeline diario no necesita los crudos)."""
    if PROCESSED_QH.exists():
        old = pd.read_parquet(PROCESSED_QH)
        new = pd.concat([old, new], ignore_index=True)
    if "source" not in new.columns:
        new["source"] = "omie"
    new["source"] = new["source"].fillna("omie")
    new = (
        new.drop_duplicates(subset=["delivery_start_utc", "resolution_min"], keep="last")
        .sort_values("delivery_start_utc")
        .reset_index(drop=True)
    )
    return new


def rows_from_entsoe(prices: pd.DataFrame, d: date) -> pd.DataFrame:
    """Filas con el esquema de OMIE para el día ``d`` a partir de precios de ENTSO-E.

    ``prices`` es ``data/processed/entsoe_da_prices/`` (solo subasta diaria). ES y PT
    salen de la misma subasta (MIBEL), así que ENTSO-E publica el mismo resultado que OMIE.
    Se usa la resolución oficial del día (60 min antes del 01/10/2025, 15 min desde entonces).
    """
    res = 15 if d >= QH_START else 60
    sel = prices[(prices["delivery_date"] == d) & (prices["resolution_min"] == res)]
    wide = sel.pivot(index="delivery_start_utc", columns="zone", values="price_eur_mwh")
    start_utc, end_utc = _local_day_bounds_utc(d)
    expected = pd.date_range(start_utc, end_utc, freq=f"{res}min", inclusive="left")
    if not {"ES", "PT"} <= set(wide.columns) or len(wide) != len(expected) \
            or not (wide.index == expected).all() or wide[["ES", "PT"]].isna().any().any():
        raise ValueError(f"{d}: ENTSO-E no tiene el día completo de ES y PT a {res} min")
    out = pd.DataFrame({
        "delivery_start_utc": expected,
        "delivery_end_utc": expected + pd.Timedelta(minutes=res),
        "delivery_date": d,
        "period": range(1, len(expected) + 1),
        "resolution_min": res,
        "price_es": wide["ES"].to_numpy(),
        "price_pt": wide["PT"].to_numpy(),
        "source": "entsoe",
    })
    return out[COLUMNS]


def missing_days(df: pd.DataFrame) -> list[date]:
    per_day = set(df["delivery_date"])
    days = pd.date_range(min(per_day), max(per_day), freq="D").date
    return sorted(set(days) - per_day)


def fill_gaps_from_entsoe(prices_path: Path) -> list[date]:
    """Rellena con ENTSO-E los días que faltan en OMIE y reescribe los parquets."""
    prices = pd.read_parquet(prices_path)
    filled, frames = [], []
    for d in missing_days(pd.read_parquet(PROCESSED_QH)):
        try:
            frames.append(rows_from_entsoe(prices, d))
        except ValueError as exc:
            log.warning("%s", exc)
            continue
        filled.append(d)
    if filled:
        # Un fichero de OMIE que llegue después sustituye al relleno (keep="last").
        df = merge_with_existing(pd.concat(frames, ignore_index=True))
        df.to_parquet(PROCESSED_QH, index=False)
        to_hourly(df).to_parquet(PROCESSED_H, index=False)
    return filled


def check_quality(df: pd.DataFrame) -> list[str]:
    """Comprobaciones básicas; devuelve una lista de avisos legibles."""
    issues = []
    per_day = df.groupby("delivery_date")["period"].size()
    days = pd.date_range(per_day.index.min(), per_day.index.max(), freq="D").date
    missing = sorted(set(days) - set(per_day.index))
    if missing:
        issues.append(f"{len(missing)} días sin datos, p. ej. {missing[:5]}")
    pre = df[df["delivery_date"] < QH_START]
    post = df[df["delivery_date"] >= QH_START]
    if (pre["resolution_min"] != 60).any():
        issues.append("Hay periodos no horarios antes del 01/10/2025")
    if (post["resolution_min"] != 15).any():
        issues.append("Hay periodos no cuartohorarios desde el 01/10/2025")
    if df["price_es"].isna().any():
        issues.append("Hay precios ES vacíos")
    out_of_range = df[(df["price_es"] < -500) | (df["price_es"] > 4000)]
    if len(out_of_range):
        issues.append(f"{len(out_of_range)} precios fuera de los límites de la subasta")
    return issues


# -------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="aem-omie", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("backfill", help="descarga el histórico")
    b.add_argument("--start", default="2019-01-01")
    b.add_argument("--end", default=None, help="por defecto, mañana")
    b.add_argument("--no-zips", action="store_true", help="solo ficheros diarios")

    u = sub.add_parser("update", help="descarga los últimos N días + mañana")
    u.add_argument("--days", type=int, default=7)

    sub.add_parser("rebuild", help="regenera los parquets a partir de data/raw")
    sub.add_parser("check", help="comprueba la calidad del parquet procesado")
    sub.add_parser("fill-gaps", help="rellena días ausentes con precios de ENTSO-E")

    a = p.parse_args(argv)
    tomorrow = date.today() + timedelta(days=1)

    if a.cmd == "backfill":
        end = date.fromisoformat(a.end) if a.end else tomorrow
        download_range(date.fromisoformat(a.start), end, use_zips=not a.no_zips)
        build_processed()
    elif a.cmd == "update":
        # overwrite=True: vuelve a bajar los últimos días por si OMIE publicó una revisión
        session = requests.Session()
        for d in _days(tomorrow - timedelta(days=a.days), tomorrow):
            download_day(d, session, overwrite=True)
        build_processed()
    elif a.cmd == "rebuild":
        build_processed()
    elif a.cmd == "fill-gaps":
        prices = ROOT / "data" / "processed" / "entsoe_da_prices"
        log.info("Días rellenados con ENTSO-E: %s", fill_gaps_from_entsoe(prices))

    if a.cmd in ("backfill", "update", "check", "fill-gaps"):
        df = pd.read_parquet(PROCESSED_QH)
        issues = check_quality(df)
        for msg in issues:
            log.warning("Calidad: %s", msg)
        log.info("Último día disponible: %s", df["delivery_date"].max())


if __name__ == "__main__":
    main()
