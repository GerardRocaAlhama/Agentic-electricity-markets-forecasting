# Revisión de la base de datos

Generado con `python -m aem.data.review` el 01/12/2026 a partir de `data/processed/`.
Para explorarla tú mismo: [`queries.sql`](queries.sql) (DuckDB) y
[`explore.ipynb`](explore.ipynb) (VS Code).

## Resumen

- **8 tablas**, todas en UTC (`delivery_start_utc`, con zona horaria) y con
  `delivery_date` en hora de Madrid. Todas menos OMIE llevan `published_at_utc`.
- **Precios**: OMIE y ENTSO-E coinciden al céntimo en ES y PT en todo el histórico, y las
  medias anuales de ES cuadran con las publicadas por OMIE.
- **Demanda**: ENTSO-E da 232.3 TWh en
  2024. REE publica 248,8 TWh nacionales, unos 15 TWh de ellos en Baleares, Canarias, Ceuta y
  Melilla: la serie de ENTSO-E es la **peninsular**.
- **Previsión de demanda** de REE: MAPE de ~1-2 % frente a la real y nunca idéntica a ella,
  así que es una previsión de verdad y no una copia del dato real.
- **Meteo**: la previsión a 2 días explica bien la eólica (r = 0.88) y la solar
  (r = 0.88) diarias.
- **Fuera de rango o duplicados**: ninguno.
  Valores vacíos solo en meteo_forecast.
- **Huecos conocidos**: 29/04/2025 en los reales (día siguiente al apagón), FR del
  21/11/2026, días sueltos de la previsión eólica/solar y ~3 % de horas sin viento ni
  radiación en la meteo. No se rellenan.

## Catálogo de tablas y variables

Todas las horas se guardan en UTC. Un día de entrega tiene 92, 96 o 100 cuartos de hora
(23, 24 o 25 horas a 60 min) según el cambio de hora. Para leer una tabla, usa la ruta de
`configs/es.yaml` → `sources`.

| tabla                      | fuente                                  | qué es                                               | claves                                   | valores (unidad)                                                                                                  | resolución                                       | publicado (`published_at_utc`)                     | ¿sirve para D?                      |
|:---------------------------|:----------------------------------------|:-----------------------------------------------------|:-----------------------------------------|:------------------------------------------------------------------------------------------------------------------|:-------------------------------------------------|:---------------------------------------------------|:------------------------------------|
| `omie_da_prices`           | OMIE marginalpdbc                       | Precio marginal del mercado diario MIBEL (objetivo)  | —                                        | `price_es`, `price_pt` (EUR/MWh)                                                                                  | 60 min hasta 30/09/2025; 15 min desde 01/10/2025 | ~13:00 Madrid de D-1 (sin columna)                 | objetivo; para D solo hasta D-1     |
| `entsoe_da_prices`         | ENTSO-E A44                             | Precio day-ahead (solo subasta diaria, contrato A01) | `zone` ES/PT/FR                          | `price_eur_mwh`                                                                                                   | 60 → 15 min (01/10/2025)                         | 13:00 Madrid de D-1                                | hasta D-1                           |
| `entsoe_load_forecast`     | ENTSO-E A65/A01                         | Previsión de demanda D+1 de REE                      | `zone` ES                                | `load_mw` (MW)                                                                                                    | 60 → 15 min (mediados de 2022)                   | 10:00 Madrid de D-1                                | **sí, el propio D**                 |
| `entsoe_load_actual`       | ENTSO-E A65/A16                         | Demanda real                                         | `zone` ES                                | `load_mw` (MW)                                                                                                    | 60 → 15 min (mediados de 2022)                   | 01:00 Madrid del día siguiente (cota conservadora) | hasta D-2                           |
| `entsoe_ws_forecast`       | ENTSO-E A69/A01                         | Previsión eólica y solar D+1                         | `zone`, `psr_type` (solar, wind_onshore) | `forecast_mw` (MW)                                                                                                | 60 → 15 min (mediados de 2022)                   | 18:00 Madrid de D-1                                | **no**: solo la de D-1              |
| `entsoe_generation_actual` | ENTSO-E A75/A16                         | Generación real por tecnología (en ancho)            | `zone` ES                                | `<tecnología>_mw`, `<tecnología>_consumption_mw` (MW)                                                             | 60 → 15 min (mediados de 2022)                   | 01:00 Madrid del día siguiente (cota conservadora) | hasta D-2                           |
| `entsoe_flows`             | ENTSO-E A11                             | Flujos físicos transfronterizos                      | `from_zone`, `to_zone` (ES↔FR, ES↔PT)    | `flow_mw` (MW)                                                                                                    | 60 → 15 min (ES-FR 2023, ES-PT 2025)             | 01:00 Madrid del día siguiente (cota conservadora) | hasta D-2                           |
| `meteo_forecast`           | Open-Meteo Previous Runs (ecmwf_ifs025) | Previsión meteo en 12 puntos, hecha 1 o 2 días antes | `location`, `lead_days` (1, 2)           | `temperature_2m` (°C), `wind_speed_100m` (m/s), `shortwave_radiation` (W/m², media de la hora), `cloud_cover` (%) | 60 min                                           | inicio + 1 h − 24·N h + 10 h                       | N=2: todo D · N=1: solo la 1.ª hora |

