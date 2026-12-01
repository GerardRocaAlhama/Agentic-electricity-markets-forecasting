# LEAR horario solo con precios: resultados del backtest

Generado con `python -m aem.evaluation.run_lear --jobs 4` (código en el commit `7cfbbe2`,
config `configs/es.yaml`, ~20 min en 4 núcleos). Corte: 12:00 de Madrid de D-1.

**Modelo**: 24 Lasso (una por hora local), entradas = precios de D-1, D-2, D-3 y D-7
(24 h cada uno) + 7 dummies de día; `asinh` con mediana/MAD de cada ventana; λ por LARS +
AIC; media de las ventanas de 56, 84, 728 y 1456 días; recalibrado diario. Nada se ha
ajustado mirando el test (ventanas y retardos de Lago et al., 2021). rMAE frente a
`naive_similar_day`; DM con Newey-West (7 retardos) sobre la pérdida diaria.

## Horario · test oficial 2024-01-01 a 2026-11-30 (1.065 días)

| Modelo | MAE | RMSE | sMAPE % | rMAE |
|---|---:|---:|---:|---:|
| **lear_prices** | **16,62** | **23,38** | 54,9 | **0,715** |
| naive_d1 | 20,35 | 31,49 | 61,7 | 0,875 |
| naive_similar_day | 23,26 | 35,51 | 65,5 | 1,000 |
| naive_d7 | 29,77 | 42,76 | 75,9 | 1,280 |

DM, H1 = LEAR mejor: frente a día similar −10,0; frente a D-1 −8,5 (p < 0,001 en ambos).

rMAE por año (`hourly/metrics_by_year.csv`): 2022 (estrés) 0,710 · 2023 (validación) 0,712
· 2024 0,673 · 2025 0,722 · 2026 0,746.

![Previsión vs real, horario](hourly/forecast_vs_actual_last_week.png)
![MAE diario, horario](hourly/daily_mae.png)

## 15 min · test 2025-12-01 a 2026-11-30 (365 días)

LEAR horario repetido en los 4 cuartos de su hora.

| Modelo | MAE | RMSE | rMAE | MAE forma |
|---|---:|---:|---:|---:|
| **lear_prices** | **20,05** | **29,00** | **0,765** | 4,93 |
| naive_d1 | 22,93 | 37,28 | 0,874 | **3,73** |
| naive_similar_day | 26,23 | 41,03 | 1,000 | 3,85 |

DM frente a día similar −5,13; frente a D-1 −3,12 (p < 0,001).

![Previsión vs real, 15 min](qh/forecast_vs_actual_last_week.png)

## Lectura

- LEAR solo con precios baja el error un 29 % frente al día similar y un 18 % frente a
  D-1 en el horario, de forma estable en todos los años, incluido 2022.
- A 15 min gana en nivel, pero pierde en **forma** (4,93 frente a 3,73 EUR/MWh): repetir
  la hora borra las rampas dentro de la hora. Es justo lo que tiene que arreglar el modelo
  intrahorario (`intrahour.py`), el siguiente paso.
- LEAR suaviza los extremos (no llega a los ~0 EUR/MWh de mediodía ni a los picos): es
  esperable sin variables de renovables ni demanda, que vienen en el paso 5.
