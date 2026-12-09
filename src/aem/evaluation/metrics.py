"""Métricas de error puntual y test de Diebold-Mariano.

Convenciones
------------
- MAE y RMSE en EUR/MWh.
- sMAPE en %, con ``2|y - f| / (|y| + |f|)``; si ``y = f = 0`` el término vale 0. Es
  inestable con precios cerca de 0 (frecuentes en España a mediodía): solo complemento.
- rMAE = MAE del modelo / MAE del ingenuo de día similar **en los mismos periodos**.
- Diebold-Mariano sobre la pérdida media **diaria** (los errores de un mismo día están
  correlacionados), con varianza HAC de Newey-West (pesos de Bartlett) y ``hac_lags``
  retardos, porque las diferencias de pérdida entre días también están autocorrelacionadas
  (precios persistentes). ``dm_table`` usa 7 por defecto.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


def mae(y: pd.Series | np.ndarray, f: pd.Series | np.ndarray) -> float:
    return float(np.mean(np.abs(np.asarray(y) - np.asarray(f))))


def rmse(y: pd.Series | np.ndarray, f: pd.Series | np.ndarray) -> float:
    return float(np.sqrt(np.mean((np.asarray(y) - np.asarray(f)) ** 2)))


def smape(y: pd.Series | np.ndarray, f: pd.Series | np.ndarray) -> float:
    y, f = np.asarray(y, dtype=float), np.asarray(f, dtype=float)
    den = np.abs(y) + np.abs(f)
    ratio = np.divide(2 * np.abs(y - f), den, out=np.zeros_like(den), where=den > 0)
    return float(100 * np.mean(ratio))


def _normal_sf(z: float) -> float:
    """P(Z > z) para una normal estándar."""
    return 0.5 * math.erfc(z / math.sqrt(2))


def diebold_mariano(
    loss_a: pd.Series, loss_b: pd.Series, hac_lags: int = 0
) -> tuple[float, float]:
    """Test DM de una cola: H1 = el modelo A tiene **menor** pérdida que B.

    ``loss_a`` y ``loss_b`` son pérdidas diarias alineadas por índice (p. ej. MAE de cada
    día). ``hac_lags`` retardos de Newey-West (0 = varianza simple). Devuelve
    ``(estadístico, p-valor)``; un estadístico negativo favorece a A.
    """
    d = (loss_a - loss_b).dropna().to_numpy(dtype=float)
    n = len(d)
    if n < 2:
        return float("nan"), float("nan")
    mean = d.mean()
    dc = d - mean
    var = float(dc @ dc) / n
    for k in range(1, min(hac_lags, n - 1) + 1):
        w = 1 - k / (hac_lags + 1)
        var += 2 * w * float(dc[k:] @ dc[:-k]) / n
    if var <= 0:
        return float("nan"), float("nan")
    stat = mean / math.sqrt(var / n)
    return float(stat), _normal_sf(-stat)


def hourly_mean_deviation(df: pd.DataFrame, col: str) -> pd.Series:
    """Desviación de cada cuarto respecto a la media de su hora UTC (forma intrahoraria)."""
    hour = df["delivery_start_utc"].dt.floor("h")
    return df[col] - df.groupby(hour)[col].transform("mean")


def point_metrics(y: pd.Series, f: pd.Series) -> dict[str, float]:
    return {"mae": mae(y, f), "rmse": rmse(y, f), "smape": smape(y, f), "n": int(len(y))}


def summarize(
    forecasts: pd.DataFrame,
    reference_model: str,
    by: str | None = None,
) -> pd.DataFrame:
    """Tabla de métricas por modelo (y por ``by``: ``"year"`` o ``"month"`` local).

    ``forecasts`` en formato largo: ``delivery_start_utc, delivery_date, model, forecast,
    actual``. Solo se usan los periodos donde **todos** los modelos tienen previsión, para
    que se comparen sobre el mismo conjunto. Añade ``rmae`` frente a ``reference_model``
    y, a 15 min, ``shape_mae`` (error de la desviación respecto a la media horaria).
    """
    wide = forecasts.pivot_table(
        index="delivery_start_utc", columns="model", values="forecast", aggfunc="first"
    ).dropna()
    actual = forecasts.drop_duplicates("delivery_start_utc").set_index("delivery_start_utc")
    actual = actual.loc[wide.index]
    keys = pd.Series("all", index=wide.index)
    if by == "year":
        keys = pd.Series(pd.to_datetime(actual["delivery_date"]).dt.year.astype(str).to_numpy(),
                         index=wide.index)
    elif by == "month":
        keys = pd.Series(
            pd.to_datetime(actual["delivery_date"]).dt.strftime("%Y-%m").to_numpy(),
            index=wide.index,
        )
    elif by is not None:
        raise ValueError(f"by debe ser None, 'year' o 'month', no {by!r}")

    is_qh = (wide.index.to_series().diff().dropna() == pd.Timedelta(minutes=15)).any()
    rows = []
    for key in keys.unique():
        idx = keys.index[keys == key]
        y = actual.loc[idx, "actual"]
        ref_mae = mae(y, wide.loc[idx, reference_model])
        if is_qh:
            frame = pd.DataFrame({"delivery_start_utc": idx, "actual": y.to_numpy()})
            dev_y = hourly_mean_deviation(frame, "actual").to_numpy()
        for model in wide.columns:
            f = wide.loc[idx, model]
            row = {"period": key, "model": model, **point_metrics(y, f)}
            row["rmae"] = row["mae"] / ref_mae if ref_mae > 0 else float("nan")
            if is_qh:
                frame["f"] = f.to_numpy()
                row["shape_mae"] = mae(dev_y, hourly_mean_deviation(frame, "f"))
            rows.append(row)
    return pd.DataFrame(rows)


def daily_losses(forecasts: pd.DataFrame) -> pd.DataFrame:
    """MAE de cada día de entrega por modelo (filas: día, columnas: modelo).

    Como ``summarize``, solo usa los periodos donde todos los modelos tienen previsión,
    para que cada día se compare sobre los mismos periodos.
    """
    n_models = forecasts["model"].nunique()
    ok = forecasts.dropna(subset=["forecast"])
    complete = ok.groupby("delivery_start_utc")["model"].transform("nunique") == n_models
    ok = ok[complete]
    err = ok.assign(abs_err=(ok["forecast"] - ok["actual"]).abs())
    return err.pivot_table(index="delivery_date", columns="model", values="abs_err",
                           aggfunc="mean")


def dm_table(forecasts: pd.DataFrame, reference_model: str, hac_lags: int = 7) -> pd.DataFrame:
    """DM de cada modelo frente a la referencia (H1: el modelo es mejor que la referencia)."""
    losses = daily_losses(forecasts).dropna()
    rows = []
    for model in losses.columns:
        if model == reference_model:
            continue
        stat, p = diebold_mariano(losses[model], losses[reference_model], hac_lags)
        rows.append({"model": model, "vs": reference_model, "dm_stat": stat, "p_value": p,
                     "n_days": len(losses), "hac_lags": hac_lags})
    return pd.DataFrame(rows)


def pinball(y: np.ndarray, q_forecast: np.ndarray, q: float) -> float:
    """Mean pinball (quantile) loss of the ``q`` quantile forecast, in EUR/MWh."""
    diff = np.asarray(y, dtype=float) - np.asarray(q_forecast, dtype=float)
    return float(np.mean(np.maximum(q * diff, (q - 1) * diff)))


def interval_metrics(y: np.ndarray, lo: np.ndarray, hi: np.ndarray, nominal: float
                     ) -> dict[str, float]:
    """Empirical coverage, mean width and Winkler score of a central ``nominal`` interval.

    Winkler = width + (2 / alpha) * distance outside the interval, with
    ``alpha = 1 - nominal``. Lower is better; it rewards narrow intervals only if they
    still cover.
    """
    y, lo, hi = (np.asarray(a, dtype=float) for a in (y, lo, hi))
    alpha = 1 - nominal
    width = hi - lo
    penalty = (2 / alpha) * (np.maximum(lo - y, 0) + np.maximum(y - hi, 0))
    return {"nominal": nominal, "coverage": float(np.mean((y >= lo) & (y <= hi))),
            "mean_width": float(np.mean(width)), "winkler": float(np.mean(width + penalty)),
            "n": int(len(y))}
