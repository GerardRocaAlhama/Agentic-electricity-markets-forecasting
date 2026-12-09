# research · literature-review · 2026-11-30

**Status:** done
**Branch / PR:** `claude/project-thread-cn55mg` (branch set by the session) · see PR

## What I did

- `docs/research/literature-review.md`: summary, model table, recommended order,
  backtest protocol with a list of pitfalls for the Critic, and 14 references with links.
- Two lines appended to `docs/decisions.md` (model order and one open item).

## What I verified with real data

- Nothing with OMIE data: this is a literature review. The figures quoted come from the
  sources; the ones I could not confirm are marked "unverified" in the document.

## What is left / risks

- Parts of [1] and [8] were read through the reading tool's summaries (the final tables
  were cut off); Lago et al.'s rMAE figures should be checked against the PDF if they are
  going to be quoted in the README.
- I did not read Ziel and Weron (2018) or the detail of arXiv 2511.13603 (transforms in
  volatile periods).
- Dates of the Iberian exception (gas price cap) and of the first negative prices in
  Spain: unverified; check in the data.

## Requests to others

- **Data:** verify and record in `docs/decisions.md` the publication time of each ESIOS
  forecast for D (demand, wind, solar), and whether there are 15-min forecasts.
- **Modeling:** follow the order in §3; hourly target after 01/10/2025 = mean of the
  4 quarters.
- **Critic:** use the pitfall list in §4 together with the `leakage-audit` skill.

## How to reproduce

```bash
# Documentation only; read docs/research/literature-review.md
```