**Regla de oro:** para predecir el día D, filtra siempre con
`aem.data.availability.available_as_of(df, D)`. Solo deja lo publicado antes de las 12:00
de Madrid de D-1. Por ejemplo, para D = 02/12/2026 (corte 01/12 11:00 UTC):

| tabla                    | último día de entrega disponible   |   días antes de D |
|:-------------------------|:-----------------------------------|------------------:|
| entsoe_da_prices         | 2026-12-01                         |                 1 |
| entsoe_load_forecast     | 2026-12-01                         |                 1 |
| entsoe_load_actual       | 2026-11-30                         |                 2 |
| entsoe_ws_forecast       | 2026-12-01                         |                 1 |
| entsoe_generation_actual | 2026-11-30                         |                 2 |
| entsoe_flows             | 2026-11-30                         |                 2 |
| meteo_forecast           | 2026-12-03                         |                -1 |

La meteo llega incluso a D+1, pero solo a sus primeras horas: son previsiones hechas a 2
días que ya existían antes del corte. Los reales de D-1 no entran porque REE los revisa (cota
conservadora, ver `docs/decisions.md`).

## Cobertura

| tabla                    |   filas | desde (Madrid)   | hasta (Madrid)   |   días sin datos |
|:-------------------------|--------:|:-----------------|:-----------------|-----------------:|
| omie_da_prices           | 100,155 | 2019-01-01       | 2026-12-01       |                0 |
| entsoe_da_prices         | 300,441 | 2019-01-01       | 2026-12-01       |                0 |
| entsoe_load_forecast     | 188,489 | 2019-01-01       | 2026-12-01       |                0 |
| entsoe_load_actual       | 188,224 | 2019-01-01       | 2026-11-30       |                1 |
| entsoe_ws_forecast       | 373,354 | 2019-01-01       | 2026-12-01       |                9 |
| entsoe_generation_actual | 188,215 | 2019-01-01       | 2026-11-30       |                1 |
| entsoe_flows             | 551,065 | 2019-01-01       | 2026-11-30       |                0 |
| meteo_forecast           | 594,720 | 2024-02-04       | 2026-12-03       |                0 |

![Cobertura](coverage.png)

### Días ausentes o incompletos por serie

"Incompletos" son los días con menos periodos de los esperados (92/96/100 o 23/24/25).
Hay tres causas normales:

- el día en que la serie pasa de 60 a 15 min (p. ej. 23/05/2022), que tiene parte de cada
  resolución;
- algún cambio de hora;
- hoy, si el día aún no ha terminado.

El resto son huecos reales de ENTSO-E y no se rellenan.

| tabla                    | serie           |   ausentes |   incompletos | ejemplos_incompletos                           |
|:-------------------------|:----------------|-----------:|--------------:|:-----------------------------------------------|
| entsoe_da_prices         | ES              |          0 |             0 |                                                |
| entsoe_da_prices         | FR              |          1 |             0 |                                                |
| entsoe_da_prices         | PT              |          0 |             0 |                                                |
| entsoe_load_forecast     | ES              |          0 |             3 | 2022-05-23, 2022-10-30                         |
| entsoe_load_actual       | ES              |          1 |             9 | 2022-05-23, 2023-11-21, 2024-10-11, 2025-04-28 |
| entsoe_ws_forecast       | ES solar        |         14 |             3 | 2022-05-24, 2022-10-30                         |
| entsoe_ws_forecast       | ES wind_onshore |         23 |             3 | 2022-05-24, 2022-10-30                         |
| entsoe_generation_actual | ES              |          1 |            14 | 2019-12-24, 2020-05-19, 2022-05-23, 2023-10-01 |
| entsoe_flows             | ES→FR           |          1 |             4 | 2023-03-27, 2025-04-28, 2026-11-30             |
| entsoe_flows             | ES→PT           |          0 |             1 | 2026-11-30                                     |
| entsoe_flows             | FR→ES           |          0 |             3 | 2023-03-27, 2026-11-30                         |
| entsoe_flows             | PT→ES           |          0 |             1 | 2026-11-30                                     |

## Comprobaciones

### Precios: medias anuales de OMIE (ES) frente a las publicadas

