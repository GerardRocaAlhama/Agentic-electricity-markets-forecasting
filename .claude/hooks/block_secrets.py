#!/usr/bin/env python3
"""Hook PreToolUse de Claude Code: bloquea comandos de Bash que mostrarían secretos.

Lee el evento JSON por stdin. Si el comando lee ``.env``, vuelca el entorno o hace ``echo``
de una variable con pinta de clave, sale con código 2 y el motivo va a stderr (Claude Code
lo enseña al modelo y cancela la llamada). En otro caso sale con 0.

Es una red de seguridad, no una garantía: la regla de fondo está en ``CLAUDE.md``.
"""

from __future__ import annotations

import json
import re
import sys

# Cada patrón va con el motivo que verá el modelo.
_RULES: list[tuple[re.Pattern[str], str]] = [
    (
        # Cualquier referencia a .env o .env.<algo>, salvo .env.example
        re.compile(r"(^|[\s/'\"=<])\.env(?!\.example\b)(\.[\w-]+)?\b(?!\w)"),
        "No se lee ni se toca .env: contiene claves. Usa .env.example para ver los nombres.",
    ),
    (
        re.compile(r"(^|[;&|(`]\s*|\s)(printenv|env|export\s+-p|set|declare\s+-x)\s*($|[;&|)`>])"),
        "No se vuelca el entorno: puede contener claves.",
    ),
    (
        re.compile(r"\bprintenv\b"),
        "No se usa printenv: puede mostrar claves.",
    ),
    (
        re.compile(r"\$\{?\w*(KEY|TOKEN|SECRET|PASSWORD|PASSWD)\w*\}?", re.IGNORECASE),
        "No se expanden variables de claves en la shell: léelas solo desde el código.",
    ),
    (
        re.compile(r"\bgh\s+auth\s+(token|status\s+.*--show-token)", re.IGNORECASE),
        "No se imprimen tokens de GitHub.",
    ),
]


def check_command(command: str) -> str | None:
    """Devuelve el motivo del bloqueo, o ``None`` si el comando es aceptable."""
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
        print(f"Bloqueado por .claude/hooks/block_secrets.py: {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
