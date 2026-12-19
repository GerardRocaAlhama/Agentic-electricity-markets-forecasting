"""Live scoreboard: score stored live forecasts against OMIE prices once they are out.

Outputs in ``results/live/`` (regenerated on every run, from the write-once forecasts):

- ``scoreboard.csv``: one row per window (last 7 days, last 30 days, all) and model with
  MAE, RMSE, sMAPE, rMAE vs the naive similar-day forecast and, from 20 scored days on,
  a one-sided Diebold-Mariano test against it.
- ``daily_scores.csv``: MAE and RMSE of every model on every scored delivery day.
- ``latest_forecast.csv``: the newest forecast day, one column per model, Madrid time.
- ``daily_mae.png`` and ``latest_forecast.png``.
- ``SUMMARY.md``: a short human-readable summary the README links to.

Every model is compared with the reference **on the periods both of them forecast**, so a
model added later does not shrink the comparison set of the others.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from aem.evaluation.metrics import diebold_mariano, mae, rmse, smape
from aem.models.registry import REFERENCE_MODEL

MADRID = "Europe/Madrid"
WINDOWS = {"last_7_days": 7, "last_30_days": 30, "all": None}
MIN_DM_DAYS = 20


def model_order(models) -> list[str]:
    """Live registry order (reference first), then any other model alphabetically."""
    from aem.models.registry import live_models

    try:
        order = [m.name for m in live_models()]
    except ImportError:  # e.g. scikit-learn missing: order must not break the scoreboard
        order = [REFERENCE_MODEL]
    present = set(models)
    return [m for m in order if m in present] + sorted(present - set(order))


def scored_forecasts(forecasts: pd.DataFrame, prices: pd.DataFrame,
                     price_col: str = "price_es") -> pd.DataFrame:
    """Forecasts with the realised price (``actual``); only on-time forecasts are kept.

    Rows whose price is not published yet keep ``actual`` = NaN.
    """
    if forecasts.empty:
        return forecasts.assign(actual=pd.Series(dtype=float))
    on_time = forecasts[forecasts["issued_at_utc"] < forecasts["cutoff_utc"]]
    actual = prices[["delivery_start_utc", price_col]].rename(columns={price_col: "actual"})
    actual = actual.drop_duplicates("delivery_start_utc")
    return on_time.merge(actual, on="delivery_start_utc", how="left")


def daily_scores(scored: pd.DataFrame) -> pd.DataFrame:
    """MAE/RMSE per delivery day and model, on days with published prices."""
    ok = scored.dropna(subset=["actual", "forecast"])
    if ok.empty:
        return pd.DataFrame(columns=["delivery_date", "model", "mae", "rmse", "n_periods"])
    err = ok.assign(ae=(ok["forecast"] - ok["actual"]).abs(),
                    se=(ok["forecast"] - ok["actual"]) ** 2)
    out = err.groupby(["delivery_date", "model"], sort=True).agg(
        mae=("ae", "mean"), mse=("se", "mean"), n_periods=("ae", "size")).reset_index()
    out["rmse"] = np.sqrt(out.pop("mse"))
    return out[["delivery_date", "model", "mae", "rmse", "n_periods"]]


def _pairwise(scored: pd.DataFrame, model: str, reference: str) -> pd.DataFrame:
    """Periods where ``model``, ``reference`` and the actual price are all known."""
    wide = scored.pivot_table(index="delivery_start_utc", columns="model", values="forecast",
                              aggfunc="first")
    info = scored.drop_duplicates("delivery_start_utc").set_index("delivery_start_utc")
    frame = pd.DataFrame({
        "delivery_date": info["delivery_date"],
        "actual": info["actual"],
        "f": wide.get(model),
        "ref": wide.get(reference),
    })
    return frame.dropna()


def scoreboard(scored: pd.DataFrame, reference: str = REFERENCE_MODEL,
               as_of: date | None = None) -> pd.DataFrame:
    """Metrics per window and model (see module docstring)."""
    rows = []
    if scored.empty or scored["actual"].notna().sum() == 0:
        return pd.DataFrame(columns=["window", "model", "n_days", "mae", "rmse", "smape",
                                     "rmae", "dm_stat", "dm_p_value"])
    days_with_price = scored.dropna(subset=["actual"])["delivery_date"]
    last = as_of or max(days_with_price)
    models = model_order(scored["model"].unique())
    for window, n in WINDOWS.items():
        first = None if n is None else last - timedelta(days=n - 1)
        for model in models:
            p = _pairwise(scored, model, reference)
            p = p[p["delivery_date"] <= last]
            if first is not None:
                p = p[p["delivery_date"] >= first]
            if p.empty:
                continue
            ref_mae = mae(p["actual"], p["ref"])
            row = {"window": window, "model": model, "n_days": p["delivery_date"].nunique(),
                   "mae": mae(p["actual"], p["f"]), "rmse": rmse(p["actual"], p["f"]),
                   "smape": smape(p["actual"], p["f"]),
                   "rmae": mae(p["actual"], p["f"]) / ref_mae if ref_mae > 0 else np.nan,
                   "dm_stat": np.nan, "dm_p_value": np.nan}
            if model != reference and row["n_days"] >= MIN_DM_DAYS:
                err = p.assign(a=(p["f"] - p["actual"]).abs(), b=(p["ref"] - p["actual"]).abs())
                daily = err.groupby("delivery_date")[["a", "b"]].mean()
                row["dm_stat"], row["dm_p_value"] = diebold_mariano(daily["a"], daily["b"], 7)
            rows.append(row)
    return pd.DataFrame(rows)


def latest_forecast_table(scored: pd.DataFrame) -> pd.DataFrame:
    """Newest forecast day: Madrid time, one column per model, and actual if known."""
    if scored.empty:
        return pd.DataFrame()
    day = max(scored["delivery_date"])
    d = scored[scored["delivery_date"] == day]
    wide = d.pivot_table(index="delivery_start_utc", columns="model", values="forecast",
                         aggfunc="first")
    wide = wide[model_order(d["model"].unique())]
    wide["actual"] = d.drop_duplicates("delivery_start_utc").set_index(
        "delivery_start_utc")["actual"]
    wide.insert(0, "delivery_start_madrid",
                wide.index.tz_convert(MADRID).strftime("%Y-%m-%d %H:%M"))
    return wide.reset_index()


# --- plots -------------------------------------------------------------------------------

INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
#: Categorical palette in fixed order (validated default palette); a model keeps its color.
PALETTE = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2",
           "#ec4647")


def model_colors(models: list[str]) -> dict[str, str]:
    """Color by registry order, so a model keeps its color whatever is plotted."""
    order = model_order(models)
    return {m: PALETTE[i % len(PALETTE)] for i, m in enumerate(order)}


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.titlecolor": INK})
    return plt


def _style(ax, title: str) -> None:
    ax.set_title(title, loc="left")
    ax.grid(color=GRID, lw=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, ncol=5, loc="upper left", bbox_to_anchor=(0, -0.12))


def plot_daily_mae(daily: pd.DataFrame, path: Path) -> Path | None:
    if daily.empty:
        return None
    plt = _plt()
    colors = model_colors(list(dict.fromkeys(daily["model"])))
    fig, ax = plt.subplots(figsize=(11, 4.4))
    for model in model_order(daily["model"].unique()):
        g = daily[daily["model"] == model]
        ref = model == REFERENCE_MODEL
        ax.plot(pd.to_datetime(g["delivery_date"]), g["mae"], color=colors[model], lw=2,
                marker="o", ms=4, label=model, ls=(0, (4, 3)) if ref else "-",
                zorder=3 if ref else 2)
    ax.set_ylabel("Daily MAE (EUR/MWh)")
    ax.set_ylim(bottom=0)
    _style(ax, "Live forecasts: daily MAE by model (made before the auction)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_latest(table: pd.DataFrame, path: Path) -> Path | None:
    if table.empty:
        return None
    plt = _plt()
    x = pd.to_datetime(table["delivery_start_utc"], utc=True).dt.tz_convert(MADRID)
    x = x.dt.tz_localize(None)
    models = [c for c in table.columns
              if c not in ("delivery_start_utc", "delivery_start_madrid", "actual")]
    colors = model_colors(models)
    fig, ax = plt.subplots(figsize=(11, 4.4))
    if table["actual"].notna().any():
        ax.plot(x, table["actual"], color=INK, lw=2.5, label="actual (OMIE ES)")
    for m in models:
        # The reference is dashed and on top: it often equals naive_d1 (Tue-Fri).
        ref = m == REFERENCE_MODEL
        ax.plot(x, table[m], color=colors[m], lw=2, label=m, ls=(0, (4, 3)) if ref else "-",
                zorder=3 if ref else 2)
    ax.set_ylabel("EUR/MWh")
    from matplotlib.dates import DateFormatter

    ax.xaxis.set_major_formatter(DateFormatter("%H:%M"))
    day = table["delivery_start_madrid"].iloc[0][:10]
    _style(ax, f"Day-ahead price forecast for {day} (Madrid time)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


# --- summary -----------------------------------------------------------------------------

def _md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |")
    return "\n".join(lines)


def summary_markdown(board: pd.DataFrame, latest: pd.DataFrame, daily: pd.DataFrame,
                     n_forecast_days: int) -> str:
    parts = [
        "# Live forecast scoreboard (OMIE Spain, day-ahead, 15 min)",
        "",
        "Generated automatically by `python -m aem.evaluation.live score`. Every forecast "
        "here was stored **before the gate closure of the auction (12:00 Madrid on D-1)** "
        "and is never edited afterwards (see `src/aem/evaluation/live.py`). This is the "
        "out-of-sample track record; the historical backtest is in `results/naive/` and "
        "`results/legacy/lear_prices/`.",
        "",
        f"Forecast days stored: **{n_forecast_days}** · scored days: "
        f"**{daily['delivery_date'].nunique() if not daily.empty else 0}**. "
        f"rMAE < 1 means better than the naive similar-day forecast (`{REFERENCE_MODEL}`).",
        "",
    ]
    if not latest.empty:
        models = [c for c in latest.columns
                  if c not in ("delivery_start_utc", "delivery_start_madrid", "actual")]
        day = latest["delivery_start_madrid"].iloc[0][:10]
        stats = pd.DataFrame({
            "model": models,
            "mean": [round(latest[m].mean(), 2) for m in models],
            "min": [round(latest[m].min(), 2) for m in models],
            "max": [round(latest[m].max(), 2) for m in models],
        })
        parts += [f"## Latest forecast: {day}", "", "EUR/MWh over the 15-min periods.", "",
                  _md_table(stats), "", "![latest forecast](latest_forecast.png)", ""]
    if board.empty:
        parts += ["## Scores", "", "No forecast has a published price yet.", ""]
    else:
        for window in WINDOWS:
            b = board[board["window"] == window].drop(columns="window")
            if b.empty:
                continue
            b = b.round({"mae": 2, "rmse": 2, "smape": 1, "rmae": 3, "dm_stat": 2,
                         "dm_p_value": 4})
            parts += [f"## Scores: {window.replace('_', ' ')}", "", _md_table(b), ""]
        parts += ["![daily MAE](daily_mae.png)", ""]
    return "\n".join(parts)


def write_scoreboard(forecasts: pd.DataFrame, prices: pd.DataFrame, root: Path,
                     price_col: str = "price_es") -> Path:
    """Write every scoreboard output to ``root`` and return the summary path."""
    root.mkdir(parents=True, exist_ok=True)
    scored = scored_forecasts(forecasts, prices, price_col)
    daily = daily_scores(scored)
    board = scoreboard(scored)
    latest = latest_forecast_table(scored)
    board.round(4).to_csv(root / "scoreboard.csv", index=False)
    daily.round(4).to_csv(root / "daily_scores.csv", index=False)
    numeric = latest.select_dtypes("number").columns
    latest.round({c: 4 for c in numeric}).to_csv(root / "latest_forecast.csv", index=False)
    plot_daily_mae(daily, root / "daily_mae.png")
    plot_latest(latest, root / "latest_forecast.png")
    n_days = scored["delivery_date"].nunique() if not scored.empty else 0
    summary = root / "SUMMARY.md"
    summary.write_text(summary_markdown(board, latest, daily, n_days))
    return summary
