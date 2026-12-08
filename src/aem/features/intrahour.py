"""Variables de la forma intrahoraria: desviación de cada cuarto respecto a la media de su hora.

La forma de un cuarto es ``precio_cuarto - media de los 4 cuartos de su hora``. Se trabaja
con **franjas de reloj de Madrid** (minuto local del día: 0, 15, ..., 1425) para que el
08:15 se compare siempre con el 08:15 aunque haya cambio de hora:

- Día de 25 h: la hora repetida se queda con su primera aparición.
- Día de 23 h: las franjas 02:00-02:45 no existen (NaN).
- Días horarios (antes del 01/10/2025): no tienen forma; no se usan.

Todas las variables de un día D se construyen con días **anteriores** a D (``shift(1)``):
desviación de la misma franja en D-1 y D-7 y su media en los últimos 7 y 28 días. Los NaN
(franja inexistente o sin historia a 15 min) se rellenan con 0, que es "sin forma".
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

MADRID = "Europe/Madrid"
SLOTS = list(range(0, 24 * 60, 15))
DEV_FEATURES = ("dev_d1", "dev_d7", "dev_mean7", "dev_mean28")


def local_slot(ts: pd.Series | pd.DatetimeIndex) -> np.ndarray:
    """Minuto local (Madrid) del día de cada instante UTC."""
    local = pd.DatetimeIndex(ts).tz_convert(MADRID)
    return np.asarray(local.hour * 60 + local.minute)


def quarter_deviations(qh: pd.DataFrame, price_col: str = "price_es") -> pd.DataFrame:
    """Desviación de cada cuarto frente a la media de su hora UTC, solo en días a 15 min.

    Devuelve una tabla día local × franja (``SLOTS``). Un día solo entra si es completo a
    15 min (92/96/100 cuartos): un día parcial daría medias horarias falsas.
    """
    df = qh[["delivery_start_utc", "delivery_date", price_col]].copy()
    step = df.groupby("delivery_date")["delivery_start_utc"].transform(
        lambda s: s.sort_values().diff().min()
    )
    df = df[step == pd.Timedelta(minutes=15)]
    if df.empty:
        return pd.DataFrame(columns=SLOTS, dtype=float)
    hour = df["delivery_start_utc"].dt.floor("h")
    counts = df.groupby(hour)[price_col].transform("size")
    df = df[counts == 4]  # horas completas
    hour = df["delivery_start_utc"].dt.floor("h")
    df = df.assign(
        dev=df[price_col] - df.groupby(hour)[price_col].transform("mean"),
        slot=local_slot(df["delivery_start_utc"]),
    )
    df = df.sort_values("delivery_start_utc").drop_duplicates(["delivery_date", "slot"])
    table = df.pivot(index="delivery_date", columns="slot", values="dev").reindex(columns=SLOTS)
    return table.sort_index()


def deviation_features(dev_table: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Variables por día (filas) y franja (columnas), usando solo días anteriores a cada fila.

    El índice se extiende un día más allá del último día con datos, para poder pedir las
    variables del día siguiente (el día a predecir).
    """
    if dev_table.empty:
        return {name: dev_table.copy() for name in DEV_FEATURES}
    start, end = dev_table.index.min(), dev_table.index.max()
    days = pd.date_range(start, pd.Timestamp(end) + pd.Timedelta(days=1), freq="D").date
    full = dev_table.reindex(days)
    past = full.shift(1)  # fila D = día D-1
    return {
        "dev_d1": past,
        "dev_d7": full.shift(7),
        "dev_mean7": past.rolling(7, min_periods=1).mean(),
        "dev_mean28": past.rolling(28, min_periods=1).mean(),
    }


def level_slope(level: pd.Series) -> pd.Series:
    """Pendiente de la previsión horaria de un día: (L[h+1] - L[h-1]) / 2.

    En la primera y la última hora del día se usa la diferencia hacia un lado, para no
    mirar al día siguiente (D+1). ``level`` va indexada por inicio de hora UTC.
    """
    values = level.sort_index().to_numpy(dtype=float)
    if len(values) < 2:
        return pd.Series(0.0, index=level.sort_index().index)
    slope = np.empty_like(values)
    slope[1:-1] = (values[2:] - values[:-2]) / 2
    slope[0] = values[1] - values[0]
    slope[-1] = values[-1] - values[-2]
    return pd.Series(slope, index=level.sort_index().index)


def features_for_day(
    feats: dict[str, pd.DataFrame], day: date, target_utc: pd.DatetimeIndex, level: pd.Series
) -> pd.DataFrame:
    """Matriz de variables de los periodos ``target_utc`` del día ``day``.

    Columnas: ``DEV_FEATURES``, ``slope`` (de la hora UTC del cuarto) y ``position``
    (0-3, cuarto dentro de la hora).
    """
    slots = local_slot(target_utc)
    out = pd.DataFrame(index=target_utc)
    for name in DEV_FEATURES:
        table = feats[name]
        row = table.loc[day] if day in table.index else pd.Series(np.nan, index=SLOTS)
        out[name] = row.reindex(slots).to_numpy()
    out = out.fillna(0.0)
    slope = level_slope(level)
    out["slope"] = slope.reindex(target_utc.floor("h")).to_numpy()
    out["position"] = (target_utc.minute // 15).to_numpy()
    return out
