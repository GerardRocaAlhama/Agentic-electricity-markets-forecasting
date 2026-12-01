# Ingenuos: resultados del backtest

Generado con `python -m aem.evaluation.run_naive` (código en el commit `0942abf`, config `configs/es.yaml`).
Corte de información: 12:00 de Madrid de D-1. Precios de D publicados a las 13:00 de D-1.
Referencia del rMAE: `naive_similar_day` (D-7 lun/sáb/dom, D-1 mar-vie). Detalle por año y
mes en `metrics_by_year.csv` y `metrics_by_month.csv`; DM en `dm.csv`.

## 15 min · test 2025-12-01 a 2026-11-30 (365 días, 35.040 cuartos)

| Modelo | MAE | RMSE | sMAPE % | rMAE | MAE forma |
|---|---:|---:|---:|---:|---:|
| naive_similar_day | 26,23 | 41,03 | 66,6 | 1,000 | 3,85 |
| naive_d1 | 22,93 | 37,28 | 62,4 | **0,874** | 3,73 |
| naive_d7 | 33,20 | 48,91 | 78,0 | 1,266 | 4,11 |

DM (pérdida diaria, Newey-West con 7 retardos, H1: mejor que día similar): D-1
estadístico −2,71, p = 0,003; D-7 no.

![Previsión vs real](qh/forecast_vs_actual_last_week.png)
![MAE diario](qh/daily_mae.png)

## Horario · test oficial 2024-01-01 a 2026-11-30 (1.065 días)

| Modelo | MAE | RMSE | sMAPE % | rMAE |
|---|---:|---:|---:|---:|
| naive_similar_day | 23,26 | 35,51 | 65,5 | 1,000 |
| naive_d1 | 20,35 | 31,49 | 61,7 | **0,875** |
| naive_d7 | 29,77 | 42,76 | 75,9 | 1,280 |

DM (Newey-West, 7 retardos): D-1 estadístico −4,37, p < 0,001. Por año (2019-2026, incluido 2022 como estrés) en
`hourly/metrics_by_year.csv`: D-1 gana al de día similar todos los años (rMAE 0,84-0,97).

![MAE diario horario](hourly/daily_mae.png)

## Lectura

- En España el D-1 puro bate al "día similar" de la literatura: el lunes, sábado y domingo
  se parecen más al día anterior que a la semana anterior (solar y eólica mandan más que el
  calendario). Se mantiene `naive_similar_day` como denominador del rMAE por
  comparabilidad con Lago et al. (2021), pero cualquier modelo debe batir también a D-1.
- sMAPE es muy alto en meses con precios cerca de 0 (feb-2026: 116-132 %): solo complemento.
- Los errores suben mucho en oct-nov 2026 (MAE ~50 EUR/MWh): precios altos y volátiles.
