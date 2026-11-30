# Verificación con datos reales

## OMIE 2025-10-30: ¿existe el fichero?

- versión .1: HTTP 404, 26872 bytes, empieza: `<!DOCTYPE html> | <html lang="es" dir="ltr"> |   <head> |     <meta charset="utf-8" /> | <script async src="https://www.googleta`
- versión .2: HTTP 404, 26872 bytes, empieza: `<!DOCTYPE html> | <html lang="es" dir="ltr"> |   <head> |     <meta charset="utf-8" /> | <script async src="https://www.googleta`
- versión .3: HTTP 200, 2713 bytes, empieza: `MARGINALPDBC; | 2025;10;30;1;121.19;121.19; | 2025;10;30;2;121.16;121.16; | 2025;10;30;3;120.68;120.68; | 2025;10;30;4;120.2`

## ENTSO-E: resumen por dataset

### da_prices  (3.41 MB, 302937 filas)
```
           first        last       n  nan
zone                                     
ES    2019-01-01  2026-12-01  102651    0
FR    2019-01-01  2026-12-01  100131    0
PT    2019-01-01  2026-12-01  100155    0
```
resolución por año:
```
resolution_min     15     60
year                        
2019                0  26280
2020                0  26352
2021                0  26280
2022                0  26280
2023                0  26280
2024                0  26352
2025            29100  19629
2026            96384      0
```
- 2025-03-30: ('ES', 60)=23, ('FR', 60)=23, ('PT', 60)=23
- 2025-10-26: ('ES', 15)=100, ('FR', 15)=100, ('PT', 15)=100
- 2025-10-30: ('ES', 15)=96, ('FR', 15)=96, ('PT', 15)=96
- 2025-11-05: ('ES', 15)=96, ('FR', 15)=96, ('PT', 15)=96
- calidad: da_prices ('FR',): 1 días sin datos, p. ej. [datetime.date(2026, 11, 21)]
### load_forecast  (3.43 MB, 188489 filas)
```
           first        last       n  nan
zone                                     
ES    2019-01-01  2026-12-01  188489    0
```
resolución por año:
```
resolution_min     15    60
year                       
2019                0  8760
2020                0  8784
2021                0  8760
2022            21400  3409
2023            35040     0
2024            35136     0
2025            35040     0
2026            32160     0
```
- 2025-03-30: ('ES', 15)=92
- 2025-10-26: ('ES', 15)=100
- 2025-10-30: ('ES', 15)=96
- 2025-11-05: ('ES', 15)=96
### load_actual  (4.81 MB, 188224 filas)
```
           first        last       n  nan
zone                                     
ES    2019-01-01  2026-11-30  188224    0
```
resolución por año:
```
resolution_min     15    60
year                       
2019                0  8760
2020                0  8784
2021                0  8760
2022            21404  3409
2023            35039     0
2024            35135     0
2025            34898     0
2026            32035     0
```
- 2025-03-30: ('ES', 15)=92
- 2025-10-26: ('ES', 15)=100
- 2025-10-30: ('ES', 15)=96
- 2025-11-05: ('ES', 15)=96
- calidad: load_actual ('ES',): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
### ws_forecast  (6.46 MB, 373354 filas)
```
                        first        last       n  nan
zone psr_type                                         
ES   solar         2019-01-01  2026-12-01  187073    0
     wind_onshore  2019-01-01  2026-12-01  186281    0
```
resolución por año:
```
resolution_min     15     60
year                        
2019                0  17520
2020                0  17544
2021                0  17520
2022            42608   6866
2023            70080      0
2024            69696      0
2025            69984      0
2026            61536      0
```
- 2025-03-30: ('ES', 'solar', 15)=92, ('ES', 'wind_onshore', 15)=92
- 2025-10-26: ('ES', 'solar', 15)=100, ('ES', 'wind_onshore', 15)=100
- 2025-10-30: ('ES', 'solar', 15)=96, ('ES', 'wind_onshore', 15)=96
- 2025-11-05: ('ES', 'solar', 15)=96, ('ES', 'wind_onshore', 15)=96
- calidad: ws_forecast ('ES', 'solar'): 14 días sin datos, p. ej. [datetime.date(2024, 12, 7), datetime.date(2024, 12, 8), datetime.date(2024, 12, 9)]
- calidad: ws_forecast ('ES', 'wind_onshore'): 23 días sin datos, p. ej. [datetime.date(2020, 1, 5), datetime.date(2024, 6, 2), datetime.date(2025, 3, 31)]
### generation_actual  (82.13 MB, 3979391 filas)
```
                                               first        last       n  nan
zone psr_type             is_consumption                                     
ES   biomass              False           2019-01-01  2026-11-30  188215    0
     coal_gas             False           2019-01-01  2026-11-30  188215    0
     energy_storage       False           2025-10-30  2026-11-30   38033    0
                          True            2025-10-30  2026-11-30   38033    0
     gas                  False           2019-01-01  2026-11-30  188214    0
     geothermal           False           2019-01-01  2026-11-30  188215    0
     hard_coal            False           2019-01-01  2026-11-30  188215    0
     hydro_pumped_storage False           2022-08-06  2026-11-30  139026    0
                          True            2019-01-01  2026-11-30  188215    0
     hydro_reservoir      False           2019-01-01  2026-11-30  188215    0
     hydro_run_of_river   False           2019-01-01  2026-11-30  188215    0
     lignite              False           2019-01-01  2026-11-30  188215    0
     marine               False           2019-01-01  2026-11-30  188215    0
     nuclear              False           2019-01-01  2026-11-30  188215    0
     oil                  False           2019-01-01  2026-11-30  188215    0
     oil_shale            False           2019-01-01  2026-11-30  188215    0
     other                False           2019-01-01  2026-11-30  188215    0
     other_renewable      False           2019-01-01  2026-11-30  188215    0
     peat                 False           2019-01-01  2026-11-30  188215    0
     solar                False           2019-01-01  2026-11-30  188215    0
     waste                False           2019-01-01  2026-11-30  188215    0
     wind_offshore        False           2019-01-01  2026-11-30  188215    0
     wind_onshore         False           2019-01-01  2026-11-30  188215    0
```
resolución por año:
```
resolution_min      15      60
year                          
2019                 0  175100
2020                 0  175660
2021                 0  175200
2022            430002   68180
2023            735756       0
2024            737793       0
2025            744827       0
2026            736873       0
```
- 2025-03-30: ('ES', 'biomass', False, 15)=92, ('ES', 'coal_gas', False, 15)=92, ('ES', 'gas', False, 15)=92, ('ES', 'geothermal', False, 15)=92, ('ES', 'hard_coal', False, 15)=92, ('ES', 'hydro_pumped_storage', False, 15)=92, ('ES', 'hydro_pumped_storage', True, 15)=92, ('ES', 'hydro_reservoir', False, 15)=92, ('ES', 'hydro_run_of_river', False, 15)=92, ('ES', 'lignite', False, 15)=92, ('ES', 'marine', False, 15)=92, ('ES', 'nuclear', False, 15)=92, ('ES', 'oil', False, 15)=92, ('ES', 'oil_shale', False, 15)=92, ('ES', 'other', False, 15)=92, ('ES', 'other_renewable', False, 15)=92, ('ES', 'peat', False, 15)=92, ('ES', 'solar', False, 15)=92, ('ES', 'waste', False, 15)=92, ('ES', 'wind_offshore', False, 15)=92, ('ES', 'wind_onshore', False, 15)=92
- 2025-10-26: ('ES', 'biomass', False, 15)=99, ('ES', 'coal_gas', False, 15)=99, ('ES', 'gas', False, 15)=99, ('ES', 'geothermal', False, 15)=99, ('ES', 'hard_coal', False, 15)=99, ('ES', 'hydro_pumped_storage', False, 15)=99, ('ES', 'hydro_pumped_storage', True, 15)=99, ('ES', 'hydro_reservoir', False, 15)=99, ('ES', 'hydro_run_of_river', False, 15)=99, ('ES', 'lignite', False, 15)=99, ('ES', 'marine', False, 15)=99, ('ES', 'nuclear', False, 15)=99, ('ES', 'oil', False, 15)=99, ('ES', 'oil_shale', False, 15)=99, ('ES', 'other', False, 15)=99, ('ES', 'other_renewable', False, 15)=99, ('ES', 'peat', False, 15)=99, ('ES', 'solar', False, 15)=99, ('ES', 'waste', False, 15)=99, ('ES', 'wind_offshore', False, 15)=99, ('ES', 'wind_onshore', False, 15)=99
- 2025-10-30: ('ES', 'biomass', False, 15)=96, ('ES', 'coal_gas', False, 15)=96, ('ES', 'energy_storage', False, 15)=43, ('ES', 'energy_storage', True, 15)=43, ('ES', 'gas', False, 15)=96, ('ES', 'geothermal', False, 15)=96, ('ES', 'hard_coal', False, 15)=96, ('ES', 'hydro_pumped_storage', False, 15)=96, ('ES', 'hydro_pumped_storage', True, 15)=96, ('ES', 'hydro_reservoir', False, 15)=96, ('ES', 'hydro_run_of_river', False, 15)=96, ('ES', 'lignite', False, 15)=96, ('ES', 'marine', False, 15)=96, ('ES', 'nuclear', False, 15)=96, ('ES', 'oil', False, 15)=96, ('ES', 'oil_shale', False, 15)=96, ('ES', 'other', False, 15)=96, ('ES', 'other_renewable', False, 15)=96, ('ES', 'peat', False, 15)=96, ('ES', 'solar', False, 15)=96, ('ES', 'waste', False, 15)=96, ('ES', 'wind_offshore', False, 15)=96, ('ES', 'wind_onshore', False, 15)=96
- 2025-11-05: ('ES', 'biomass', False, 15)=96, ('ES', 'coal_gas', False, 15)=96, ('ES', 'energy_storage', False, 15)=96, ('ES', 'energy_storage', True, 15)=96, ('ES', 'gas', False, 15)=96, ('ES', 'geothermal', False, 15)=96, ('ES', 'hard_coal', False, 15)=96, ('ES', 'hydro_pumped_storage', False, 15)=96, ('ES', 'hydro_pumped_storage', True, 15)=96, ('ES', 'hydro_reservoir', False, 15)=96, ('ES', 'hydro_run_of_river', False, 15)=96, ('ES', 'lignite', False, 15)=96, ('ES', 'marine', False, 15)=96, ('ES', 'nuclear', False, 15)=96, ('ES', 'oil', False, 15)=96, ('ES', 'oil_shale', False, 15)=96, ('ES', 'other', False, 15)=96, ('ES', 'other_renewable', False, 15)=96, ('ES', 'peat', False, 15)=96, ('ES', 'solar', False, 15)=96, ('ES', 'waste', False, 15)=96, ('ES', 'wind_offshore', False, 15)=96, ('ES', 'wind_onshore', False, 15)=96
- calidad: generation_actual ('ES', 'biomass', False): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
- calidad: generation_actual ('ES', 'coal_gas', False): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
- calidad: generation_actual ('ES', 'gas', False): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
- calidad: generation_actual ('ES', 'geothermal', False): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
- calidad: generation_actual ('ES', 'hard_coal', False): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
- calidad: generation_actual ('ES', 'hydro_pumped_storage', False): 127 días sin datos, p. ej. [datetime.date(2022, 8, 7), datetime.date(2022, 8, 9), datetime.date(2022, 8, 10)]
- calidad: generation_actual ('ES', 'hydro_pumped_storage', True): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
- calidad: generation_actual ('ES', 'hydro_reservoir', False): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
- calidad: generation_actual ('ES', 'hydro_run_of_river', False): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
- calidad: generation_actual ('ES', 'lignite', False): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
### flows  (12.90 MB, 551065 filas)
```
                        first        last       n  nan
from_zone to_zone                                     
ES        FR       2019-01-01  2026-11-30  166059    0
          PT       2019-01-01  2026-11-30  109402    0
FR        ES       2019-01-01  2026-11-30  166202    0
PT        ES       2019-01-01  2026-11-30  109402    0
```
resolución por año:
```
resolution_min      15     60
year                         
2019                 0  35040
2020                 0  35136
2021                 0  35040
2022                 0  35040
2023             53752  21602
2024             70272  17568
2025            112570   6862
2026            128183      0
```
- 2025-03-30: ('ES', 'FR', 15)=92, ('ES', 'PT', 60)=23, ('FR', 'ES', 15)=92, ('PT', 'ES', 60)=23
- 2025-10-26: ('ES', 'FR', 15)=100, ('ES', 'PT', 15)=100, ('FR', 'ES', 15)=100, ('PT', 'ES', 15)=100
- 2025-10-30: ('ES', 'FR', 15)=96, ('ES', 'PT', 15)=96, ('FR', 'ES', 15)=96, ('PT', 'ES', 15)=96
- 2025-11-05: ('ES', 'FR', 15)=96, ('ES', 'PT', 15)=96, ('FR', 'ES', 15)=96, ('PT', 'ES', 15)=96
- calidad: flows ('ES', 'FR'): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]

