#!/usr/bin/env python3
"""Claude Code PreToolUse hook: blocks Bash commands that would reveal secrets.

Reads the JSON event from stdin. If the command reads ``.env``, dumps the environment or
``echo``es a variable that looks like a key, it exits with code 2 and the reason goes to
stderr (Claude Code shows it to the model and cancels the call). Otherwise it exits 0.

It is a safety net, not a guarantee: the underlying rule lives in ``CLAUDE.md``.
"""

from __future__ import annotations

import json
import re
import sys

# Each pattern comes with the reason the model will see.
_RULES: list[tuple[re.Pattern[str], str]] = [
    (
        # Any reference to .env or .env.<something>, except .env.example
        re.compile(r"(^|[\s/'\"=<])\.env(?!\.example\b)(\.[\w-]+)?\b(?!\w)"),
        "Do not read or touch .env: it holds keys. Use .env.example to see the names.",
    ),
    (
        re.compile(r"(^|[;&|(`]\s*|\s)(printenv|env|export\s+-p|set|declare\s+-x)\s*($|[;&|)`>])"),
        "Do not dump the environment: it may contain keys.",
    ),
    (
        re.compile(r"\bprintenv\b"),
        "Do not use printenv: it may show keys.",
    ),
    (
        re.compile(r"\$\{?\w*(KEY|TOKEN|SECRET|PASSWORD|PASSWD)\w*\}?", re.IGNORECASE),
        "Do not expand key variables in the shell: read them only from code.",
    ),
    (
        re.compile(r"\bgh\s+auth\s+(token|status\s+.*--show-token)", re.IGNORECASE),
        "Do not print GitHub tokens.",
    ),
]


def check_command(command: str) -> str | None:
    """Return the reason for blocking, or ``None`` if the command is acceptable."""
    for pattern, reason in _RULES:
        if pattern.search(command):
            return reason
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if event.get("tool_name") != "Bash":
        return 0
    command = (event.get("tool_input") or {}).get("command", "")
    reason = check_command(command)
    if reason:
        print(f"Blocked by .claude/hooks/block_secrets.py: {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
