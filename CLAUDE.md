# CLAUDE.md

Instrucciones para Claude Code en este repo. Léelas antes de cada tarea. Si eres uno de los
agentes de rol (Research, Data, Modeling, Critic), lee también tu ficha en
`.claude/agents/<rol>.md` y `docs/agents.md`.

## Qué es el proyecto

Previsión del precio day-ahead de electricidad en España (OMIE, zona ES) a resolución
cuartohoraria (15 min), con Suiza (CH) más adelante, y un agente que redacta un informe
diario a partir de la previsión. Es un proyecto de portfolio: el rigor del backtest importa
más que el número de modelos.

Arquitectura acordada: un modelo **horario** entrenado con todo el histórico (desde 2019)
más un modelo de **forma intrahoraria** (reparto de la hora en 4 cuartos) entrenado solo
con los datos de 15 min (desde el 01/10/2025).

## Mapa del repo

- `src/aem/data/` descarga y limpieza por fuente (`omie.py`, luego `esios.py`, `entsoe.py`, `meteo.py`)
- `src/aem/features/` retardos, calendario, regresores
- `src/aem/models/` `naive.py`, `lear.py`, `intrahour.py`
- `src/aem/evaluation/` `backtest.py`, `metrics.py`
- `configs/` una config YAML por zona (`es.yaml`)
- `data/raw/` crudos sin tocar (en .gitignore) · `data/processed/` parquets limpios (en git)
- `results/` salidas del backtest (métricas y previsiones, pequeñas, en git)
- `notebooks/` solo exploración y gráficos, sin lógica reutilizable
- `docs/` decisiones (`decisions.md`), organización de agentes (`agents.md`),
  revisión de literatura (`research/`), notas de traspaso (`handoffs/`)
- `.claude/` permisos, hooks, fichas de agentes y skills del proyecto
- `.scratch/` borradores temporales por rol (en .gitignore)

## Comandos

- Instalar: `pip install -e ".[dev]"`
- Tests: `pytest` · Lint: `ruff check src tests`
- Datos OMIE: `python -m aem.data.omie update --days 7` · histórico: `make backfill`

Antes de dar una tarea por terminada: `ruff check src tests` y `pytest` sin errores.

## Reglas de datos (no negociables)

- **Todo en UTC** por dentro (`delivery_start_utc`). Hora de Madrid solo para mostrar.
- **Sin fugas**: para predecir el día D solo se usa información disponible antes del cierre
  de la subasta de D-1 (12:00 CET). Usa previsiones, nunca valores reales de D.
  Cualquier variable nueva necesita un test que lo compruebe.
- Toda serie que sea una **previsión** guarda cuándo se publicó (`published_at_utc`), para
  poder filtrar lo que existía a las 12:00 CET de D-1. Si la fuente no lo da, se documenta
  la hora de publicación verificada en `docs/decisions.md` y se usa esa.
- Los crudos se guardan sin tocar; la limpieza va en una función aparte y testeada.
- Columnas de precio en EUR/MWh: `price_es`, `price_pt`. En OMIE la columna 5 es Portugal
  y la 6 es España.
- Cambio de hora: días de 23/25 horas (92/100 cuartos). Nunca asumas 24/96.
- Almacenamiento: Parquet en `data/processed/` (uno por fuente y dataset,
  `<fuente>_<dataset>.parquet`). Para consultar con SQL se usa DuckDB sobre esos
  parquets; no hay servidor de base de datos.

## Agentes y propiedad de ficheros

Detalle y flujo completo en `docs/agents.md`. Cada rol **solo escribe** en lo suyo; para
tocar algo ajeno, lo dice en su nota de traspaso y lo hace el dueño (o el humano).

| Rol | Escribe en | Solo lee |
|---|---|---|
| Research (puntual) | `docs/research/` | todo |
| Data | `src/aem/data/`, `tests/data/` (y el `tests/test_omie_parser.py` existente), `data/processed/`, `configs/` (sección `sources`), workflows de ingesta (`.github/workflows/omie-daily.yml` y los nuevos) | resto |
| Modeling | `src/aem/features/`, `src/aem/models/`, `src/aem/evaluation/`, `tests/{features,models,evaluation}/`, `results/`, `notebooks/` | `src/aem/data/`, `data/` |
| Critic | comentarios en el PR; tests de fugas en `tests/leakage/` (en su propio PR) | todo |
| Humano / coordinador | `CLAUDE.md`, `.claude/`, `pyproject.toml`, `docs/agents.md`, `README.md` | — |

Ficheros compartidos (cualquiera, con cuidado):

- `docs/decisions.md`: **solo añadir** líneas al final, nunca reescribir las de otros.
- `docs/handoffs/`: un fichero nuevo por tarea, nunca editar el de otro.
- `pyproject.toml`: una dependencia nueva se propone en el PR con el porqué; no se mezcla
  con otra cosa.

## Ficheros temporales y orden de escritura

1. Borradores, descargas de prueba y salidas intermedias en `.scratch/<rol>/` (no va a git,
   y en sesiones en la nube se pierde al cerrar: lo que importe, súbelo a su sitio).
2. Código + tests en las carpetas de tu rol.
3. Si verificaste algo (horario, formato, columna), una línea en `docs/decisions.md`.
4. Nota de traspaso en `docs/handoffs/AAAA-MM-DD-<rol>-<tema>.md` (skill `handoff`).
5. `ruff check src tests` y `pytest` en verde, y PR.

Nunca escribas en `/tmp` ni fuera del repo salvo que el humano lo pida.

## Reglas de trabajo

- Una tarea = una rama = un PR pequeño. No mezcles refactors con funcionalidad nueva.
  Ramas: `<rol>/<tema>` (p. ej. `data/esios-demand`), salvo que la sesión imponga otra.
- Cada PR de Data o Modeling lo revisa un Critic en una **sesión nueva** (nunca la que
  escribió el código), con la skill `leakage-audit` y `/code-review`.
- No cambies ni borres tests para que pasen; si un test parece mal, dilo y para.
- No metas dependencias nuevas sin decir por qué.
- No leas ni pegues ficheros de datos enteros en la conversación; usa `head` o resúmenes.
- Si algo del plan no está verificado (horarios de publicación, formatos), compruébalo con
  datos reales y apúntalo en `docs/decisions.md`.
- Nada de APIs de pago. El pipeline diario corre en GitHub Actions gratis.
- Trabajamos con Claude Pro: como mucho 2–3 sesiones activas a la vez y subagentes solo
  cuando aporten (cada uno gasta cuota).

## Secretos

- Solo en `.env` (local) y GitHub Secrets. Nunca en el código, en commits ni en la salida.
- No leas `.env`, no ejecutes `env`/`printenv` ni hagas `echo` de claves: un hook
  (`.claude/hooks/block_secrets.py`) lo bloquea. En el código, las claves se leen con
  `os.environ["ESIOS_API_KEY"]` y nunca se registran en logs ni en excepciones.
- `.env.example` lista los nombres de las variables, sin valores.

## Estilo

- Python 3.11+, tipado, funciones pequeñas y puras donde se pueda.
- Docstrings y comentarios en español; nombres de código en inglés.
- Commits en imperativo y cortos, con prefijo del área: `data: add ESIOS demand forecast`,
  `model: add LEAR baseline`, `eval: add rolling backtest`, `docs: ...`, `agents: ...`.
