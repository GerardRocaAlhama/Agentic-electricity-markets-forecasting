"""Backtest de LEAR horario (solo precios) frente a los ingenuos; escribe ``results/lear_prices/``.

Uso::

    python -m aem.evaluation.run_lear               # ~15-20 min con 4 procesos
    python -m aem.evaluation.run_lear --jobs 2 --start 2026-11-01

Periodos (diseño aprobado el 01/12/2026, ver ``docs/decisions.md``):

- Horario: 2022-01-01 a 2026-11-30. 2022 = prueba de estrés, 2023 = validación (no se
  ajusta nada con él: ventanas y retardos vienen de la literatura), test oficial desde
  2024-01-01.
- 15 min: 2025-12-01 a 2026-11-30. La previsión horaria de LEAR se repite en los 4 cuartos
  de su hora y se compara con los ingenuos a 15 min.

El rango de días se reparte en bloques que corren en paralelo; cada bloque llama a
``run_backtest`` con el histórico completo, así que el corte por día es el mismo que en
serie. Cada bloque limita BLAS a un hilo (``threadpoolctl``, que ya instala scikit-learn):
sin eso, 4 procesos con BLAS multihilo tardan más de una hora.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import yaml

from aem.evaluation.backtest import add_local_delivery_date, run_backtest
from aem.evaluation.metrics import dm_table, summarize
from aem.evaluation.run_naive import _git_commit
from aem.models.lear import DEFAULT_WINDOWS, LEAR
from aem.models.naive import default_naive_models

REFERENCE = "naive_similar_day"
MODEL = "lear_prices"
HOURLY = (date(2022, 1, 1), date(2026, 11, 30))
QH = (date(2025, 12, 1), date(2026, 11, 30))
TEST_FROM = date(2024, 1, 1)


def _chunk(args: tuple) -> pd.DataFrame:
    """Un bloque de días. BLAS a un hilo: con varios procesos, BLAS multihilo satura la CPU."""
    from threadpoolctl import threadpool_limits

    prices, start, end, target = args
    with threadpool_limits(limits=1):
        return run_backtest(prices, [LEAR(price_col=target), *default_naive_models(target)],
                            start, end, price_col=target)


def _blocks(start: date, end: date, size_days: int) -> list[tuple[date, date]]:
    out, s = [], start
    while s <= end:
        e = min(s + timedelta(days=size_days - 1), end)
        out.append((s, e))
        s = e + timedelta(days=1)
    return out


def hourly_backtest(prices: pd.DataFrame, start: date, end: date, target: str,
                    jobs: int) -> pd.DataFrame:
    blocks = _blocks(start, end, 61)
    tasks = [(prices, s, e, target) for s, e in blocks]
    if jobs <= 1:
        parts = [_chunk(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            parts = list(pool.map(_chunk, tasks))
    return pd.concat(parts, ignore_index=True).sort_values(["model", "delivery_start_utc"])


def hourly_to_quarters(hourly_fc: pd.DataFrame, qh_prices: pd.DataFrame, start: date,
                       end: date, target: str) -> pd.DataFrame:
    """Repite cada previsión horaria de LEAR en los cuartos de su hora (misma hora UTC)."""
    lear = hourly_fc[hourly_fc["model"] == MODEL].set_index("delivery_start_utc")
    q = qh_prices[(qh_prices["delivery_date"] >= start) & (qh_prices["delivery_date"] <= end)]
    hour = q["delivery_start_utc"].dt.floor("h")
    return pd.DataFrame({
        "delivery_start_utc": q["delivery_start_utc"].to_numpy(),
        "delivery_date": q["delivery_date"].to_numpy(),
        "model": MODEL,
        "forecast": lear["forecast"].reindex(hour).to_numpy(),
        "actual": q[target].to_numpy(),
        "published_at_utc": lear["published_at_utc"].reindex(hour).to_numpy(),
    })


def write_results(fc: pd.DataFrame, out_dir: Path, meta: dict, test_from: date | None,
                  label: str) -> None:
    from aem.evaluation.plots import plot_daily_mae, plot_last_week

    out_dir.mkdir(parents=True, exist_ok=True)
    fc.to_parquet(out_dir / "forecasts.parquet", index=False)
    for by, name in [(None, "overall"), ("year", "by_year"), ("month", "by_month")]:
        summarize(fc, REFERENCE, by=by).round(4).to_csv(out_dir / f"metrics_{name}.csv",
                                                        index=False)
    test = fc if test_from is None else fc[fc["delivery_date"] >= test_from]
    summarize(test, REFERENCE).round(4).to_csv(out_dir / "metrics_test.csv", index=False)
    dms = [dm_table(test[test["model"].isin([MODEL, ref])], ref)
           for ref in (REFERENCE, "naive_d1")]
    pd.concat(dms, ignore_index=True).round(6).to_csv(out_dir / "dm.csv", index=False)
    meta = {**meta, "n_forecast_rows": int(len(fc)),
            "n_missing_forecasts": int(fc["forecast"].isna().sum())}
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    models = [MODEL, "naive_d1", REFERENCE]
    plot_last_week(fc, models[:2], out_dir / "forecast_vs_actual_last_week.png",
                   f"LEAR {label}: previsión vs real, última semana del test")
    plot_daily_mae(fc, models, out_dir / "daily_mae.png",
                   f"LEAR {label}: error diario frente a los ingenuos",
                   window=7 if label == "15 min" else 30)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("configs/es.yaml"))
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--start", type=date.fromisoformat, default=HOURLY[0])
    parser.add_argument("--end", type=date.fromisoformat, default=HOURLY[1])
    args = parser.parse_args(argv)

    config = yaml.safe_load(args.config.read_text())
    target = config["target"]
    path = Path(config["sources"]["omie"]["processed"])
    hourly = add_local_delivery_date(pd.read_parquet(path.with_name(path.stem + "_hourly.parquet")))
    qh = pd.read_parquet(path)

    base_meta = {
        "commit": _git_commit(),
        "generated_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "config": str(args.config),
        "target": target,
        "model": MODEL,
        "windows_days": list(DEFAULT_WINDOWS),
        "inputs": "precios D-1, D-2, D-3, D-7 (24 h cada uno) + 7 dummies de día",
        "transform": "asinh((x - mediana) / (MAD/0.6745)), ajustada en cada ventana",
        "lambda": "LassoLarsIC (AIC), una regresión por hora local",
        "reference_model": REFERENCE,
        "cutoff": "12:00 Europe/Madrid de D-1 (aem.data.availability.cutoff_utc)",
        "price_publication": "13:00 Europe/Madrid de D-1 para los precios de D",
    }
    fc_h = hourly_backtest(hourly, args.start, args.end, target, args.jobs)
    root = args.results / MODEL
    write_results(fc_h, root / "hourly",
                  {**base_meta, "resolution": "hourly", "test_start": args.start.isoformat(),
                   "test_end": args.end.isoformat(), "official_test_from": TEST_FROM.isoformat()},
                  TEST_FROM, "horario")
    print(f"hourly: resultados en {root / 'hourly'}")

    qs, qe = max(QH[0], args.start), min(QH[1], args.end)
    if qs <= qe:
        lear_q = hourly_to_quarters(fc_h, qh, qs, qe, target)
        naive_q = run_backtest(qh, default_naive_models(target), qs, qe, price_col=target)
        fc_q = pd.concat([lear_q, naive_q], ignore_index=True)
        write_results(fc_q, root / "qh",
                      {**base_meta, "resolution": "qh", "test_start": qs.isoformat(),
                       "test_end": qe.isoformat(),
                       "qh_rule": "previsión horaria repetida en los 4 cuartos"},
                      None, "15 min")
        print(f"qh: resultados en {root / 'qh'}")


if __name__ == "__main__":
    main()
