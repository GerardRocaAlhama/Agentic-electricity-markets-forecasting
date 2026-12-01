"""Gráficos estáticos (PNG) de resultados del backtest: previsión vs real y error diario.

Requiere el extra ``viz`` (matplotlib). Colores: real en tinta neutra, modelos con la
paleta categórica en orden fijo (azul, naranja, aguamarina), siempre con leyenda.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
SERIES = ("#257de0", "#f47230", "#00b894")


def _setup():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                         "xtick.color": MUTED, "ytick.color": MUTED})
    return plt


def _finish(fig, ax, title: str, path: Path) -> Path:
    ax.set_title(title, loc="left")
    ax.grid(color=GRID, lw=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, ncol=4, loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    return path


def plot_last_week(forecasts: pd.DataFrame, models: list[str], path: Path, title: str) -> Path:
    """Última semana del test: real frente a los modelos indicados (máx. 3)."""
    plt = _setup()
    last = forecasts["delivery_date"].max()
    week = forecasts[forecasts["delivery_date"] > last - pd.Timedelta(days=7)]
    act = week.drop_duplicates("delivery_start_utc")
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(act["delivery_start_utc"].dt.tz_convert("Europe/Madrid"), act["actual"],
            color=INK, lw=2, label="Real (OMIE ES)")
    for color, model in zip(SERIES, models, strict=False):
        m = week[week["model"] == model]
        ax.plot(m["delivery_start_utc"].dt.tz_convert("Europe/Madrid"), m["forecast"],
                color=color, lw=1.5, label=model)
    ax.set_ylabel("EUR/MWh")
    out = _finish(fig, ax, title, path)
    plt.close(fig)
    return out


def plot_daily_mae(forecasts: pd.DataFrame, models: list[str], path: Path, title: str,
                   window: int = 30) -> Path:
    """MAE diario por modelo con media móvil de ``window`` días."""
    plt = _setup()
    err = forecasts.assign(ae=(forecasts["forecast"] - forecasts["actual"]).abs())
    daily = err.pivot_table(index="delivery_date", columns="model", values="ae", aggfunc="mean")
    daily.index = pd.to_datetime(daily.index)
    fig, ax = plt.subplots(figsize=(11, 4))
    for color, model in zip(SERIES, models, strict=False):
        ax.plot(daily.index, daily[model].rolling(window, min_periods=1).mean(),
                color=color, lw=1.5, label=model)
    ax.set_ylabel(f"MAE diario, media móvil {window} días (EUR/MWh)")
    out = _finish(fig, ax, title, path)
    plt.close(fig)
    return out
