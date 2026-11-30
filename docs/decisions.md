# Registro de decisiones

Una línea por decisión: fecha, qué, por qué. Lo no verificado va como "pendiente".

- 2026-11-30 · España primero (OMIE a 15 min nativo es un hueco libre y los datos no
  necesitan token); Suiza después, acumulando datos con el pipeline diario.
- 2026-11-30 · Arquitectura: modelo horario con todo el histórico + forma intrahoraria
  aprendida con los datos de 15 min (como Baptiste251001/fr-day-ahead-price-forecasting).
- 2026-11-30 · Datos procesados en git (parquet pequeño) para que el pipeline diario de
  GitHub Actions no tenga que rehacer el histórico; crudos fuera de git.
- 2026-11-30 · Todo en UTC por dentro; día de entrega en hora de Madrid.
- Pendiente · Confirmar con un fichero real que en `marginalpdbc` la columna 5 es PT y la 6
  es ES (en casi todas las horas coinciden; buscar una hora con separación de mercados).
- Pendiente · Confirmar si OMIE publica zips anuales para años con 15 min.
