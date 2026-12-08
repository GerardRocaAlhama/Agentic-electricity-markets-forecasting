# Modeling · forma intrahoraria · 2026-12-01

**Estado:** terminado
**Rama / PR:** `claude/project-thread-susxbr` (impuesta por la sesión) · PR pendiente

## Qué hice

- `src/aem/features/intrahour.py`: desviaciones cuarto − media horaria por franja local,
  variables `dev_d1`, `dev_d7`, `dev_mean7`, `dev_mean28` (todas con días anteriores),
  pendiente del nivel (unilateral en los bordes del día).
- `src/aem/models/intrahour.py`: `IntrahourShape` (4 LassoLarsIC, reentreno diario),
  `LevelProfile28` y `LevelFlat`. El nivel se lee de previsiones ya emitidas y se rechaza
  si su `published_at_utc` es posterior al corte de D.
- `src/aem/evaluation/run_intrahour.py` y `results/lear_shape/` (tablas, DM, gráficos,
  incluido un día cuarto a cuarto).

## Qué verifiqué con datos reales

- 0 previsiones vacías en 365 días (incluidos 29/03 y 25/10/2026).
- La media horaria de `lear_shape` coincide con LEAR (test sintético y por construcción).

## Disponibilidad de los datos (solo Data y Modeling)

| Variable | Fuente | Publicada (UTC) | ¿Disponible a las 12:00 CET de D-1? | Test |
|---|---|---|---|---|
| Forma de precios D-1, D-7, medias 7/28 días | OMIE | 13:00 Madrid del día previo a su entrega | sí | `tests/features/test_intrahour_features.py::test_features_use_only_previous_days`, `tests/models/test_intrahour.py::test_shape_ignores_prices_of_d_and_later`, `::test_shape_drops_rows_of_d_even_if_given` |
| Pendiente de LEAR de D | previsión propia | corte de D (12:00 Madrid D-1) | sí | `tests/models/test_intrahour.py::test_level_published_after_cutoff_is_rejected`, `tests/features/test_intrahour_features.py::test_slope_is_one_sided_at_day_edges` |

## Qué queda / riesgos

- `run_intrahour` depende de `results/lear_prices/hourly/forecasts.parquet`: si LEAR
  cambia, hay que regenerar primero LEAR y luego la forma.
- Siguiente paso aprobado: forma de la previsión de carga de ENTSO-E (15 min, 10:00 D-1)
  como variable extra, con su test de no-fuga. Después, LEAR con exógenas.

## Pido a otros

- Nada.

## Cómo reproducir

```bash
pip install -e ".[dev,lear,viz]"
python -m aem.evaluation.run_intrahour --jobs 4
pytest tests/features/test_intrahour_features.py tests/models/test_intrahour.py
```
