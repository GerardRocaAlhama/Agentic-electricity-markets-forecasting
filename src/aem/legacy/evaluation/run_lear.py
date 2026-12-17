"""Backtest of hourly price-only LEAR against the naives; writes ``results/legacy/lear_prices/``.

Usage::

    python -m aem.legacy.evaluation.run_lear               # ~15-20 min with 4 processes
    python -m aem.legacy.evaluation.run_lear --jobs 2 --start 2026-11-01

Periods (design approved on 01/12/2026, see ``docs/decisions.md``):

- Hourly: 2022-01-01 to 2026-11-30. 2022 = stress test, 2023 = validation (nothing is
  tuned on it: windows and lags come from the literature), official test from
  2024-01-01.
- 15 min: 2025-12-01 to 2026-11-30. LEAR's hourly forecast is repeated in the 4 quarters
  of its hour and compared with the 15-min naives.

The day range is split into blocks that run in parallel; each block calls
``run_backtest`` with the full history, so the per-day cutoff is the same as in a serial
run. Each block limits BLAS to one thread (``threadpoolctl``, installed with
scikit-learn): without that, 4 processes with multithreaded BLAS take over an hour.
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
from aem.legacy.models.lear import DEFAULT_WINDOWS, LEAR
from aem.models.naive import default_naive_models

REFERENCE = "naive_similar_day"
MODEL = "lear_prices"
HOURLY = (date(2022, 1, 1), date(2026, 11, 30))
QH = (date(2025, 12, 1), date(2026, 11, 30))
TEST_FROM = date(2024, 1, 1)


def _chunk(args: tuple) -> pd.DataFrame:
    """One block of days. BLAS on one thread: with several processes, threaded BLAS chokes."""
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
    """Repeat each hourly LEAR forecast in the quarters of its hour (same UTC hour)."""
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
                   f"LEAR {label}: forecast vs actual, last week of the test")
    plot_daily_mae(fc, models, out_dir / "daily_mae.png",
                   f"LEAR {label}: daily error against the naives",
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
        "inputs": "prices D-1, D-2, D-3, D-7 (24 h each) + 7 day-of-week dummies",
        "transform": "asinh((x - median) / (MAD/0.6745)), fitted in each window",
        "lambda": "LassoLarsIC (AIC), one regression per local hour",
        "reference_model": REFERENCE,
        "cutoff": "12:00 Europe/Madrid on D-1 (aem.data.availability.cutoff_utc)",
        "price_publication": "13:00 Europe/Madrid on D-1 for the prices of D",
    }
    fc_h = hourly_backtest(hourly, args.start, args.end, target, args.jobs)
    root = args.results / MODEL
    write_results(fc_h, root / "hourly",
                  {**base_meta, "resolution": "hourly", "test_start": args.start.isoformat(),
                   "test_end": args.end.isoformat(), "official_test_from": TEST_FROM.isoformat()},
                  TEST_FROM, "hourly")
    print(f"hourly: results in {root / 'hourly'}")

    qs, qe = max(QH[0], args.start), min(QH[1], args.end)
    if qs <= qe:
        lear_q = hourly_to_quarters(fc_h, qh, qs, qe, target)
        naive_q = run_backtest(qh, default_naive_models(target), qs, qe, price_col=target)
        fc_q = pd.concat([lear_q, naive_q], ignore_index=True)
        write_results(fc_q, root / "qh",
                      {**base_meta, "resolution": "qh", "test_start": qs.isoformat(),
                       "test_end": qe.isoformat(),
                       "qh_rule": "hourly forecast repeated in the 4 quarters"},
                      None, "15 min")
        print(f"qh: results in {root / 'qh'}")


if __name__ == "__main__":
    main()