## ENTSO-E vs OMIE (mismo precio MIBEL)

- ES: 100059 periodos comunes, |dif| máx 183.5500, 38634 con dif > 0,01
```
             delivery_start_utc  resolution_min  price_eur_mwh  price_es
59159 2025-09-30 22:00:00+00:00              15         102.75    105.10
59160 2025-09-30 22:15:00+00:00              15         109.24    104.24
59161 2025-09-30 22:30:00+00:00              15         107.28    102.28
59162 2025-09-30 22:45:00+00:00              15         105.97    102.00
59163 2025-09-30 23:00:00+00:00              15         111.63    106.63
```
- PT: 100059 periodos comunes, |dif| máx 0.0000, 0 con dif > 0,01

## Previsión vs real de carga (sanity)

- 188220 periodos, MAPE previsión D-1 = 1.48%

## OMIE tras fill-gaps

- días ausentes: []
- filas por fuente: {'omie': 100059, 'entsoe': 96}
- días rellenados: [datetime.date(2025, 10, 30)]

## Open-Meteo

4.98 MB, 594720 filas
```
                                        first                      last      n
location  lead_days                                                           
a_coruna  1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
albacete  1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
badajoz   1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
barcelona 1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
bilbao    1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
burgos    1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
cordoba   1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
madrid    1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
murcia    1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
sevilla   1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
valencia  1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
zaragoza  1         2024-02-04 00:00:00+00:00 2026-12-02 23:00:00+00:00  24792
          2         2024-02-05 00:00:00+00:00 2026-12-02 23:00:00+00:00  24768
```
fracción no nula por variable y antelación:
```
           temperature_2m  wind_speed_100m  shortwave_radiation  cloud_cover
lead_days                                                                   
1                     1.0            0.969                0.969        1.000
2                     1.0            0.969                0.969        0.995
```
- calidad: a_coruna día-1: 1523 valores vacíos
- calidad: a_coruna día-2: 1652 valores vacíos
- calidad: albacete día-1: 1523 valores vacíos
- calidad: albacete día-2: 1652 valores vacíos
- calidad: badajoz día-1: 1523 valores vacíos
- calidad: badajoz día-2: 1652 valores vacíos
- calidad: barcelona día-1: 1523 valores vacíos
- calidad: barcelona día-2: 1652 valores vacíos
- calidad: bilbao día-1: 1523 valores vacíos
- calidad: bilbao día-2: 1652 valores vacíos
- calidad: burgos día-1: 1523 valores vacíos
- calidad: burgos día-2: 1652 valores vacíos
- calidad: cordoba día-1: 1523 valores vacíos
- calidad: cordoba día-2: 1652 valores vacíos
- calidad: madrid día-1: 1523 valores vacíos
- Madrid: corr(T día-1, T día-2) = 0.997; |dif| media = 0.50 °C

## Probe

```
           checked_at_utc       dataset key target_day  n_points values_sha1
2026-11-30 15:44:41+00:00 load_forecast  ES 2026-12-01        96  e4dde2e479
2026-11-30 15:44:41+00:00   ws_forecast  ES 2026-12-01         0         NaN
2026-11-30 15:44:41+00:00     da_prices  ES 2026-12-01       192  db0bab2607
```
