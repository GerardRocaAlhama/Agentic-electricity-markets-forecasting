"""Previsión meteorológica histórica de Open-Meteo (API Previous Runs, sin token).

Por qué esta API y no otra:

* La API de archivo (reanálisis ERA5) y la Historical Forecast API dan valores que no
  existían a las 12:00 de D-1 (reanálisis = datos reales; la histórica une las primeras
  horas de cada pasada). Usarlas en el backtest sería una fuga.
* La API Previous Runs guarda, para cada hora válida, el valor que se predijo ``N`` días
  antes (``<variable>_previous_dayN``: "predicted 24 hours before valid time" para N=1,
  48 h para N=2…). La mayoría de modelos están archivados desde enero de 2024.

Hora de publicación (cota superior): la pasada que da ``previous_dayN`` para la hora
``t`` se inició como muy tarde en ``t - 24·N h``, y el modelo tarda ``MODEL_DELAY_H``
horas en estar disponible. Así ``published_at_utc = t - 24·N h + MODEL_DELAY_H``.
Con N=2 toda la hora del día D queda antes del cierre de D-1; con N=1 solo las primeras
horas del día. Pendiente de verificar con datos reales (ver ``docs/decisions.md``).

Convención temporal: ``delivery_start_utc`` es la marca de tiempo de Open-Meteo en UTC.
Temperatura, viento y nubosidad son instantáneos; ``shortwave_radiation`` es la media de
la hora **anterior** a esa marca.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests
import yaml

log = logging.getLogger(__name__)

API_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
HEADERS = {"User-Agent": "aem-research/0.1 (+python-requests)"}

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "configs" / "es.yaml"
RAW_DIR = ROOT / "data" / "raw" / "meteo"
PROCESSED = ROOT / "data" / "processed" / "meteo_forecast.parquet"

VARIABLES = ("temperature_2m", "wind_speed_100m", "shortwave_radiation", "cloud_cover")
UNITS = {"temperature_2m": "°C", "wind_speed_100m": "m/s", "shortwave_radiation": "W/m²",
         "cloud_cover": "%"}
LEAD_DAYS = (1, 2)
MODEL = "ecmwf_ifs025"
MODEL_DELAY_H = 10  # pasada disponible como muy tarde 10 h después de su inicio
ARCHIVE_START = date(2024, 1, 1)

COLUMNS = ["delivery_start_utc", "location", "lead_days", *VARIABLES, "model",
           "published_at_utc"]


def load_locations(config: Path = CONFIG) -> dict[str, tuple[float, float]]:
    """Puntos de ``sources.meteo.locations`` en la config de la zona."""
    cfg = yaml.safe_load(config.read_text())
    locs = cfg["sources"]["meteo"]["locations"]
    return {name: (float(v["lat"]), float(v["lon"])) for name, v in locs.items()}


# ---------------------------------------------------------------------- descarga


def request_params(locations: dict[str, tuple[float, float]], start: date, end: date,
                   model: str = MODEL) -> dict[str, str]:
    hourly = [f"{v}_previous_day{n}" for v in VARIABLES for n in LEAD_DAYS]
    return {
        "latitude": ",".join(f"{lat:.4f}" for lat, _ in locations.values()),
        "longitude": ",".join(f"{lon:.4f}" for _, lon in locations.values()),
        "hourly": ",".join(hourly),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "models": model,
        "timezone": "GMT",
        "wind_speed_unit": "ms",
    }


def raw_path(start: date, end: date) -> Path:
    return RAW_DIR / f"{start:%Y}" / f"previous_runs_{start:%Y%m%d}_{end:%Y%m%d}.json"


def download(start: date, end: date, session: requests.Session, retries: int = 4) -> Path:
    """Descarga un tramo de fechas (todas las ubicaciones) y guarda el JSON sin tocar."""
    locations = load_locations()
    params = request_params(locations, start, end)
    for attempt in range(1, retries + 1):
        try:
            r = session.get(API_URL, params=params, headers=HEADERS, timeout=120)
        except requests.RequestException as exc:
            log.warning("Error de red (%s), intento %d", type(exc).__name__, attempt)
            time.sleep(2**attempt)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(10 * attempt)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"Open-Meteo respondió {r.status_code}: {r.text[:300]}")
        payload = {"locations": list(locations), "response": r.json()}
        path = raw_path(start, end)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload))
        return path
    raise RuntimeError(f"Open-Meteo no respondió tras {retries} intentos ({start}–{end})")


def _chunks(start: date, end: date, days: int = 31) -> Iterable[tuple[date, date]]:
    d = start
    while d <= end:
        e = min(d + timedelta(days=days - 1), end)
        yield d, e
        d = e + timedelta(days=1)


def download_range(start: date, end: date) -> None:
    session = requests.Session()
    for s, e in _chunks(start, end):
        download(s, e, session)
        time.sleep(1.0)  # API gratuita: pocas peticiones y espaciadas


# ------------------------------------------------------------------------ parseo


def parse_response(payload: dict, model: str = MODEL) -> pd.DataFrame:
    """JSON guardado por ``download`` → DataFrame (una fila por hora, punto y antelación).

    Función pura. ``payload`` lleva ``locations`` (nombres en el orden pedido) y
    ``response`` (un objeto o una lista, una entrada por punto).
    """
    resp = payload["response"]
    resp = resp if isinstance(resp, list) else [resp]
    names = payload["locations"]
    if len(resp) != len(names):
        raise ValueError(f"{len(resp)} respuestas para {len(names)} ubicaciones")
    frames = []
    for name, item in zip(names, resp, strict=True):
        hourly = item["hourly"]
        if item.get("utc_offset_seconds", 0) != 0:
            raise ValueError("La respuesta no está en UTC (timezone=GMT)")
        times = pd.to_datetime(hourly["time"]).tz_localize("UTC")
        for n in LEAD_DAYS:
            df = pd.DataFrame({"delivery_start_utc": times, "location": name, "lead_days": n})
            for v in VARIABLES:
                df[v] = pd.to_numeric(pd.Series(hourly.get(f"{v}_previous_day{n}",
                                                            [None] * len(times))),
                                      errors="coerce").to_numpy(dtype=float)
            frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    out = out.dropna(subset=list(VARIABLES), how="all")
    out["model"] = model
    out["published_at_utc"] = published_at(out["delivery_start_utc"], out["lead_days"])
    return out[COLUMNS].reset_index(drop=True)


def published_at(valid: pd.Series, lead_days: pd.Series) -> pd.Series:
    """Cota superior de la hora de publicación (ver docstring del módulo)."""
    return valid - pd.to_timedelta(24 * lead_days, unit="h") + pd.Timedelta(hours=MODEL_DELAY_H)


# --------------------------------------------------------------------- procesado


def build_processed(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    files = sorted(raw_dir.rglob("previous_runs_*.json"))
    frames = [parse_response(json.loads(f.read_text())) for f in files]
    if PROCESSED.exists():
        frames.insert(0, pd.read_parquet(PROCESSED))
    if not frames:
        raise FileNotFoundError(f"No hay datos en {raw_dir}")
    df = (
        pd.concat(frames, ignore_index=True)
        .drop_duplicates(subset=["delivery_start_utc", "location", "lead_days", "model"],
                         keep="last")
        .sort_values(["location", "lead_days", "delivery_start_utc"])
        .reset_index(drop=True)
    )
    PROCESSED.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(PROCESSED, index=False)
    log.info("Guardado %s (%d filas, %s a %s)", PROCESSED.name, len(df),
             df["delivery_start_utc"].min(), df["delivery_start_utc"].max())
    return df


def check_quality(df: pd.DataFrame) -> list[str]:
    issues = []
    for (loc, n), g in df.groupby(["location", "lead_days"]):
        full = pd.date_range(g["delivery_start_utc"].min(), g["delivery_start_utc"].max(),
                             freq="h")
        missing = len(full) - g["delivery_start_utc"].nunique()
        if missing:
            issues.append(f"{loc} día-{n}: faltan {missing} horas")
        n_nan = int(g[list(VARIABLES)].isna().sum().sum())
        if n_nan:
            issues.append(f"{loc} día-{n}: {n_nan} valores vacíos")
    return issues


# -------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="aem-meteo", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backfill", help="descarga el histórico disponible")
    b.add_argument("--start", default=ARCHIVE_START.isoformat())
    b.add_argument("--end", default=None, help="por defecto, pasado mañana")
    u = sub.add_parser("update", help="últimos N días + los dos próximos")
    u.add_argument("--days", type=int, default=7)
    sub.add_parser("rebuild", help="regenera el parquet desde data/raw")
    a = p.parse_args(argv)

    # previous_day2 de mañana y pasado ya existe hoy: lo pedimos para operar en vivo.
    horizon = date.today() + timedelta(days=2)
    if a.cmd == "backfill":
        end = date.fromisoformat(a.end) if a.end else horizon
        download_range(date.fromisoformat(a.start), end)
    elif a.cmd == "update":
        download_range(date.today() - timedelta(days=a.days), horizon)
    df = build_processed()
    for msg in check_quality(df):
        log.warning("Calidad: %s", msg)


if __name__ == "__main__":
    main()