|   año |   media_es |   media_pt |   min_es |   max_es |   negativos |   ceros |   publicada_es |
|------:|-----------:|-----------:|---------:|---------:|------------:|--------:|---------------:|
|  2019 |      47.68 |      47.87 |     0.03 |    74.74 |           0 |       0 |         nan    |
|  2020 |      33.96 |      33.99 |     1.02 |    68.9  |           0 |       0 |         nan    |
|  2021 |     111.93 |     112.01 |     0.01 |   409    |           0 |       0 |         nan    |
|  2022 |     167.52 |     167.89 |     0    |   700    |           0 |       3 |         167.52 |
|  2023 |      87.1  |      88.27 |     0    |   220    |           0 |     109 |          87.1  |
|  2024 |      63.04 |      63.45 |    -2    |   193    |         247 |     537 |          63.04 |
|  2025 |      67.71 |      68.38 |   -15    |   240    |         601 |     338 |         nan    |
|  2026 |      91.53 |      91.84 |   -10    |   326.49 |        2819 |    1479 |         nan    |

`publicada_es` son las medias anuales que publica OMIE (verificadas en
`docs/decisions.md`; las de los otros años no las he comprobado). El primer precio negativo
en ES aparece en 2024, y en 2026 ya hay miles de cuartos de hora negativos o a cero. 2026
llega solo hasta hoy.

### Precios: OMIE frente a ENTSO-E

|   resolution_min |   periodos |   dif_max_es |   dif_max_pt |
|-----------------:|-----------:|-------------:|-------------:|
|               15 |      40996 |            0 |            0 |
|               60 |      59159 |            0 |            0 |

![Precios anuales](prices_yearly.png)

### Energía: demanda, generación y saldo exterior por año (TWh)

|   año |   demanda_twh |   generacion_twh |   saldo_export_fr_pt_twh |   eólica % |   solar % |   nuclear % |   gas % |   hidráulica % |
|------:|--------------:|-----------------:|-------------------------:|-----------:|----------:|------------:|--------:|---------------:|
|  2019 |         250   |            246.3 |                     -6.1 |       21.3 |       5.9 |        22.7 |    31.3 |           10.8 |
|  2020 |         237.9 |            238.7 |                     -3.6 |       22.3 |       8.4 |        23.4 |    25.8 |           14.1 |
|  2021 |         244   |            247.3 |                     -0.8 |       23.9 |      10.3 |        21.9 |    24.9 |           13.2 |
|  2022 |         236.1 |            262.1 |                     18.2 |       22.4 |      11.9 |        21.4 |    29.5 |            8.5 |
|  2023 |         229.3 |            251.9 |                     11.9 |       24.2 |      16.1 |        21.6 |    21.6 |           12.4 |
|  2024 |         232.3 |            250.4 |                      7.5 |       23.6 |      18.9 |        20.9 |    16.9 |           16   |
|  2025 |         237.7 |            258.3 |                      8.9 |       21.5 |      20.3 |        20.1 |    20.1 |           15.2 |
|  2026 |         223.1 |            246.7 |                     10.9 |       19.8 |      24.5 |        19.9 |    19.5 |           13.8 |

Referencia de REE para 2024 (informe del sistema eléctrico, marzo de 2025): demanda nacional
248,8 TWh, saldo exportador 10,2 TWh, y cuotas de eólica 23,2 %, nuclear 20 %, solar FV 17 %,
ciclo combinado 13,6 % e hidráulica 13,3 %. Las cuotas de ENTSO-E cuadran teniendo en cuenta
estas diferencias:

- La "solar" de ENTSO-E suma la fotovoltaica y la termosolar.
- El "gas" incluye la cogeneración.
- La "hidráulica" incluye la turbinación de bombeo.
- El saldo de arriba solo cuenta Francia y Portugal (falta Marruecos).
- La hidráulica de bombeo no tiene dato antes de 08/2022 y cuenta como 0.

![Cuotas de generación](generation_shares.png)

### Previsión de demanda frente a la real

|   año |   periodos |   MAPE % |   sesgo MW |   % idénticos |
|------:|-----------:|---------:|-----------:|--------------:|
|  2019 |       8760 |     0.95 |          7 |           0.2 |
|  2020 |       8784 |     1.24 |         -5 |           0.1 |
|  2021 |       8760 |     1.02 |          9 |           0.1 |
|  2022 |      24809 |     1.18 |         -4 |           0.1 |
|  2023 |      35039 |     1.51 |        -14 |           0.1 |
|  2024 |      35135 |     1.78 |         -6 |           0.1 |
|  2025 |      34898 |     1.77 |         -2 |           0.1 |
|  2026 |      32035 |     1.36 |          8 |           0.1 |

### Valores fuera de rango, duplicados y vacíos

