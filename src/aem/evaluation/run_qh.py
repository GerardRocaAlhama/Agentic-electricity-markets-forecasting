"""Walk-forward backtest of the native 15-min models; writes ``results/qh/``.

Usage::

    python -m aem.evaluation.run_qh --jobs 4      # ~10 min on 4 cores

Protocol
--------
- Data: OMIE 15-min prices from 2025-10-01 only (no hourly history) and the ESIOS D+1
  demand / wind / solar forecasts, both filtered "as of" 12:00 Madrid on D-1.
- Each day D of the test is forecast with models refitted on every 15-min day before D
  (expanding window; LightGBM every 7 days). The first 5 months (2025-10-01 to
  2026-02-28) are training only: the test starts on 2026-03-01.
- Settings are fixed in advance (no tuning on the test). The ensemble is the median of
  ``ENSEMBLE_MEMBERS``, chosen before the run.
- Benchmarks: the three naives and ``arx_qh`` / ``bayes_arx_qh`` (stand-ins for the
  owner's ARX / Bayesian model until its spec is in). The retired hourly stack is compared
  on the days both cover (``legacy_overlap.csv``).
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import yaml

from aem.evaluation.backtest import run_backtest
from aem.evaluation.metrics import dm_table, interval_metrics, pinball, summarize
from aem.evaluation.run_naive import _git_commit
from aem.features.qh_design import QH_START
from aem.models.naive import default_naive_models
from aem.models.qh import QH_MODELS

REFERENCE = "naive_similar_day"
TEST_START = date(2026, 3, 1)
ENSEMBLE_MEMBERS = ("bayes_arx_qh", "lear_qh", "lgbm_qh")
ENSEMBLE = "ensemble_qh"
DM_REFERENCES = (REFERENCE, "naive_d1", "arx_qh", "bayes_arx_qh")
LEGACY_FORECASTS = Path("results/legacy/comparison/qh/forecasts.parquet")
LEGACY_MODELS = ("ensemble_qh", "lear_load_qh")


def _blocks(start: date, end: date, size: int) -> list[tuple[date, date]]:
    out, s = [], start
    while s <= end:
        e = min(s + timedelta(days=size - 1), end)
        out.append((s, e))
        s = e + timedelta(days=1)
    return out


def _task(args: tuple) -> pd.DataFrame:
    from threadpoolctl import threadpool_limits

    from aem.features.qh_design import EsiosAsOf, read_esios
    from aem.models.qh import build

    prices, name, start, end, target = args
    with threadpool_limits(limits=1):
        if name == "naive":
            models = default_naive_models(target)
        else:
            models = [build(name, target, esios=EsiosAsOf(read_esios()))]
        return run_backtest(prices, models, start, end, price_col=target)


def median_ensemble(fc: pd.DataFrame, members: tuple[str, ...], name: str) -> pd.DataFrame:
    """Median of the members' forecasts, only where all of them forecast."""
    sub = fc[fc["model"].isin(members)]
    wide = sub.pivot_table(index="delivery_start_utc", columns="model", values="forecast")
    med = wide.dropna().median(axis=1) if len(wide.columns) == len(members) else wide.iloc[:0, 0]
    base = sub.drop_duplicates("delivery_start_utc").set_index("delivery_start_utc")
    base = base.loc[med.index]
    return pd.DataFrame({
        "delivery_start_utc": med.index, "delivery_date": base["delivery_date"].to_numpy(),
        "model": name, "forecast": med.to_numpy(), "actual": base["actual"].to_numpy(),
        "published_at_utc": base["published_at_utc"].to_numpy(),
    })


