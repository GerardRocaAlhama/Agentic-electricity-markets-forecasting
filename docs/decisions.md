# Registro de decisiones

Una línea por decisión: fecha, qué, por qué. Lo no verificado va como "pendiente".

- 2026-11-30 · España primero (OMIE a 15 min nativo es un hueco libre y los datos no
  necesitan token); Suiza después, acumulando datos con el pipeline diario.
- 2026-11-30 · Arquitectura: modelo horario con todo el histórico + forma intrahoraria
  aprendida con los datos de 15 min (como Baptiste251001/fr-day-ahead-price-forecasting).
- 2026-11-30 · Datos procesados en git (parquet pequeño) para que el pipeline diario de
  GitHub Actions no tenga que rehacer el histórico; crudos fuera de git.
- 2026-11-30 · Todo en UTC por dentro; día de entrega en hora de Madrid.
- 2026-11-30 · Verificado: en `marginalpdbc` la columna 5 es PT y la 6 es ES. Las medias
  anuales de la columna 6 coinciden con las publicadas para España (2022: 167,52; 2023:
  87,10; 2024: 63,04 EUR/MWh).
- 2026-11-30 · OMIE publica zips anuales hasta 2022; de 2023 en adelante el backfill baja
  ficheros diarios. Paso a 15 min confirmado en los datos el 01/10/2025 (96 periodos;
  92 y 100 en los cambios de hora).
- Pendiente · Falta el día 2025-10-30 en OMIE (el fichero diario no se pudo descargar).
- 2026-11-30 · Almacenamiento: Parquet en `data/processed/` + DuckDB para consultar con SQL,
  sin servidor de base de datos (gratis y funciona en GitHub Actions).
- 2026-11-30 · Organización de agentes: Research (puntual), Data, Modeling y Critic (sesión
  nueva por PR), cada uno dueño de sus carpetas. Detalle en `docs/agents.md`.
- 2026-11-30 · Toda previsión se guarda con `published_at_utc` para poder filtrar lo
  disponible a las 12:00 CET de D-1.
- 2026-11-30 · Research: orden de modelos ingenuo → backtest → LEAR horario (asinh, ensemble
  de ventanas) → forma intrahoraria (Lasso sobre la desviación del cuarto) → exógenas →
  intervalos conformal/QRA → LightGBM + mediana → DNN. Métrica principal rMAE frente al
  ingenuo, DM sobre pérdida media diaria. Detalle en `docs/research/literature-review.md`.
- Pendiente · Hora real de publicación de las previsiones de ESIOS (demanda, eólica,
  solar) para D: decide si se usan las de D o las de D-1 (en Francia la eólica/solar del
  TSO sale después del cierre).
- 2026-11-30 · Corte de la subasta = 12:00 **hora de Madrid** de D-1 (11:00 UTC en invierno,
  10:00 UTC en verano), más estricto en verano que "12:00 CET" fijo
  (`aem.data.availability.cutoff_utc`).
- 2026-11-30 · Verificado: el 2025-10-30 de OMIE existe solo como `marginalpdbc_20251030.3`
  (.1 y .2 dan 404). `download_day` prueba ahora .1, .2 y .3; el día está en el parquet
  con datos de OMIE. Si falta un día, `omie fill-gaps` lo rellena con ENTSO-E
  (`source = "entsoe"`).
- 2026-11-30 · Verificado: ENTSO-E A44 para ES devuelve, además de la subasta diaria
  (`contract_MarketAgreement.type` A01), las subastas intradiarias IDA1-3 (A07, posición
  1-3). Solo se guarda A01. Con ese filtro los precios ES y PT de ENTSO-E coinciden con
  OMIE en los 100.155 periodos de 2019-2026 (dif. máx. 0,00); sin él, el de ES salía de
  una IDA desde el 01/10/2025.
- 2026-11-30 · ENTSO-E solo da la última versión de cada previsión: `published_at_utc` es el
  plazo del Reglamento UE 543/2013 (cota superior). Carga D+1: 10:00 Madrid de D-1
  (Art. 6.1.b, 2 h antes del cierre). Eólica/solar D+1: 17:00 de D-1 (Art. 14.1.d) → **no
  disponible** para D. Precios: 13:00 de D-1 (Art. 12, 1 h tras el cierre). Reales (carga,
  generación, flujos): fin del periodo + 1 h.
- 2026-11-30 · Verificado (probe, 30/11 15:44 UTC = 16:44 Madrid): la previsión de carga de
  D+1 ya estaba (96 cuartos) y la eólica/solar de D+1 **aún no** (0 puntos). El probe diario
  (07:30, 08:30, 09:30 UTC) seguirá acumulando evidencia en
  `data/processed/entsoe_publication_probe.csv`.
- 2026-11-30 · Verificado: ENTSO-E ES pasa de 60 a 15 min en carga, eólica/solar y generación
  a mediados de 2022, y en flujos ES-FR en 2023 y ES-PT en 2025. El esquema guarda
  `resolution_min` por fila.
- 2026-11-30 · Huecos conocidos de ENTSO-E: carga y generación reales del 29/04/2025 (día
  siguiente al apagón), precio FR del 21/11/2026 (la API no lo tiene) y 14-23 días sueltos
  de la previsión eólica/solar. No se rellenan.
