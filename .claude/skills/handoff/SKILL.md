---
name: handoff
description: Write a task's handoff note in docs/handoffs/ so the next session (which remembers nothing) can carry on. Use it when finishing, abandoning or getting blocked on any task, before opening the PR.
---

# Handoff note

1. Create `docs/handoffs/YYYY-MM-DD-<role>-<topic>.md` (today's date, role in lower case:
   `research`, `data`, `modeling`, `critic`). If it already exists, add `-2`.
2. Copy the structure of `docs/handoffs/_template.md` and fill it in:
   - Honest **Status**: done, partial or blocked.
   - **What I did**: facts, with file paths. Do not narrate the process.
   - **What I verified**: only what was checked against real data, with its line in
     `docs/decisions.md`.
   - **Availability**: mandatory if you added or use new variables.
   - **What is left / risks**: what you did not do and what might be wrong.
   - **Requests to others**: changes in files outside your role, with the owning role.
   - **How to reproduce**: exact commands.
3. Do not edit other people's notes. Do not paste data or secrets.
4. Link the note in the PR body.
