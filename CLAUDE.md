# CLAUDE.md

Instrucciones para Claude Code en este repo. Léelas antes de cada tarea.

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
- `notebooks/` solo exploración y gráficos, sin lógica reutilizable
- `docs/` decisiones y tutorial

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
- Los crudos se guardan sin tocar; la limpieza va en una función aparte y testeada.
- Columnas de precio en EUR/MWh: `price_es`, `price_pt`. En OMIE la columna 5 es Portugal
  y la 6 es España.
- Cambio de hora: días de 23/25 horas (92/100 cuartos). Nunca asumas 24/96.

## Reglas de trabajo

- Una tarea = una rama = un PR pequeño. No mezcles refactors con funcionalidad nueva.
- No cambies ni borres tests para que pasen; si un test parece mal, dilo y para.
- No metas dependencias nuevas sin decir por qué.
- No leas ni pegues ficheros de datos enteros en la conversación; usa `head` o resúmenes.
- Si algo del plan no está verificado (horarios de publicación, formatos), compruébalo con
  datos reales y apúntalo en `docs/decisions.md`.
- Nada de APIs de pago. El pipeline diario corre en GitHub Actions gratis.
- Secretos solo en `.env` (local) y GitHub Secrets. Nunca en el código ni en commits.

## Estilo

- Python 3.11+, tipado, funciones pequeñas y puras donde se pueda.
- Docstrings y comentarios en español; nombres de código en inglés.
- Commits en imperativo y cortos: `data: add ESIOS demand forecast`.