- 2026-11-30 · Meteo: Open-Meteo Previous Runs, modelo `ecmwf_ifs025`, 12 puntos de España
  (config). Archivo desde el 04/02/2024 (día-1) y 05/02/2024 (día-2). `published_at_utc =
  hora válida − 24·N h + 10 h` (pendiente de confirmar el retraso real del modelo). Con
  N=2 todo D está disponible a las 12:00 de D-1; con N=1, solo las primeras horas. ~3 % de
  horas sin viento a 100 m ni radiación. Reanálisis e Historical Forecast API descartados
  por fuga.
- 2026-11-30 · Los parquets de ENTSO-E y meteo se guardan por mes
  (`data/processed/<fuente>_<dataset>/AAAA-MM.parquet`) para que el commit diario no
  reescriba todo el histórico. La generación real va en ancho (`<tecnología>_mw`) y sin las
  tecnologías siempre a 0 en ES. Total ~33 MB.
- 2026-11-30 · **Corrige** la línea de arriba sobre eólica/solar: el plazo es a las **18:00**
  de Bruselas de D-1 (Art. 14.2.d del Reglamento UE 543/2013; el texto retenido del Reino
  Unido dice 17:00 y por eso me confundí). Sigue sin estar disponible para D.
- 2026-11-30 · **Corrige** los datos reales (carga, generación, flujos): "fin del periodo
  + 1 h" es el plazo legal, no está verificado y REE revisa los reales después de validarlos
  (la API solo da la última versión). Mientras no se verifique, se usa una cota
  conservadora: un día real se considera publicado a la 01:00 de Madrid del día siguiente,
  así que para predecir D solo entra hasta D-2. `probe` registra ahora también la carga real
  de hoy (último periodo publicado) y guarda los valores vistos en
  `data/processed/entsoe_probe_snapshots/` para medir el retraso y las revisiones.
- 2026-11-30 · Meteo: Open-Meteo da `shortwave_radiation` como media de la hora anterior a la
  marca. Se guarda alineada con la hora de entrega (la fila `t` lleva la marca `t+1 h`) y
  `published_at_utc` suma 1 h más por eso.
- 2026-11-30 · OMIE: se prueba de la versión más alta a la más baja (.3, .2, .1), y el crudo
  guarda la versión en el nombre. Si hay varias, se usa la más alta.
- 2026-12-01 · Modeling: backtest walk-forward con corte a las 12:00 de Madrid de D-1
  (`available_as_of`). Los precios OMIE de D se consideran publicados a las **13:00 de
  Madrid de D-1** (cota conservadora; OMIE publica hacia las 12:45-13:00, sin verificar al
  minuto): para predecir D el último día de precios es D-1. Periodos aprobados por Gerard:
  test 15 min 2025-12-01 a 2026-11-30; test horario desde 2024-01-01, 2023 para validar
  (LEAR) y 2022 como estrés. rMAE frente a `naive_similar_day`.
- 2026-12-01 · Modeling: los ingenuos emparejan por hora de reloj de Madrid. Hueco del día
  de 23 h → último periodo anterior; hora repetida de 25 h en la referencia → primera
  aparición. Resultado: en ES, D-1 bate al día similar (rMAE 0,87 a 15 min y en horario).
- 2026-12-01 · Modeling: LEAR horario propio con `sklearn.LassoLarsIC` en lugar de
  `epftoolbox` (que arrastra TensorFlow). Días de 23/25 h normalizados a 24 horas solo con
  datos del propio día (hueco = media de horas 01 y 03; hora repetida = media). Cuando
  `n <= p + 1` (ventanas de 56 y 84 días) la varianza de ruido del AIC sale de la regresión
  de cada hora sobre la misma hora de D-1. Las ventanas más largas que el histórico usan lo
  que hay. Resultado test horario 2024-2026: rMAE 0,715 (D-1: 0,875).
- 2026-12-09 · Live forecast: every morning at 08:00 UTC (retry 09:00) the workflow
  `forecast-daily.yml` forecasts tomorrow with every model in `src/aem/models/registry.py`,
  before the gate closure (12:00 Madrid of D-1; at 09:00 UTC in summer there is still 1 h
  of margin). Forecasts are stored write-once in `results/live/forecasts/`, one parquet per
  model and day, and scored after every OMIE ingest. rMAE is computed pairwise against
  `naive_similar_day` (periods both forecast), so adding a model never changes the others'
  scores. Nothing is back-filled: the live scoreboard starts on 2026-12-10.
- 2026-12-09 · **Corrects** the line above: the live forecast runs at 07:17 UTC with retries
  at 08:17 and 08:47 (GitHub delays `:00` crons the most). If a model cannot forecast, the
  job runs the OMIE update itself and retries. The clock is checked again before each file
  is written, and `ci.yml` fails any PR or push that modifies a stored forecast.
- 2026-12-09 · **Corrects** the two lines above on timing: GitHub started this repo's
  scheduled runs 8-13 h late, so the live forecast now runs **hourly at minute 47** (and
  after every data-pipeline run) and forecasts every delivery day whose gate is still open
  (tomorrow and the day after), with only the models not stored yet. A model whose inputs
  for D are not published yet must raise `InsufficientHistoryError` and is retried next
  hour; a missing model fails the run only within 3 h of the gate. The job no longer runs
  the OMIE update itself (the hourly data pipeline does).
