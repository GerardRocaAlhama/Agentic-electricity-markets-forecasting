# Organización de agentes

Cómo trabajan los agentes de Claude en este repo. La versión corta está en `CLAUDE.md`;
aquí va el porqué y el flujo completo.

## Principios

1. **Un rol, una carpeta.** Cada agente solo escribe en lo suyo. Así dos sesiones en
   paralelo no se pisan y cada PR es fácil de revisar.
2. **El que escribe no se revisa.** El Critic es siempre una sesión nueva, sin el contexto
   de quien escribió el código. Es lo que permite pillar las "trampas" (fugas de datos,
   métricas infladas).
3. **El estado vive en el repo, no en la sesión.** Las sesiones se cierran y se olvidan. Lo
   que otra sesión necesite saber va en una nota de traspaso, en `docs/decisions.md` o en
   el propio código y tests.
4. **Pocas sesiones a la vez.** Con Claude Pro, como mucho 2–3 activas. Los subagentes
   (`.claude/agents/`) gastan la misma cuota: úsalos para tareas acotadas, no por defecto.

## Roles

| Rol | Cuándo | Ficha | Entrega |
|---|---|---|---|
| Research | Una vez al principio (y puntualmente si surge una duda de método) | `.claude/agents/research.md` | `docs/research/literature-review.md` con qué modelos probar y en qué orden |
| Data | Ahora, en paralelo a Research | `.claude/agents/data.md` | Un PR por fuente: ESIOS, ENTSO-E, Open-Meteo, consulta DuckDB |
| Modeling | Cuando haya datos de al menos una fuente de previsiones | `.claude/agents/modeling.md` | Un PR por modelo o pieza del backtest |
| Critic | En cada PR de Data o Modeling | `.claude/agents/critic.md` | Revisión en el PR (aprobar / pedir cambios) y, si hace falta, un PR con tests en `tests/leakage/` |

Cada ficha de `.claude/agents/` sirve de dos formas:

- **Como hilo/sesión propia** (lo normal): abre una sesión y empieza con
  "Actúa como el agente <rol> descrito en `.claude/agents/<rol>.md`. Tarea: ...".
- **Como subagente** dentro de otra sesión (`Agent` con `subagent_type: <rol>`), para
  encargos cortos. El Critic encaja bien así: una sesión de Modeling puede lanzar un Critic
  limpio antes de abrir el PR, aunque la revisión oficial sigue siendo en sesión nueva.

## Orden de trabajo

```
Research ─────────────► docs/research/literature-review.md ─┐
Data: ESIOS → ENTSO-E → Open-Meteo → vista DuckDB ──────────┤
                                                            ▼
Modeling: naive → backtest → LEAR horario → forma intrahoraria → (otros según Research)
              ▲          ▲            ▲                ▲
Critic:  revisa cada PR de Data y de Modeling antes del merge
```

1. Research y Data arrancan a la vez.
2. Modeling empieza por el ingenuo y el backtest (solo necesitan OMIE), y añade regresores
   según Data los vaya entregando.
3. Ningún PR de Data o Modeling se fusiona sin la revisión del Critic.

## Propiedad de ficheros

| Ruta | Dueño | Notas |
|---|---|---|
| `src/aem/data/`, `tests/data/`, `tests/test_omie_parser.py` | Data | |
| `data/processed/` | Data (y el Action diario) | Nadie más escribe parquets aquí |
| `configs/*.yaml` → `sources` | Data | El resto de claves (`target`, fechas) son del humano |
| `.github/workflows/omie-daily.yml` y nuevos de ingesta | Data | `ci.yml` es del humano |
| `src/aem/features/`, `src/aem/models/`, `src/aem/evaluation/` | Modeling | |
| `tests/features/`, `tests/models/`, `tests/evaluation/` | Modeling | |
| `results/`, `notebooks/` | Modeling | `results/` solo salidas pequeñas (CSV/JSON de métricas) |
| `tests/leakage/` | Critic | En PRs propios, nunca dentro del PR que revisa |
| `tests/tooling/` | Humano / coordinador | Tests de los hooks de `.claude/` |
| `docs/research/` | Research | |
| `docs/decisions.md` | Todos | Solo añadir al final |
| `docs/handoffs/` | Todos | Un fichero nuevo por tarea |
| `CLAUDE.md`, `.claude/`, `docs/agents.md`, `pyproject.toml`, `README.md`, `ci.yml` | Humano / coordinador | Los agentes proponen cambios en su nota de traspaso |

Si un agente necesita cambiar algo que no es suyo (p. ej. Modeling necesita una columna
nueva en un parquet), **no lo toca**: lo pide en su nota de traspaso, sección "Pido a
otros", y el dueño lo hace en su propio PR.

## Ficheros temporales

- Cada rol usa `.scratch/<rol>/` (`.scratch/` está en `.gitignore`). Ahí van descargas de
  prueba, CSVs intermedios, gráficos de exploración.
- En sesiones en la nube el contenedor se borra al cerrar: lo que valga la pena se mueve a
  su sitio definitivo y se sube en el PR.
- Nada en `/tmp` ni fuera del repo.

## Orden de escritura dentro de una tarea

1. Rama `<rol>/<tema>`.
2. Exploración en `.scratch/<rol>/`.
3. Código y tests en las carpetas del rol.
4. Una línea en `docs/decisions.md` por cada cosa verificada o decidida.
5. Nota de traspaso `docs/handoffs/AAAA-MM-DD-<rol>-<tema>.md` (skill `handoff`).
6. `ruff check src tests` y `pytest` en verde.
7. PR pequeño. El cuerpo enlaza la nota de traspaso.
8. Critic en sesión nueva: skill `leakage-audit` + `/code-review`.

## Skills y comandos

Del proyecto (`.claude/skills/`):

| Skill | Quién | Para qué |
|---|---|---|
| `handoff` | Todos | Escribir la nota de traspaso al cerrar una tarea |
| `add-data-source` | Data | Checklist para añadir una fuente (crudo, limpieza, `published_at_utc`, tests, parquet) |
| `leakage-audit` | Critic | Auditoría de fugas y de métricas antes de aprobar un PR |

Integrados de Claude Code:

| Comando | Cuándo |
|---|---|
| `/code-review` | Critic, en cada PR (nivel `medium` por defecto; `high` en PRs de backtest) |
| `/security-review` | PRs que tocan workflows, descargas o manejo de claves |
| `/simplify` | Opcional, el autor antes de abrir un PR grande |
| `/fewer-permission-prompts` | De vez en cuando, para ampliar la lista de permisos con lo que se repite |

## Permisos

`.claude/settings.json` (en git) preaprueba lo seguro y repetitivo: leer y buscar,
`pytest`, `ruff`, `make test/lint/ingest`, `python -m aem...`, git sin reescritura de
historia y las webs de datos y papers. Bloquea leer `.env`, imprimir el entorno, `git push
--force`, `git reset --hard` y `rm -rf`. Lo demás pregunta.

El hook `.claude/hooks/block_secrets.py` revisa cada comando de Bash y para los que
mostrarían claves (`cat .env`, `printenv`, `echo $ESIOS_API_KEY`...). Ajustes personales
van en `.claude/settings.local.json` (no va a git).
