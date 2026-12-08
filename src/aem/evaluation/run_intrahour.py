"""Backtest de la forma intrahoraria a 15 min; escribe ``results/lear_shape/``.

Uso::

    python -m aem.evaluation.run_intrahour          # ~8 min con 4 procesos

Requiere las previsiones horarias de LEAR ya generadas
(``results/lear_prices/hourly/forecasts.parquet``, de ``run_lear``): son el nivel.

Test: 2025-12-01 a 2026-11-30, el mismo que los ingenuos y LEAR a 15 min. Modelos:
``lear_shape`` (nivel + forma de 4 Lasso), ``lear_profile28`` (nivel + perfil medio de 28
días), ``lear_flat`` (nivel repetido) y los ingenuos. rMAE frente a ``naive_similar_day``
como siempre; DM de ``lear_shape`` frente a ``lear_flat``, ``lear_profile28`` y D-1.

Como en ``run_lear``, los días se reparten en bloques paralelos, cada uno con
``run_backtest`` (mismo corte por día) y BLAS a un hilo.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import yaml

from aem.evaluation.backtest import run_backtest
from aem.evaluation.metrics import dm_table, summarize
from aem.evaluation.run_lear import _blocks
from aem.evaluation.run_naive import _git_commit
from aem.models.intrahour import IntrahourShape, LevelFlat, LevelProfile28
from aem.models.naive import default_naive_models

REFERENCE = "naive_similar_day"
MODEL = "lear_shape"
PERIOD = (date(2025, 12, 1), date(2026, 11, 30))
LEVEL_PATH = Path("results/lear_prices/hourly/forecasts.parquet")


def _models(level: pd.DataFrame, target: str) -> list:
    return [IntrahourShape(level, price_col=target), LevelProfile28(level, price_col=target),
            LevelFlat(level), *default_naive_models(target)]


def _chunk(args: tuple) -> pd.DataFrame:
    from threadpoolctl import threadpool_limits

    prices, level, start, end, target = args
    with threadpool_limits(limits=1):
        return run_backtest(prices, _models(level, target), start, end, price_col=target)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("configs/es.yaml"))
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--level", type=Path, default=LEVEL_PATH)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--start", type=date.fromisoformat, default=PERIOD[0])
    parser.add_argument("--end", type=date.fromisoformat, default=PERIOD[1])
    args = parser.parse_args(argv)

    from aem.evaluation.plots import plot_daily_mae, plot_last_week

    config = yaml.safe_load(args.config.read_text())
    target = config["target"]
    qh = pd.read_parquet(config["sources"]["omie"]["processed"])
    # Solo días desde octubre 2025: los anteriores son horarios y no tienen forma.
    qh = qh[qh["delivery_date"] >= date.fromisoformat(config["qh_start"])].reset_index(drop=True)
    level = pd.read_parquet(args.level)

    tasks = [(qh, level, s, e, target) for s, e in _blocks(args.start, args.end, 46)]
    if args.jobs <= 1:
        parts = [_chunk(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            parts = list(pool.map(_chunk, tasks))
    fc = pd.concat(parts, ignore_index=True).sort_values(["model", "delivery_start_utc"])

    out = args.results / MODEL
    out.mkdir(parents=True, exist_ok=True)
    fc.to_parquet(out / "forecasts.parquet", index=False)
    for by, name in [(None, "overall"), ("year", "by_year"), ("month", "by_month")]:
        summarize(fc, REFERENCE, by=by).round(4).to_csv(out / f"metrics_{name}.csv", index=False)
    dms = [dm_table(fc[fc["model"].isin([MODEL, ref])], ref)
           for ref in ("lear_flat", "lear_profile28", "naive_d1")]
    pd.concat(dms, ignore_index=True).round(6).to_csv(out / "dm.csv", index=False)
    meta = {
        "commit": _git_commit(),
        "generated_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "config": str(args.config),
        "target": target,
        "resolution": "qh",
        "test_start": args.start.isoformat(),
        "test_end": args.end.isoformat(),
        "level": f"{args.level} (modelo lear_prices)",
        "shape_inputs": "dev_d1, dev_d7, dev_mean7, dev_mean28, pendiente del nivel horario",
        "shape_model": "LassoLarsIC (AIC) por cuarto de la hora, reentreno diario, "
                       "todos los días a 15 min anteriores a D",
        "reference_model": REFERENCE,
        "cutoff": "12:00 Europe/Madrid de D-1 (aem.data.availability.cutoff_utc)",
        "n_forecast_rows": int(len(fc)),
        "n_missing_forecasts": int(fc["forecast"].isna().sum()),
    }
    import json

    (out / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    plot_last_week(fc, [MODEL, "lear_flat"], out / "forecast_vs_actual_last_week.png",
                   "Forma 15 min: previsión vs real, última semana del test")
    plot_one_day(fc, out / "forecast_vs_actual_one_day.png")
    plot_daily_mae(fc, [MODEL, "lear_flat", "naive_d1"], out / "daily_mae.png",
                   "Forma 15 min: error diario", window=7)
    print(f"resultados en {out}")


def plot_one_day(fc: pd.DataFrame, path: Path) -> Path:
    """Zoom de un día (el último del test) para ver las rampas dentro de cada hora."""
    from aem.evaluation.plots import INK, SERIES, _finish, _setup

    plt = _setup()
    day = fc["delivery_date"].max()
    d = fc[fc["delivery_date"] == day]
    act = d.drop_duplicates("delivery_start_utc")
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.step(act["delivery_start_utc"].dt.tz_convert("Europe/Madrid"), act["actual"],
            where="post", color=INK, lw=2, label="Real (OMIE ES)")
    for color, model in zip(SERIES, [MODEL, "lear_flat"], strict=False):
        m = d[d["model"] == model]
        ax.step(m["delivery_start_utc"].dt.tz_convert("Europe/Madrid"), m["forecast"],
                where="post", color=color, lw=1.5, label=model)
    ax.set_ylabel("EUR/MWh")
    out = _finish(fig, ax, f"Forma 15 min: {day}, cuarto a cuarto", path)
    plt.close(fig)
    return out


if __name__ == "__main__":
    main()
