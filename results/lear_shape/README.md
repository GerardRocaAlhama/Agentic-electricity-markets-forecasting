# Forma intrahoraria sobre LEAR: resultados del backtest a 15 min

Generado con `python -m aem.evaluation.run_intrahour --jobs 4` (código en el commit
`e9acc78`, config `configs/es.yaml`, ~3 min). Nivel horario: `results/lear_prices/hourly`.
Test 2025-12-01 a 2026-11-30 (365 días, 35.040 cuartos). Corte: 12:00 de Madrid de D-1.

**Modelo** (`lear_shape`): previsión = LEAR horario + forma. La forma son 4 Lasso (uno por
cuarto de la hora, λ por AIC) sobre la desviación del cuarto respecto a su hora, con
`dev_d1`, `dev_d7`, `dev_mean7`, `dev_mean28` (misma franja de reloj de Madrid) y la
pendiente de LEAR alrededor de la hora. Reentreno diario con todos los días a 15 min
anteriores a D. La forma se recentra en cada hora: la media horaria es la de LEAR.

| Modelo | MAE | RMSE | rMAE | MAE forma |
|---|---:|---:|---:|---:|
| **lear_shape** | **19,27** | **27,88** | **0,735** | **3,08** |
| lear_profile28 | 19,36 | 27,97 | 0,738 | 3,29 |
| lear_flat | 20,05 | 29,00 | 0,765 | 4,93 |
| naive_d1 | 22,93 | 37,28 | 0,874 | 3,73 |
| naive_similar_day | 26,23 | 41,03 | 1,000 | 3,85 |

DM (Newey-West, 7 retardos), H1 = `lear_shape` mejor: frente a `lear_flat` −9,85,
frente a `lear_profile28` −5,21, frente a D-1 −3,98 (p < 0,001 en los tres).

![Un día cuarto a cuarto](forecast_vs_actual_one_day.png)
![Última semana](forecast_vs_actual_last_week.png)
![MAE diario](daily_mae.png)

## Lectura

- La forma baja el error intrahorario un 38 % frente a repetir la hora (4,93 → 3,08) y
  ya es mejor que la forma del ingenuo D-1 (3,73), que copia la forma real de ayer.
- El perfil medio de 28 días hace casi todo el trabajo (3,29); el Lasso añade un 6 % más,
  sobre todo en las rampas (pendiente del nivel).
- El MAE total baja menos (20,05 → 19,27) porque el error de nivel horario domina.
- La forma empeora de agosto a noviembre de 2026 en todos los modelos (rampas más fuertes).
