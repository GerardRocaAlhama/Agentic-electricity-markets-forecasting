# data · ENTSO-E, Open-Meteo, hueco de OMIE y esqueleto de ESIOS · 2026-11-30

**Estado:** terminado (falta la revisión del Critic). ESIOS solo esqueleto, esperando el token.
**Rama / PR:** `claude/project-thread-69k5pg` (rama impuesta por la sesión) · ver PR

## Qué hice

- `src/aem/data/availability.py`: `cutoff_utc(D)` (12:00 Madrid de D-1) y
  `available_as_of(df, D)`, que filtra por `published_at_utc`.
- `src/aem/data/entsoe.py`: cliente de la API REST sin dependencias nuevas (XML propio).
  Datasets `da_prices` (ES, PT, FR), `load_forecast`, `load_actual`, `ws_forecast`,
  `generation_actual` y `flows` (ES↔FR, ES↔PT). Crudos por mes en `data/raw/entsoe/`.
  CLI `backfill | update | rebuild | probe`.
- `src/aem/data/meteo.py`: Open-Meteo Previous Runs (`ecmwf_ifs025`), 12 puntos en
  `configs/es.yaml`, variables `temperature_2m`, `wind_speed_100m`,
  `shortwave_radiation` y `cloud_cover` con antelación de 1 y 2 días.
- `src/aem/data/partitioned.py`: un parquet por mes y `upsert` que solo reescribe los meses
  que cambian.
- `src/aem/data/omie.py`: prueba también la versión `.3` del fichero diario, añade la
  columna `source` y el comando `fill-gaps` (rellena con ENTSO-E si OMIE no tiene el día).
- `src/aem/data/esios.py`: esqueleto con lectura del token y descarga; sin parser.
- Workflows `entsoe-daily.yml` (probe a las 07:30, 08:30 y 09:30 UTC, update a las 17:45 UTC)
  y `meteo-daily.yml` (06:15 UTC).
- Datos en `data/processed/`: ENTSO-E 2019→hoy y meteo desde 02/2024, ~33 MB en total.

## Qué verifiqué con datos reales

Lo verifiqué con un workflow temporal en GitHub Actions, porque la sesión no llega a las
fuentes y el token solo está en Actions. Cada punto tiene su línea en `docs/decisions.md`.

- OMIE 2025-10-30 solo existe como `.3`.
- ENTSO-E A44 de ES mezcla el day-ahead (A01) con las IDA (A07). Ahora se filtra, y los
  precios ES y PT coinciden con OMIE en los 100.155 periodos de 2019-2026.
- Hay días de 92 y 100 cuartos en los cambios de hora de todos los datasets, y se ve el paso
  de 60 a 15 min por dataset.
- Probe a las 16:44 de Madrid: la carga de D+1 ya estaba publicada y la eólica/solar no.
- MAPE de la previsión de carga D-1 contra la real: 1,48 % (como sanity check).

## Disponibilidad de los datos

| Variable | Fuente | Publicada (UTC) | ¿Disponible a las 12:00 de D-1? | Test |
|---|---|---|---|---|
| Previsión de carga ES de D | ENTSO-E A65/A01 | 10:00 Madrid de D-1 (plazo legal) | sí | `tests/data/test_entsoe.py::test_no_leak_load_forecast_of_d_is_available` |
| Previsión eólica/solar ES de D | ENTSO-E A69/A01 | 18:00 Madrid de D-1 (plazo legal, Art. 14.2.d) | **no** (solo la de D-1) | `::test_no_leak_wind_solar_forecast_of_d_is_not_available` |
| Precios ES/PT/FR de D | ENTSO-E A44 | 13:00 Madrid de D-1 | no (solo hasta D-1) | `::test_no_leak_prices_of_d_not_available` |
| Carga, generación y flujos reales | ENTSO-E A65/A16, A75, A11 | 01:00 Madrid del día siguiente (cota conservadora, ver decisions) | solo hasta D-2 | `::test_no_leak_actuals_only_up_to_d_minus_2` |
| Meteo, antelación de 2 días | Open-Meteo Previous Runs | inicio + 1 h − 48 h + 10 h | sí, todo D | `tests/data/test_meteo.py::test_no_leak_lead2_covers_whole_day_lead1_does_not` |
| Meteo, antelación de 1 día | Open-Meteo Previous Runs | inicio + 1 h − 24 h + 10 h | solo las primeras horas de D | ídem |

## Qué queda / riesgos

- **Eólica/solar:** ENTSO-E no sirve para D. Las alternativas son ESIOS (en cuanto llegue el
  token) o la meteo como sustituto.
- Los reales de D-1 quedan fuera hasta medir con `probe` el retraso y las revisiones de REE.
  Cuando haya unas semanas de snapshots, se puede relajar la cota.
- `published_at_utc` de las previsiones de ENTSO-E es el plazo legal, no la hora observada, y la API da la
  última versión. Si REE revisa una previsión después del corte, hay una fuga pequeña.
  El probe diario guarda una huella de los valores para detectar revisiones.
- El retraso de 10 h de la meteo es una cota sin verificar.
- Falta la capa DuckDB (`store.py`), que va en su propio PR con la dependencia `duckdb`.

## Pido a otros

- **Humano/coordinador:** `omie_da_prices.parquet` se reescribe entero en cada commit
  diario. Convendría pasarlo también a meses (lo hago yo en un PR de Data si os parece
  bien). Además, `CLAUDE.md` dice "uno por fuente y dataset, `<fuente>_<dataset>.parquet`":
  habría que actualizarlo a directorios mensuales.
- **Modeling:** leed los directorios con `pd.read_parquet("data/processed/entsoe_<x>/")` y
  filtrad siempre con `aem.data.availability.available_as_of`. La generación real va en
  ancho (`<tecnología>_mw`).
- **Critic:** mirad sobre todo el filtro A01/A07 de precios y las cotas de `published_at_utc`.

## Cómo reproducir

```bash
pip install -e ".[dev]"
ruff check src tests && pytest
export ENTSOE_API_KEY=...   # en .env, nunca en la línea de comandos compartida
python -m aem.data.entsoe backfill --start 2019-01-01
python -m aem.data.entsoe probe
python -m aem.data.meteo backfill --start 2024-01-01
python -m aem.data.omie fill-gaps
```

## Revisión del Critic (PR #3)

Cambios: eólica/solar a las 18:00; reales con cota conservadora (hasta D-2); `probe` con la
carga real de hoy y snapshots de valores; radiación alineada con la hora de entrega; OMIE
con versiones .3→.1 en el nombre del crudo; `check_quality` avisa de días incompletos;
`omie-daily.yml` hace `pull --rebase` antes de subir. Los parquets guardados se recalcularon
con las reglas nuevas.
