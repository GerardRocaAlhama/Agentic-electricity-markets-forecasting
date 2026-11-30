# Agentic Electricity Markets

Previsión del precio **day-ahead** de electricidad en **España a 15 minutos** (y Suiza más
adelante), con un backtest honesto y un agente que redacta un informe diario.

> Estado: fase 1, semana 1 (datos). Ingesta de OMIE funcionando; modelos pendientes.

## Pregunta

¿Cuánto mejora un modelo con previsiones de demanda, renovables y meteo al precio ingenuo
de la semana anterior, ahora que el mercado diario europeo casa en cuartos de hora?

## Datos

| Fuente | Qué | Acceso | Estado |
|---|---|---|---|
| OMIE `marginalpdbc` | Precio day-ahead ES y PT (horario hasta 30/09/2025, 15 min desde 01/10/2025) | Público, sin token | ✅ |
| ESIOS (REE) | Previsiones de demanda, eólica y solar de España | Token gratis por email | ⏳ |
| ENTSO-E | Precios vecinos, previsiones | Token gratis | ⏳ |
| Open-Meteo | Meteo histórica y previsión | Sin clave | ⏳ |

Los datos procesados viven en `data/processed/` (parquet, UTC):

- `omie_da_prices.parquet`: un registro por periodo de casación (60 o 15 min).
- `omie_da_prices_hourly.parquet`: serie horaria continua (media de los cuartos).

## Cómo reproducir

```bash
pip install -e ".[dev]"
make backfill   # descarga OMIE desde 2019
make test
```

El GitHub Action `OMIE daily ingest` actualiza los datos cada día tras la publicación de
OMIE (~13:00 hora de Madrid).

## Estructura

```
configs/            config por zona
data/raw/           crudos sin tocar (no en git)
data/processed/     datos limpios (en git)
src/aem/data/       descarga y limpieza
src/aem/features/   variables
src/aem/models/     ingenuo, LEAR, forma intrahoraria
src/aem/evaluation/ backtest y métricas
docs/               decisiones y tutorial
```