def backtest(prices: pd.DataFrame, start: date, end: date, target: str, jobs: int
             ) -> pd.DataFrame:
    tasks = [(prices, name, s, e, target)
             for name in (*QH_MODELS, "naive") for s, e in _blocks(start, end, 46)]
    if jobs <= 1:
        parts = [_task(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            parts = list(pool.map(_task, tasks))
    fc = pd.concat(parts, ignore_index=True)
    fc = pd.concat([fc, median_ensemble(fc, ENSEMBLE_MEMBERS, ENSEMBLE)], ignore_index=True)
    return fc.sort_values(["model", "delivery_start_utc"]).reset_index(drop=True)


def interval_table(fc: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name, m in fc.dropna(subset=["q10", "q90"]).groupby("model"):
        y = m["actual"].to_numpy()
        row = {"model": name, **interval_metrics(y, m["q10"], m["q90"], 0.8)}
        row["pinball_mean"] = (pinball(y, m["q10"], 0.1) + pinball(y, m["forecast"], 0.5)
                               + pinball(y, m["q90"], 0.9)) / 3
        rows.append(row)
    return pd.DataFrame(rows)


def legacy_overlap(fc: pd.DataFrame, legacy_path: Path = LEGACY_FORECASTS) -> pd.DataFrame:
    """New models vs the retired hourly stack (7 years of hourly data) on common periods."""
    if not legacy_path.exists():
        return pd.DataFrame()
    old = pd.read_parquet(legacy_path)
    old = old[old["model"].isin(LEGACY_MODELS)].copy()
    old["model"] = "legacy_" + old["model"]
    both = pd.concat([fc, old[fc.columns.intersection(old.columns)]], ignore_index=True)
    common = set(fc["delivery_start_utc"]) & set(old["delivery_start_utc"])
    both = both[both["delivery_start_utc"].isin(common)]
    return summarize(both, REFERENCE).sort_values("mae")


def write_results(fc: pd.DataFrame, out_dir: Path, meta: dict) -> None:
    from aem.evaluation.plots import plot_daily_mae, plot_last_week

    out_dir.mkdir(parents=True, exist_ok=True)
    fc.to_parquet(out_dir / "forecasts.parquet", index=False)
    summarize(fc, REFERENCE).round(4).sort_values("mae").to_csv(
        out_dir / "metrics_test.csv", index=False)
    summarize(fc, REFERENCE, by="month").round(4).to_csv(
        out_dir / "metrics_by_month.csv", index=False)
    models = sorted(fc["model"].unique())
    dms = [dm_table(fc[fc["model"].isin([m, ref])], ref)
           for ref in DM_REFERENCES for m in models if m != ref]
    pd.concat(dms, ignore_index=True).round(6).to_csv(out_dir / "dm.csv", index=False)
    interval_table(fc).round(4).to_csv(out_dir / "intervals.csv", index=False)
    overlap = legacy_overlap(fc)
    if not overlap.empty:
        overlap.round(4).to_csv(out_dir / "legacy_overlap.csv", index=False)
    meta = {**meta, "n_forecast_rows": int(len(fc)),
            "n_missing_forecasts": {m: int(g["forecast"].isna().sum())
                                    for m, g in fc.groupby("model")}}
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2))
    plot_last_week(fc, [ENSEMBLE, "naive_d1"], out_dir / "forecast_vs_actual_last_week.png",
                   "15-min native models: forecast vs actual, last week of the test")
    plot_daily_mae(fc, [ENSEMBLE, "bayes_arx_qh", "naive_d1"], out_dir / "daily_mae.png",
                   "15-min native models: daily MAE", window=7)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("configs/es.yaml"))
    parser.add_argument("--results", type=Path, default=Path("results/qh"))
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--start", type=date.fromisoformat, default=TEST_START)
    parser.add_argument("--end", type=date.fromisoformat, default=None,
                        help="last delivery day (default: last day with prices)")
    args = parser.parse_args(argv)

    config = yaml.safe_load(args.config.read_text())
    target = config["target"]
    prices = pd.read_parquet(config["sources"]["omie"]["processed"])
    prices = prices[prices["delivery_date"] >= QH_START - timedelta(days=8)]
    end = args.end or max(prices["delivery_date"])
    fc = backtest(prices, args.start, end, target, args.jobs)
    meta = {
        "commit": _git_commit(),
        "generated_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "target": target, "reference_model": REFERENCE,
        "train_from": QH_START.isoformat(), "test_start": args.start.isoformat(),
        "test_end": end.isoformat(),
        "cutoff": "12:00 Europe/Madrid on D-1 (aem.data.availability.cutoff_utc)",
        "price_publication": "13:00 Europe/Madrid on D-1 for the prices of D",
        "esios_publication": "11:00 Europe/Madrid on D-1 (rule, latest vintage)",
        "ensemble": list(ENSEMBLE_MEMBERS),
    }
    write_results(fc, args.results, meta)
    print(f"results in {args.results}")


if __name__ == "__main__":
    main()
