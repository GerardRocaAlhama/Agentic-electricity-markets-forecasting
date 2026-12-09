# modeling · live daily forecast and scoreboard · 2026-12-09

**Status:** done (waiting for Critic review)
**Branch / PR:** `claude/project-thread-h2cdby`

## What I did

- `src/aem/models/registry.py`: list of live models (`LIVE_MODELS`) on the existing
  `Model` interface; `REFERENCE_MODEL = naive_similar_day`. New models plug in here.
- `src/aem/evaluation/live.py`: `forecast` (tomorrow, Madrid) and `score` commands.
  Refuses to issue after gate closure, filters history to what was published before the
  gate closure and the issue time, runs `check_no_leakage`, stores each model/day in its
  own write-once parquet.
- `src/aem/evaluation/scoreboard.py`: scoreboard CSV (7 days, 30 days, all), daily scores,
  latest forecast table, two PNGs and `results/live/SUMMARY.md`.
- `.github/workflows/forecast-daily.yml`: hourly run (minute 47) that forecasts every day whose gate is still open (GitHub has delayed scheduled runs by 8-13 h), rescoring
  after every "Data pipeline" / "OMIE daily ingest" run, refusal to commit changes to stored forecasts.
- First real forecast (delivery 2026-12-10) made by hand at 09:52 UTC on 2026-12-09 and
  pushed to the branch before the 11:00 UTC gate closure.

## What I verified with real data

- LEAR + 3 naive models forecast a full day in ~5 s on a runner-sized machine.
- A simulated live run over the last 26 days (scratch only, not committed) produced a
  sensible scoreboard and plots.

## Data availability

| Variable | Source | Published (UTC) | Available at 12:00 Madrid of D-1? | Test |
|---|---|---|---|---|
| Prices of D-1 and earlier | OMIE | 13:00 Madrid of D-2 (conservative) | yes | `tests/evaluation/test_live.py::test_model_sees_nothing_after_gate_closure` |

## What is left / risks

- GitHub cron can be delayed by hours; hourly runs over a ~23 h window cover it and the
  code refuses late forecasts, so a long outage means a missing day, never a leaked one.
- If today's OMIE prices are missing, `naive_d1` and LEAR wait; the run turns red only
  within 3 h of the gate. The naive D-7 still runs.
- Models with exogenous inputs (ENTSO-E, meteo) will need `history` to carry those
  columns; the live runner currently passes OMIE prices only.

## Requests to others

- **Human / coordinator:** link `results/live/SUMMARY.md` from the README.
- **Modeling (new models):** append a factory to `LIVE_MODELS`; keep model names stable.
- **Critic:** reviewed (no leakage); fixes applied. Merge with a merge commit, not squash.

## How to reproduce

```bash
pip install -e ".[dev,lear,viz]"
python -m aem.evaluation.live forecast --root .scratch/modeling/live   # before 12:00 Madrid
python -m aem.evaluation.live score
```
