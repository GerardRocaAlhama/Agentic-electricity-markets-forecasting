# CLAUDE.md

Instructions for Claude Code in this repo. Read them before every task. If you are one of
the role agents (Research, Data, Modeling, Critic), also read your card in
`.claude/agents/<role>.md` and `docs/agents.md`.

## What the project is

Day-ahead electricity price forecasting for Spain (OMIE, ES zone) at quarter-hour
resolution (15 min), with Switzerland (CH) later, and an agent that writes a daily report
from the forecast. It is a portfolio project: backtest rigour matters more than the number
of models.

Agreed architecture: an **hourly** model trained on the full history (since 2019) plus an
**intra-hour shape** model (split of the hour into 4 quarters) trained only on the 15-min
data (since 01/10/2025).

## Repo map

- `src/aem/data/` download and cleaning per source (`omie.py`, then `esios.py`, `entsoe.py`, `meteo.py`)
- `src/aem/features/` lags, calendar, regressors
- `src/aem/models/` `naive.py`, `lear.py`, `intrahour.py`
- `src/aem/evaluation/` `backtest.py`, `metrics.py`
- `configs/` one YAML config per zone (`es.yaml`)
- `data/raw/` untouched raw files (in .gitignore) · `data/processed/` clean parquets (in git)
- `results/` backtest outputs (metrics and forecasts, small, in git)
- `notebooks/` exploration and charts only, no reusable logic
- `docs/` decisions (`decisions.md`), agent organisation (`agents.md`),
  literature review (`research/`), handoff notes (`handoffs/`)
- `.claude/` permissions, hooks, agent cards and project skills
- `.scratch/` temporary drafts per role (in .gitignore)

## Commands

- Install: `pip install -e ".[dev]"`
- Tests: `pytest` · Lint: `ruff check src tests`
- Data: the hourly `Data pipeline` workflow updates every source (runbook in
  `docs/data-pipeline.md`) · OMIE by hand: `python -m aem.data.omie update --days 7` ·
  history: `make backfill`

Before calling a task done: `ruff check src tests` and `pytest` with no errors.

## Data rules (non-negotiable)

- **Everything in UTC** internally (`delivery_start_utc`). Madrid time only for display.
- **No leakage**: to forecast day D, only information available before the D-1 auction
  closes (12:00 CET) is used. Use forecasts, never actual values of D.
  Every new feature needs a test that checks this.
- Every series that is a **forecast** stores when it was published (`published_at_utc`),
  so what existed at 12:00 CET on D-1 can be filtered. If the source does not provide it,
  the verified publication time is documented in `docs/decisions.md` and that is used.
- Raw files are stored untouched; cleaning goes in a separate, tested function.
- Price columns in EUR/MWh: `price_es`, `price_pt`. In OMIE column 5 is Portugal and
  column 6 is Spain.
- DST changes: 23/25-hour days (92/100 quarters). Never assume 24/96.
- Storage: Parquet in `data/processed/` (one per source and dataset,
  `<source>_<dataset>.parquet`). SQL queries use DuckDB over those parquets; there is no
  database server.

## Agents and file ownership

Details and the full workflow in `docs/agents.md`. Each role **only writes** in its own
area; to touch someone else's, it says so in its handoff note and the owner (or the human)
does it.

| Role | Writes in | Read only |
|---|---|---|
| Research (one-off) | `docs/research/` | everything |
| Data | `src/aem/data/`, `tests/data/` (and the existing `tests/test_omie_parser.py`), `data/processed/`, `configs/` (`sources` section), the ingestion workflow (`.github/workflows/data-pipeline.yml`) | the rest |
| Modeling | `src/aem/features/`, `src/aem/models/`, `src/aem/evaluation/`, `tests/{features,models,evaluation}/`, `results/`, `notebooks/` | `src/aem/data/`, `data/` |
| Critic | PR comments; leakage tests in `tests/leakage/` (in its own PR) | everything |
| Human / coordinator | `CLAUDE.md`, `.claude/`, `pyproject.toml`, `docs/agents.md`, `README.md` | — |

Shared files (anyone, with care):

- `docs/decisions.md`: **append** lines at the end only, never rewrite other people's.
- `docs/handoffs/`: one new file per task, never edit someone else's.
- `pyproject.toml`: a new dependency is proposed in the PR with the reason; it is not
  mixed with anything else.

## Temporary files and write order

1. Drafts, test downloads and intermediate outputs in `.scratch/<role>/` (not in git, and
   in cloud sessions it is lost on close: whatever matters, commit it to its place).
2. Code + tests in your role's folders.
3. If you verified something (schedule, format, column), one line in `docs/decisions.md`.
4. Handoff note in `docs/handoffs/YYYY-MM-DD-<role>-<topic>.md` (skill `handoff`).
5. `ruff check src tests` and `pytest` green, and a PR.

Never write in `/tmp` or outside the repo unless the human asks.

## Working rules

- One task = one branch = one small PR. Do not mix refactors with new functionality.
  Branches: `<role>/<topic>` (e.g. `data/esios-demand`), unless the session imposes another.
- Every Data or Modeling PR is reviewed by a Critic in a **fresh session** (never the one
  that wrote the code), with the `leakage-audit` skill and `/code-review`.
- Do not change or delete tests to make them pass; if a test looks wrong, say so and stop.
- Do not add new dependencies without saying why.
- Do not read or paste whole data files into the conversation; use `head` or summaries.
- If something in the plan is not verified (publication times, formats), check it with
  real data and record it in `docs/decisions.md`.
- No paid APIs. The daily pipeline runs on free GitHub Actions.
- We work with Claude Pro: at most 2–3 active sessions at once, and subagents only when
  they add value (each one spends quota).
- Write code, comments, docstrings, docs and commit messages in **English**.

## Secrets

- Only in `.env` (local) and GitHub Secrets. Never in code, commits or output.
- Do not read `.env`, do not run `env`/`printenv` or `echo` keys: a hook
  (`.claude/hooks/block_secrets.py`) blocks it. In code, keys are read with
  `os.environ["ESIOS_API_KEY"]` and are never logged or put in exceptions.
- `.env.example` lists the variable names, without values.

## Style

- Python 3.11+, typed, small and pure functions where possible.
- Docstrings and comments in English; code names in English.
- Commits in the imperative and short, prefixed with the area: `data: add ESIOS demand forecast`,
  `model: add LEAR baseline`, `eval: add rolling backtest`, `docs: ...`, `agents: ...`.
