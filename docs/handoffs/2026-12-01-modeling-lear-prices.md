# Modeling · LEAR horario solo con precios · 2026-12-01

**Estado:** terminado
**Rama / PR:** `claude/project-thread-susxbr` (impuesta por la sesión) · PR pendiente

## Qué hice

- `src/aem/features/price_lags.py`: matriz día local × 24 h (cambios de hora normalizados
  con datos del propio día), retardos, dummies y reparto de 24 previsiones a los periodos
  reales del día (23/24/25 h o 92/96/100 cuartos).
- `src/aem/models/lear.py`: LEAR-ens (ventanas 56/84/728/1456), asinh con mediana/MAD de
  la ventana, LassoLarsIC por hora. Filtra `mat.index < day` aunque el histórico traiga D.
- `src/aem/evaluation/run_lear.py`: backtest 2022-2026 en bloques paralelos (cada bloque
  llama a `run_backtest` con el corte de siempre) y 15 min repitiendo la hora.
- `src/aem/evaluation/plots.py`: gráficos reutilizables.
- `results/lear_prices/` (tablas, DM, metadatos, gráficos y README).

## Qué verifiqué con datos reales

- 0 previsiones vacías en 1.795 días horarios y 365 a 15 min.
- rMAE horario 0,67-0,75 en todos los años 2022-2026; a 15 min 0,765, peor forma que D-1.

## Disponibilidad de los datos (solo Data y Modeling)

| Variable | Fuente | Publicada (UTC) | ¿Disponible a las 12:00 CET de D-1? | Test |
|---|---|---|---|---|
| Precios ES de D-1, D-2, D-3, D-7 | OMIE | 13:00 Madrid del día previo a su entrega | sí | `tests/models/test_lear.py::test_lear_ignores_prices_of_d_and_later`, `::test_lear_drops_rows_of_d_even_if_given`, `tests/features/test_price_lags.py::test_lagged_inputs_never_read_the_day_itself` |
| Dummies de día de la semana | calendario | — | sí | — |

## Qué queda / riesgos

- Mediana/MAD comunes a entradas y salida, calculadas con los precios objetivo de la
  ventana (todas anteriores a D). La variante de epftoolbox normaliza cada columna.
- ~2,4 s por día en un núcleo: el reentreno diario en Actions cabe sin problema; el
  backtest completo, no (se corre en local).
- Siguiente: `models/intrahour.py` (forma de los cuartos) y luego LEAR con exógenas.

## Pido a otros

- Nada.

## Cómo reproducir

```bash
pip install -e ".[dev,lear,viz]"
OMP_NUM_THREADS=1 python -m aem.evaluation.run_lear --jobs 4
pytest tests/features tests/models/test_lear.py
```
