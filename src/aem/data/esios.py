"""ESIOS (Red Eléctrica): previsiones de demanda, eólica y solar de España. **Esqueleto.**

Pendiente del token personal (se pide gratis por email a REE). Cuando llegue:

1. Guardarlo como ``ESIOS_API_KEY`` en ``.env`` y en GitHub Secrets.
2. Verificar con una descarga real los indicadores de ``INDICATORS`` (los ids son
   candidatos, **no verificados**) y su hora de publicación. ESIOS da un histórico de
   valores, pero hay que comprobar si guarda la versión que existía a las 12:00 de D-1.
3. Completar ``parse_indicator`` y los tests en ``tests/data/test_esios.py`` siguiendo
   ``entsoe.py`` como modelo.

Por qué interesa aunque ya esté ENTSO-E: ENTSO-E publica la previsión eólica y solar de
D a las 17:00 de D-1 (después del cierre), así que no sirve para el día D. REE publica
sus previsiones de D+1 antes en ESIOS.
"""

from __future__ import annotations

import os
from datetime import datetime

import requests

API_URL = "https://api.esios.ree.es/indicators/{indicator_id}"
TOKEN_ENV = "ESIOS_API_KEY"

# Candidatos, sin verificar (ver docstring).
INDICATORS: dict[str, int] = {
    "demand_forecast_d1": 460,
    "wind_forecast_d1": 541,
    "solar_pv_forecast_d1": 542,
}


class MissingTokenError(RuntimeError):
    pass


def _token() -> str:
    try:
        return os.environ[TOKEN_ENV]
    except KeyError:
        raise MissingTokenError(f"Falta la variable de entorno {TOKEN_ENV}") from None


def fetch_indicator(indicator_id: int, start: datetime, end: datetime,
                    session: requests.Session | None = None) -> bytes:
    """Descarga el JSON crudo de un indicador. El token va en cabecera, nunca en la URL."""
    session = session or requests.Session()
    headers = {
        "Accept": "application/json; application/vnd.esios-api-v1+json",
        "Content-Type": "application/json",
        "x-api-key": _token(),
    }
    params = {"start_date": start.isoformat(), "end_date": end.isoformat()}
    r = session.get(API_URL.format(indicator_id=indicator_id), params=params,
                    headers=headers, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"ESIOS respondió {r.status_code} al indicador {indicator_id}")
    return r.content


def parse_indicator(raw: bytes):  # pragma: no cover - pendiente del token
    raise NotImplementedError("Pendiente: verificar el formato real cuando llegue el token")
