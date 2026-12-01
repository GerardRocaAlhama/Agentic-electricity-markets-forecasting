# Modeling · ingenuos y backtest · 2026-12-01

**Estado:** terminado
**Rama / PR:** `claude/project-thread-susxbr` (impuesta por la sesión) · PR pendiente de número

## Qué hice

- `src/aem/models/base.py`: protocolo `Model` (`fit`, `predict(history, target_utc)`) y
  `InsufficientHistoryError` (el backtest deja NaN ese día; cualquier otro error aborta).
- `src/aem/models/naive.py`: `NaiveSimilarDay` (D-7 lun/sáb/dom, D-1 resto), `NaiveLag(1)`
  y `NaiveLag(7)`, emparejando por hora de reloj de Madrid (días de 23/25 h tratados).
- `src/aem/evaluation/backtest.py`: walk-forward diario; histórico filtrado con
  `available_as_of` y comprobado con `check_no_leakage` en cada día; salida larga con
  `published_at_utc` = corte de D.
- `src/aem/evaluation/metrics.py`: MAE, RMSE, sMAPE, rMAE, MAE de forma a 15 min, DM con
  pérdida diaria. `summarize` compara todos los modelos sobre los mismos periodos.
- `src/aem/evaluation/run_naive.py` + `results/naive/` (tablas, DM, metadatos, gráficos).

## Qué verifiqué con datos reales

- OMIE ES: 2.465 días horarios + 427 a 15 min, sin huecos ni NaN; 1 día de 92 y 2 de 100
  cuartos. Backtest sin previsiones vacías (incluido el 25/10/2026, de 25 h).
- D-1 bate al día similar en todos los años 2019-2026 (líneas en `docs/decisions.md`).

## Disponibilidad de los datos (solo Data y Modeling)

| Variable | Fuente | Publicada (UTC) | ¿Disponible a las 12:00 CET de D-1? | Test |
|---|---|---|---|---|
| Precio ES de D-1 y anteriores | OMIE | 13:00 Madrid del día previo a su entrega (cota) | sí (D-1 sale en D-2) | `tests/evaluation/test_backtest.py::test_history_stops_at_d_minus_1_and_before_cutoff`, `::test_forecasts_do_not_depend_on_prices_of_d` |

## Qué queda / riesgos

- Los gráficos usan `matplotlib`, que no está en `pyproject.toml` (se importa solo al
  dibujar). Propuesta: extra `viz = ["matplotlib>=3.8"]`, en su propio PR.
- Siguiente: `models/lear.py` horario solo con precios (asinh, ventanas 56/84/728/1456,
  validación 2023), comparado con estos ingenuos en el test horario desde 2024.
- El bucle horario tarda ~50 s (2.900 días); para LEAR con 4 ventanas habrá que vigilar
  el tiempo en Actions.

## Pido a otros

- **Humano:** añadir el extra `viz` (matplotlib) a `pyproject.toml`.
- **Data:** si se puede, guardar en el parquet de OMIE la hora real de publicación (o
  verificarla) para sustituir la cota de las 13:00.

## Cómo reproducir

```bash
pip install -e ".[dev]" matplotlib
python -m aem.evaluation.run_naive          # ~1 min, escribe results/naive/{qh,hourly}
pytest tests/models tests/evaluation
```