| tabla                    | comprobación                                                           |   filas |
|:-------------------------|:-----------------------------------------------------------------------|--------:|
| omie_da_prices           | price_es fuera de [-500, 4000] EUR/MWh                                 |       0 |
| entsoe_da_prices         | precio fuera de [-500, 4000] EUR/MWh                                   |       0 |
| entsoe_load_actual       | demanda fuera de [12, 50] GW                                           |       0 |
| entsoe_load_forecast     | previsión fuera de [12, 50] GW                                         |       0 |
| entsoe_ws_forecast       | previsión negativa o > 40 GW                                           |       0 |
| entsoe_generation_actual | alguna tecnología negativa                                             |       0 |
| entsoe_flows             | flujo negativo o > 6 GW                                                |       0 |
| meteo_forecast           | T fuera de [-25, 50] °C                                                |       0 |
| meteo_forecast           | viento fuera de [0, 60] m/s                                            |       0 |
| meteo_forecast           | radiación fuera de [0, 1400] W/m²                                      |       0 |
| meteo_forecast           | nubosidad fuera de [0, 100] %                                          |       0 |
| omie_da_prices           | duplicados en (delivery_start_utc, resolution_min)                     |       0 |
| entsoe_da_prices         | duplicados en (zone, delivery_start_utc, resolution_min)               |       0 |
| entsoe_load_actual       | duplicados en (zone, delivery_start_utc, resolution_min)               |       0 |
| entsoe_ws_forecast       | duplicados en (zone, psr_type, delivery_start_utc, resolution_min)     |       0 |
| entsoe_generation_actual | duplicados en (zone, delivery_start_utc, resolution_min)               |       0 |
| entsoe_flows             | duplicados en (from_zone, to_zone, delivery_start_utc, resolution_min) |       0 |
| meteo_forecast           | duplicados en (location, lead_days, model, delivery_start_utc)         |       0 |
| entsoe_load_actual       | load_mw vacío                                                          |       0 |
| entsoe_load_forecast     | load_mw vacío                                                          |       0 |
| entsoe_ws_forecast       | forecast_mw vacío                                                      |       0 |
| entsoe_flows             | flow_mw vacío                                                          |       0 |
| meteo_forecast           | temperature_2m vacío                                                   |       0 |
| meteo_forecast           | wind_speed_100m vacío                                                  |   18288 |
| meteo_forecast           | shortwave_radiation vacío                                              |   18264 |
| meteo_forecast           | cloud_cover vacío                                                      |    1548 |

### Meteo frente a generación real

![Meteo vs generación](weather_vs_generation.png)

## Primeras pistas para modelar

Correlación entre el precio medio diario de ES y las previsiones medias diarias de ENTSO-E
(desde 2023):

|   demanda |   eolica |   solar |
|----------:|---------:|--------:|
|      0.38 |    -0.45 |    0.03 |

La demanda sube el precio y la eólica lo baja. La solar, en media diaria, apenas se nota: su
efecto está en la forma del día, no en la media.

**Forma intrahoraria** (desde el 01/10/2025): diferencia media, en EUR/MWh, de cada cuarto
de hora frente a la media de su hora, a varias horas de Madrid.

|   hora |   :00 |   :15 |   :30 |   :45 |
|-------:|------:|------:|------:|------:|
|      0 |   5.4 |   2.1 |  -2   |  -5.5 |
|      4 |  -0.1 |  -0.4 |  -0   |   0.5 |
|      8 |  12.5 |   5.7 |  -2.8 | -15.3 |
|     12 |   1.6 |  -0   |  -0.5 |  -1.1 |
|     16 |  -7.5 |  -2.8 |   2.2 |   8.2 |
|     18 | -15.4 |  -5.6 |   4.7 |  16.3 |
|     20 |  -7.3 |  -0.3 |   3   |   4.6 |
|     22 |   6.9 |   1.3 |  -1.3 |  -6.9 |

Las rampas se ven claras: por la mañana el precio baja dentro de la hora y por la tarde
sube, siguiendo las rampas de la solar y de la demanda. Ese patrón es lo que tiene que
aprender el modelo de forma intrahoraria.

## Qué falta o está pendiente

- **ESIOS** (previsiones de REE de eólica y solar para D+1): pendiente del token. Hoy no hay
  previsión eólica/solar de ENTSO-E que sirva para el propio D.
- **Reales de D-1**: entran con cota conservadora (solo hasta D-2) hasta que el probe diario
  mida el retraso real (`entsoe_publication_probe.csv`, `entsoe_probe_snapshots/`).
- **Meteo**: archivo desde el 04/02/2024. Para entrenar con 2019-2023 hará falta otra fuente
  o entrenar el modelo meteo solo desde 2024.

## Fuentes de las cifras de referencia

- OMIE, medias anuales ES: `docs/decisions.md` (2022-2024).
- REE, [Informe del sistema eléctrico 2024](https://ree.es/sites/default/files/2025-03/1803_ISE_Nacional_1.pdf).
