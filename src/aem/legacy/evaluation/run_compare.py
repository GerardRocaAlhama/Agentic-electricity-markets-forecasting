"""Walk-forward comparison of every model against the naive benchmarks.

Writes ``results/legacy/comparison/`` with the same layout as the other result folders.

Usage::

    python -m aem.legacy.evaluation.run_compare --jobs 4             # ~1 h on 4 cores
    python -m aem.legacy.evaluation.run_compare --start 2026-10-01 --jobs 2   # quick check

Protocol (unchanged from ``docs/decisions.md``):

- Information cutoff 12:00 Madrid on D-1 for every model (``run_backtest``), OMIE prices
  of D published at 13:00 on D-1, the ENTSO-E load forecast of D at 10:00 on D-1.
- Hourly test 2022-01-01 to 2026-11-30: 2022 stress test, 2023 validation (nothing is
  tuned on it yet: all settings come from the literature), **official test from
  2024-01-01**.
- 15-min test 2025-12-01 to 2026-11-30. Each hourly model is evaluated twice: repeating
  its hourly value in the 4 quarters, and with the learned intra-hour profile added
  (``<name>_qh``). The profile is backtested on its own with the same cutoff and added
  afterwards; this equals running ``QuarterHourModel`` because the hourly OMIE table is
  the mean of the quarters.
- The median ensemble is computed from its members' backtest forecasts (identical to
  ``MedianEnsemble`` with all members available).
- Every metric is computed on the periods where **all** models have a forecast.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import yaml

from aem.evaluation.backtest import add_local_delivery_date, run_backtest
from aem.evaluation.metrics import dm_table, interval_metrics, pinball, summarize
from aem.evaluation.run_naive import _git_commit
from aem.legacy.evaluation.run_lear import _blocks
from aem.legacy.models.ensemble import median_of_forecasts
from aem.legacy.models.quarter_hour import IntrahourProfile
from aem.legacy.models.zoo import ENSEMBLE_MEMBERS, build
from aem.models.naive import default_naive_models

REFERENCE = "naive_similar_day"
HOURLY = (date(2022, 1, 1), date(2026, 11, 30))
QH = (date(2025, 12, 1), date(2026, 11, 30))
TEST_FROM = date(2024, 1, 1)
TRAINED = ("lear_prices", "lear_load", "lgbm", "mlp")
#: Models whose quantiles are evaluated (central 80 % interval q10-q90).
PROBABILISTIC = ("lgbm",)


def _task(args: tuple) -> pd.DataFrame:
    """One model on one block of days, BLAS limited to one thread per process."""
    from threadpoolctl import threadpool_limits

    prices, name, start, end, target = args
    with threadpool_limits(limits=1):
        models = default_naive_models(target) if name == "naive" else [build(name, target)]
        return run_backtest(prices, models, start, end, price_col=target)


def hourly_backtest(prices: pd.DataFrame, start: date, end: date, target: str, jobs: int
                    ) -> pd.DataFrame:
    tasks = [(prices, name, s, e, target)
             for name in (*TRAINED, "naive") for s, e in _blocks(start, end, 92)]
    if jobs <= 1:
        parts = [_task(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            parts = list(pool.map(_task, tasks))
    fc = pd.concat(parts, ignore_index=True)
    fc = pd.concat([fc, median_of_forecasts(fc, list(ENSEMBLE_MEMBERS))], ignore_index=True)
    return fc.sort_values(["model", "delivery_start_utc"]).reset_index(drop=True)


def to_quarters(hourly_fc: pd.DataFrame, qh_prices: pd.DataFrame, models: list[str],
                start: date, end: date, target: str, deviation: pd.Series | None
                ) -> pd.DataFrame:
    """Hourly forecasts repeated in their quarters (+ intra-hour deviation if given)."""
    q = qh_prices[(qh_prices["delivery_date"] >= start) & (qh_prices["delivery_date"] <= end)]
    hour = q["delivery_start_utc"].dt.floor("h")
    out = []
    for name in models:
        fc = hourly_fc[hourly_fc["model"] == name].set_index("delivery_start_utc")
        base = fc["forecast"].reindex(hour).to_numpy()
        label = name
        if deviation is not None:
            base = base + deviation.reindex(q["delivery_start_utc"]).to_numpy()
            label = f"{name}_qh"
        out.append(pd.DataFrame({
            "delivery_start_utc": q["delivery_start_utc"].to_numpy(),
            "delivery_date": q["delivery_date"].to_numpy(),
            "model": label,
            "forecast": base,
            "actual": q[target].to_numpy(),
            "published_at_utc": fc["published_at_utc"].reindex(hour).to_numpy(),
        }))
    return pd.concat(out, ignore_index=True)


def probabilistic_table(fc: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name in PROBABILISTIC:
        m = fc[(fc["model"] == name)].dropna(subset=["forecast", "q10", "q90"])
        for label, part in [("all", m), ("official_test", m[m["delivery_date"] >= TEST_FROM])]:
            if part.empty:
                continue
            y = part["actual"].to_numpy()
            row = {"model": name, "period": label,
                   **interval_metrics(y, part["q10"], part["q90"], 0.8)}
            row["pinball_mean"] = float(pd.Series([
                pinball(y, part["q10"], 0.1), pinball(y, part["forecast"], 0.5),
                pinball(y, part["q90"], 0.9)]).mean())
            rows.append(row)
    return pd.DataFrame(rows)


def write_results(fc: pd.DataFrame, out_dir: Path, meta: dict, test_from: date | None,
                  label: str, focus: list[str], dm_models: list[str]) -> None:
    from aem.evaluation.plots import plot_daily_mae, plot_last_week

    out_dir.mkdir(parents=True, exist_ok=True)
    fc.to_parquet(out_dir / "forecasts.parquet", index=False)
    for by, name in [(None, "overall"), ("year", "by_year"), ("month", "by_month")]:
        summarize(fc, REFERENCE, by=by).round(4).to_csv(out_dir / f"metrics_{name}.csv",
                                                        index=False)
    test = fc if test_from is None else fc[fc["delivery_date"] >= test_from]
    summarize(test, REFERENCE).round(4).sort_values("mae").to_csv(
        out_dir / "metrics_test.csv", index=False)
    dms = []
    for ref in (REFERENCE, "naive_d1", "lear_prices"):
        for model in dm_models:
            if model != ref:
                dms.append(dm_table(test[test["model"].isin([model, ref])], ref))
    pd.concat(dms, ignore_index=True).round(6).to_csv(out_dir / "dm.csv", index=False)
    if "q10" in fc.columns:
        probabilistic_table(fc).round(4).to_csv(out_dir / "intervals.csv", index=False)
    meta = {**meta, "n_forecast_rows": int(len(fc)),
            "n_missing_forecasts": {m: int(g["forecast"].isna().sum())
                                    for m, g in fc.groupby("model")}}
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2))
    plot_last_week(fc, focus[:2], out_dir / "forecast_vs_actual_last_week.png",
                   f"{label}: forecast vs actual, last week of the test")
    plot_daily_mae(fc, focus, out_dir / "daily_mae.png",
                   f"{label}: daily MAE", window=7 if label.startswith("15") else 30)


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
        "reference_model": REFERENCE,
        "cutoff": "12:00 Europe/Madrid on D-1 (aem.data.availability.cutoff_utc)",
        "price_publication": "13:00 Europe/Madrid on D-1 for the prices of D",
        "load_forecast_publication": "10:00 Europe/Madrid on D-1 (Reg. 543/2013 art. 6.1.b)",
        "models": {
            "lear_prices": "LEAR-ens (56/84/728/1456 d), prices D-1,2,3,7 + weekday, daily",
            "lear_load": "lear_prices + ENTSO-E load forecast for D and D-1, daily",
            "lgbm": "LightGBM quantile (0.1/0.5/0.9), 728 d window, weekly refit, median",
            "mlp": "MLP (256,128) x 4 seeds, 728 d window, weekly refit",
            "ensemble": f"median of {list(ENSEMBLE_MEMBERS)}",
        },
    }
    fc_h = hourly_backtest(hourly, args.start, args.end, target, args.jobs)
    root = args.results / "comparison"
    hourly_models = [*TRAINED, "ensemble"]
    write_results(fc_h, root / "hourly",
                  {**base_meta, "resolution": "hourly", "test_start": args.start.isoformat(),
                   "test_end": args.end.isoformat(), "official_test_from": TEST_FROM.isoformat()},
                  TEST_FROM, "Hourly", ["ensemble", "lear_prices", "naive_d1"], hourly_models)
    print(f"hourly: results in {root / 'hourly'}")

    qs, qe = max(QH[0], args.start), min(QH[1], args.end)
    if qs <= qe:
        dev = run_backtest(qh, [IntrahourProfile(target)], qs, qe, price_col=target)
        dev = dev.set_index("delivery_start_utc")["forecast"]
        fc_q = pd.concat([
            to_quarters(fc_h, qh, hourly_models, qs, qe, target, None),
            to_quarters(fc_h, qh, hourly_models, qs, qe, target, dev),
            run_backtest(qh, default_naive_models(target), qs, qe, price_col=target),
        ], ignore_index=True)
        write_results(fc_q, root / "qh",
                      {**base_meta, "resolution": "qh", "test_start": qs.isoformat(),
                       "test_end": qe.isoformat(),
                       "qh_rule": "<model>: hourly value repeated in the 4 quarters; "
                                  "<model>_qh: + mean intra-hour profile of the last 28 days"},
                      None, "15-min", ["ensemble_qh", "naive_d1", "ensemble"],
                      [*hourly_models, *[f"{m}_qh" for m in hourly_models]])
        print(f"qh: results in {root / 'qh'}")


if __name__ == "__main__":
    main()
