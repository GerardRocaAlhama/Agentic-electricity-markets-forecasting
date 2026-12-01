"""Ejecuta el backtest de los ingenuos y escribe resultados en ``results/naive/``.

Uso::

    python -m aem.evaluation.run_naive            # 15 min y horario, periodos por defecto
    python -m aem.evaluation.run_naive --only qh

Periodos (acordados con el humano el 01/12/2026, ver ``docs/decisions.md``):

- 15 min: 2025-12-01 a 2026-11-30 (12 meses de test, tras ~8 semanas de datos a 15 min).
- Horario: todo el histórico desde 2019-01-08 (los ingenuos no se entrenan), con tabla por
  año. El test "oficial" para comparar con LEAR es desde 2024-01-01; 2023 queda para
  validación y 2022 como prueba de estrés.

Cada carpeta lleva ``forecasts.parquet``, ``metrics_*.csv`` (``metrics_test.csv`` solo
con el test oficial), ``dm.csv`` (sobre el test oficial),
``metadata.json`` (commit, periodo, config) y gráficos ``.png``.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import yaml

from aem.evaluation.backtest import add_local_delivery_date, run_backtest
from aem.evaluation.metrics import dm_table, summarize
from aem.models.naive import default_naive_models

REFERENCE = "naive_similar_day"
PERIODS = {
    "qh": (date(2025, 12, 1), date(2026, 11, 30)),
    "hourly": (date(2019, 1, 8), date(2026, 11, 30)),
}
#: Inicio del test "oficial" (el que se compara con LEAR); antes es validación/estrés.
TEST_FROM = {"qh": date(2025, 12, 1), "hourly": date(2024, 1, 1)}


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                             check=True)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def load_prices(config: dict, resolution: str) -> pd.DataFrame:
    """Precios OMIE a 15 min (``qh``, solo desde ``qh_start``) u horarios (``hourly``)."""
    path = Path(config["sources"]["omie"]["processed"])
    if resolution == "hourly":
        prices = pd.read_parquet(path.with_name(path.stem + "_hourly.parquet"))
        return add_local_delivery_date(prices)
    prices = pd.read_parquet(path)
    return prices  # incluye el histórico horario: la referencia D-7 de oct-2025 lo necesita


def plot_results(forecasts: pd.DataFrame, out_dir: Path, title: str) -> list[Path]:
    """Semana de ejemplo (previsión vs real) y MAE diario. PNG estático."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted, grid = "#191919", "#666666", "#e5e5e5"
    colors = {REFERENCE: "#257de0", "naive_d1": "#f47230", "naive_d7": "#00b894"}
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": muted, "axes.labelcolor": ink,
                         "xtick.color": muted, "ytick.color": muted})
    paths = []

    # 1) Última semana completa del test: real frente al ingenuo de referencia.
    last = forecasts["delivery_date"].max()
    week = forecasts[forecasts["delivery_date"] > last - pd.Timedelta(days=7)]
    fig, ax = plt.subplots(figsize=(11, 4))
    act = week.drop_duplicates("delivery_start_utc")
    local = act["delivery_start_utc"].dt.tz_convert("Europe/Madrid")
    ax.plot(local, act["actual"], color=ink, lw=2, label="Real (OMIE ES)")
    for model in [REFERENCE, "naive_d7"]:
        m = week[week["model"] == model]
        ax.plot(m["delivery_start_utc"].dt.tz_convert("Europe/Madrid"), m["forecast"],
                color=colors[model], lw=1.5, label=model)
    ax.set_ylabel("EUR/MWh")
    ax.set_title(f"{title}: previsión vs real, última semana del test", loc="left")
    ax.grid(color=grid, lw=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, ncol=3, loc="upper left")
    fig.tight_layout()
    p = out_dir / "forecast_vs_actual_last_week.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    paths.append(p)

    # 2) MAE diario de cada ingenuo (media móvil de 7 días para leer la tendencia).
    err = forecasts.assign(ae=(forecasts["forecast"] - forecasts["actual"]).abs())
    daily = err.pivot_table(index="delivery_date", columns="model", values="ae", aggfunc="mean")
    daily.index = pd.to_datetime(daily.index)
    window = 7 if len(daily) <= 400 else 30
    fig, ax = plt.subplots(figsize=(11, 4))
    for model in [REFERENCE, "naive_d1", "naive_d7"]:
        if model in daily:
            ax.plot(daily.index, daily[model].rolling(window, min_periods=1).mean(),
                    color=colors[model], lw=1.5, label=model)
    ax.set_ylabel(f"MAE diario, media móvil {window} días (EUR/MWh)")
    ax.set_title(f"{title}: error diario de los ingenuos", loc="left")
    ax.grid(color=grid, lw=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, ncol=3, loc="upper left")
    fig.tight_layout()
    p = out_dir / "daily_mae.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    paths.append(p)
    return paths


def run(resolution: str, config_path: Path, results_dir: Path, plots: bool = True) -> Path:
    config = yaml.safe_load(config_path.read_text())
    start, end = PERIODS[resolution]
    prices = load_prices(config, resolution)
    forecasts = run_backtest(prices, default_naive_models(config["target"]), start, end,
                             price_col=config["target"])

    out_dir = results_dir / "naive" / resolution
    out_dir.mkdir(parents=True, exist_ok=True)
    forecasts.to_parquet(out_dir / "forecasts.parquet", index=False)
    for by, name in [(None, "overall"), ("year", "by_year"), ("month", "by_month")]:
        summarize(forecasts, REFERENCE, by=by).round(4).to_csv(
            out_dir / f"metrics_{name}.csv", index=False
        )
    test = forecasts[forecasts["delivery_date"] >= TEST_FROM[resolution]]
    summarize(test, REFERENCE).round(4).to_csv(out_dir / "metrics_test.csv", index=False)
    dm_table(test, REFERENCE).round(6).to_csv(out_dir / "dm.csv", index=False)

    meta = {
        "commit": _git_commit(),
        "generated_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "resolution": resolution,
        "test_start": start.isoformat(),
        "test_end": end.isoformat(),
        "official_test_from": TEST_FROM[resolution].isoformat(),
        "config": str(config_path),
        "target": config["target"],
        "reference_model": REFERENCE,
        "models": sorted(forecasts["model"].unique().tolist()),
        "cutoff": "12:00 Europe/Madrid de D-1 (aem.data.availability.cutoff_utc)",
        "price_publication": "13:00 Europe/Madrid de D-1 para los precios de D",
        "n_forecast_rows": int(len(forecasts)),
        "n_missing_forecasts": int(forecasts["forecast"].isna().sum()),
    }
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    if plots:
        label = "15 min" if resolution == "qh" else "Horario"
        plot_results(forecasts, out_dir, f"Ingenuos ES {label}")
    return out_dir


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("configs/es.yaml"))
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--only", choices=sorted(PERIODS), default=None)
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args(argv)
    for resolution in [args.only] if args.only else ["qh", "hourly"]:
        out = run(resolution, args.config, args.results, plots=not args.no_plots)
        print(f"{resolution}: resultados en {out}")


if __name__ == "__main__":
    main()
