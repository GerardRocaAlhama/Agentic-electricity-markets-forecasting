---
name: add-data-source
description: Checklist para añadir una fuente de datos nueva (ESIOS, ENTSO-E, Open-Meteo u otra) a src/aem/data con crudos intactos, limpieza testeada, hora de publicación y parquet en data/processed. Úsala como agente Data.
---

# Añadir una fuente de datos

Toma `src/aem/data/omie.py` como modelo de estructura.

1. **Rama** `data/<fuente>-<dataset>`. Borradores en `.scratch/data/`.
2. **Verifica antes de programar**, con una descarga real pequeña:
   - formato y unidades (MW, MWh, EUR/MWh, ºC…);
   - zona horaria de los timestamps y resolución (60 o 15 min);
   - **cuándo se publica** cada previsión (hora UTC) y si la API da la versión antigua
     (la que existía a las 12:00 CET de D-1) o solo la última.
   Apunta cada cosa en `docs/decisions.md` (solo añadir líneas).
3. **Módulo** `src/aem/data/<fuente>.py` con funciones separadas:
   - `download_*` → guarda el crudo sin tocar en `data/raw/<fuente>/`;
   - `parse_*` → función pura, crudo → `DataFrame` limpio;
   - `update` / `backfill` como CLI (`python -m aem.data.<fuente> ...`).
4. **Esquema del parquet** `data/processed/<fuente>_<dataset>.parquet`:
   - `delivery_start_utc` tz-aware UTC;
   - columnas de valor con unidad clara en el nombre o en el docstring;
   - `published_at_utc` si es una previsión (o la hora documentada en el paso 2).
5. **Tests** en `tests/data/test_<fuente>.py`, con un fichero de ejemplo pequeño en
   `tests/data/fixtures/` (nunca llamadas de red en los tests):
   - parseo de un día normal y de los días de 23 y 25 horas;
   - UTC correcto;
   - **test de no-fuga**: para un D dado, todo lo seleccionado tiene
     `published_at_utc` < 12:00 CET de D-1.
6. **Claves**: `os.environ["<FUENTE>_API_KEY"]`, nombre añadido a `.env.example` (sin valor)
   y al workflow como `secrets.<NOMBRE>`. Nunca imprimas la clave ni la metas en URLs de log.
7. **Pipeline diario**: si la fuente debe actualizarse a diario, añade el paso al workflow
   de ingesta. Respeta el horario de publicación verificado.
8. **Config**: añade la ruta en `configs/es.yaml` → `sources`.
9. `ruff check src tests` y `pytest` en verde. Skill `handoff` con la tabla de
   disponibilidad. PR pequeño; pide revisión del Critic.
