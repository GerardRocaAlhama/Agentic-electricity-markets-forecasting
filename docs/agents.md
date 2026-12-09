# Agent organisation

How the Claude agents work in this repo. The short version is in `CLAUDE.md`; this file
has the reasoning and the full workflow.

## Principles

1. **One role, one folder.** Each agent only writes in its own area. That way two sessions
   running in parallel do not step on each other and every PR is easy to review.
2. **Authors do not review themselves.** The Critic is always a fresh session, without the
   context of whoever wrote the code. That is what lets it catch the "cheats" (data
   leakage, inflated metrics).
3. **State lives in the repo, not in the session.** Sessions close and forget. Whatever
   another session needs to know goes in a handoff note, in `docs/decisions.md` or in the
   code and tests themselves.
4. **Few sessions at a time.** With Claude Pro, 2–3 active at most. Subagents
   (`.claude/agents/`) spend the same quota: use them for well-scoped tasks, not by default.

## Roles

| Role | When | Card | Delivers |
|---|---|---|---|
| Research | Once at the start (and occasionally if a method question comes up) | `.claude/agents/research.md` | `docs/research/literature-review.md` with which models to try and in what order |
| Data | Now, in parallel with Research | `.claude/agents/data.md` | One PR per source: ESIOS, ENTSO-E, Open-Meteo, DuckDB query |
| Modeling | Once there is data from at least one forecast source | `.claude/agents/modeling.md` | One PR per model or piece of the backtest |
| Critic | On every Data or Modeling PR | `.claude/agents/critic.md` | A review on the PR (approve / request changes) and, if needed, a PR with tests in `tests/leakage/` |

Each card in `.claude/agents/` works in two ways:

- **As its own thread/session** (the usual way): open a session and start with
  "Act as the <role> agent described in `.claude/agents/<role>.md`. Task: ...".
- **As a subagent** inside another session (`Agent` with `subagent_type: <role>`), for
  short jobs. The Critic fits this well: a Modeling session can launch a clean Critic
  before opening the PR, although the official review still happens in a fresh session.

## Order of work

```
Research ─────────────► docs/research/literature-review.md ─┐
Data: ESIOS → ENTSO-E → Open-Meteo → DuckDB view ───────────┤
                                                            ▼
Modeling: naive → backtest → hourly LEAR → intra-hour shape → (others per Research)
              ▲          ▲            ▲                ▲
Critic:  reviews every Data and Modeling PR before merge
```

1. Research and Data start at the same time.
2. Modeling starts with the naive and the backtest (they only need OMIE), and adds
   regressors as Data delivers them.
3. No Data or Modeling PR is merged without the Critic's review.

## File ownership

| Path | Owner | Notes |
|---|---|---|
| `src/aem/data/`, `tests/data/`, `tests/test_omie_parser.py` | Data | |
| `data/processed/` | Data (and the daily Action) | Nobody else writes parquets here |
| `configs/*.yaml` → `sources` | Data | The other keys (`target`, dates) belong to the human |
| `.github/workflows/omie-daily.yml` and new ingestion workflows | Data | `ci.yml` belongs to the human |
| `src/aem/features/`, `src/aem/models/`, `src/aem/evaluation/` | Modeling | |
| `tests/features/`, `tests/models/`, `tests/evaluation/` | Modeling | |
| `results/`, `notebooks/` | Modeling | `results/` only holds small outputs (metric CSV/JSON) |
| `tests/leakage/` | Critic | In its own PRs, never inside the PR it reviews |
| `tests/tooling/` | Human / coordinator | Tests for the `.claude/` hooks |
| `docs/research/` | Research | |
| `docs/decisions.md` | Everyone | Append only |
| `docs/handoffs/` | Everyone | One new file per task |
| `CLAUDE.md`, `.claude/`, `docs/agents.md`, `pyproject.toml`, `README.md`, `ci.yml` | Human / coordinator | Agents propose changes in their handoff note |

If an agent needs to change something it does not own (e.g. Modeling needs a new column
in a parquet), **it does not touch it**: it asks in its handoff note, under "Requests to
others", and the owner does it in their own PR.

## Temporary files

- Each role uses `.scratch/<role>/` (`.scratch/` is in `.gitignore`). Test downloads,
  intermediate CSVs and exploration charts go there.
- In cloud sessions the container is wiped on close: anything worth keeping is moved to
  its final place and committed in the PR.
- Nothing in `/tmp` or outside the repo.

## Write order within a task

1. Branch `<role>/<topic>`.
2. Exploration in `.scratch/<role>/`.
3. Code and tests in the role's folders.
4. One line in `docs/decisions.md` for each thing verified or decided.
5. Handoff note `docs/handoffs/YYYY-MM-DD-<role>-<topic>.md` (skill `handoff`).
6. `ruff check src tests` and `pytest` green.
7. Small PR. The body links the handoff note.
8. Critic in a fresh session: skill `leakage-audit` + `/code-review`.

## Skills and commands

Project skills (`.claude/skills/`):

| Skill | Who | What for |
|---|---|---|
| `handoff` | Everyone | Write the handoff note when closing a task |
| `add-data-source` | Data | Checklist for adding a source (raw, cleaning, `published_at_utc`, tests, parquet) |
| `leakage-audit` | Critic | Leakage and metrics audit before approving a PR |

Built into Claude Code:

| Command | When |
|---|---|
| `/code-review` | Critic, on every PR (`medium` level by default; `high` on backtest PRs) |
| `/security-review` | PRs that touch workflows, downloads or key handling |
| `/simplify` | Optional, by the author before opening a large PR |
| `/fewer-permission-prompts` | Now and then, to extend the permission list with what keeps repeating |

## Permissions

`.claude/settings.json` (in git) pre-approves what is safe and repetitive: reading and
searching, `pytest`, `ruff`, `make test/lint/ingest`, `python -m aem...`, git without
history rewriting, and the data and paper websites. It blocks reading `.env`, printing the
environment, `git push --force`, `git reset --hard` and `rm -rf`. Everything else asks.

The hook `.claude/hooks/block_secrets.py` checks every Bash command and stops those that
would reveal keys (`cat .env`, `printenv`, `echo $ESIOS_API_KEY`...). Personal settings
go in `.claude/settings.local.json` (not in git).
