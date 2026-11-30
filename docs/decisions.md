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
