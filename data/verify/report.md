# Verificación con datos reales

## ENTSO-E: resumen por dataset

### da_prices  (2.55 MB, 300441 filas)
```
           first        last       n  nan
zone                                     
ES    2019-01-01  2026-12-01  100155    0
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
2025            26604  19629
2026            96384      0
```
- 2025-03-30: ('ES', 60)=23, ('FR', 60)=23, ('PT', 60)=23
- 2025-10-26: ('ES', 15)=100, ('FR', 15)=100, ('PT', 15)=100
- 2025-10-30: ('ES', 15)=96, ('FR', 15)=96, ('PT', 15)=96
- 2025-11-05: ('ES', 15)=96, ('FR', 15)=96, ('PT', 15)=96
- calidad: da_prices ('FR',): 1 días sin datos, p. ej. [datetime.date(2026, 11, 21)]
### load_forecast  (3.88 MB, 188489 filas)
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
### load_actual  (4.98 MB, 188224 filas)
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
### ws_forecast  (4.64 MB, 373354 filas)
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
### generation_actual  (8.63 MB, 188215 filas)
```
           first        last       n  nan
zone                                     
ES    2019-01-01  2026-11-30  188215    0
```
resolución por año:
```
resolution_min     15    60
year                       
2019                0  8755
2020                0  8783
2021                0  8760
2022            21404  3409
2023            35036     0
2024            35133     0
2025            34897     0
2026            32038     0
```
- 2025-03-30: ('ES', 15)=92
- 2025-10-26: ('ES', 15)=99
- 2025-10-30: ('ES', 15)=96
- 2025-11-05: ('ES', 15)=96
- calidad: generation_actual ('ES',): 1 días sin datos, p. ej. [datetime.date(2025, 4, 29)]
- calidad: generation_actual: 349554 valores vacíos
### flows  (5.62 MB, 551065 filas)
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

- ES: 100155 periodos comunes, |dif| máx 0.0000, 0 con dif > 0,01
- PT: 100155 periodos comunes, |dif| máx 0.0000, 0 con dif > 0,01

## Previsión vs real de carga (sanity)

- 188220 periodos, MAPE previsión D-1 = 1.48%

## OMIE tras fill-gaps

- días ausentes: []
- filas por fuente: {'omie': 100155}
- días rellenados: []

## Open-Meteo

3.00 MB, 594720 filas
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
