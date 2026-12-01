-- Consultas DuckDB para revisar la base de datos a mano.
--
-- Desde la raíz del repo:
--   pip install duckdb            (o la CLI: https://duckdb.org/docs/installation)
--   duckdb                        y pega las consultas, o
--   duckdb < docs/data-review/queries.sql
-- En VS Code también funciona con la extensión "DuckDB SQL Tools" o desde el notebook
-- explore.ipynb de esta carpeta.
--
-- Todas las horas están en UTC; delivery_date es el día de entrega en hora de Madrid.

-- 0. Vistas sobre los parquets (un directorio por tabla, un fichero por mes)
create or replace view omie      as select * from 'data/processed/omie_da_prices.parquet';
create or replace view prices    as select * from 'data/processed/entsoe_da_prices/*.parquet';
create or replace view load_fc   as select * from 'data/processed/entsoe_load_forecast/*.parquet';
create or replace view load_act  as select * from 'data/processed/entsoe_load_actual/*.parquet';
create or replace view ws_fc     as select * from 'data/processed/entsoe_ws_forecast/*.parquet';
create or replace view gen       as select * from 'data/processed/entsoe_generation_actual/*.parquet';
create or replace view flows     as select * from 'data/processed/entsoe_flows/*.parquet';
create or replace view meteo     as select * from 'data/processed/meteo_forecast/*.parquet';

-- 1. Columnas y tipos de una tabla
describe gen;

-- 2. Un día cualquiera, en hora de Madrid (precio de OMIE a 15 min)
select timezone('Europe/Madrid', delivery_start_utc) hora_madrid, period, price_es, price_pt
from omie where delivery_date = date '2026-11-15' order by 1;

-- 3. Periodos por día alrededor de un cambio de hora (esperado: 96, 100, 96)
select delivery_date, resolution_min, count(*) n
from load_act where delivery_date between date '2025-10-25' and date '2025-10-27'
group by all order by 1;

-- 4. Media anual del precio ES (comparar con OMIE: 2022 167,52 · 2023 87,10 · 2024 63,04)
select year(delivery_date) año, round(avg(price_es), 2) media_es
from omie group by 1 order by 1;

-- 5. ¿Cuadra OMIE con ENTSO-E? (debería dar 0 diferencias)
select count(*) periodos, max(abs(o.price_es - p.price_eur_mwh)) dif_max
from omie o join prices p
  on p.zone = 'ES' and p.delivery_start_utc = o.delivery_start_utc
 and p.resolution_min = o.resolution_min;

-- 6. Error de la previsión de demanda de REE por mes
select date_trunc('month', f.delivery_date) mes,
       round(avg(abs(f.load_mw - a.load_mw) / a.load_mw) * 100, 2) mape_pct
from load_fc f join load_act a using (zone, delivery_start_utc, resolution_min)
group by 1 order by 1;

-- 7. Mix de generación de un mes (GWh)
select round(sum(solar_mw * resolution_min / 60) / 1e3) solar_gwh,
       round(sum(wind_onshore_mw * resolution_min / 60) / 1e3) eolica_gwh,
       round(sum(nuclear_mw * resolution_min / 60) / 1e3) nuclear_gwh,
       round(sum(gas_mw * resolution_min / 60) / 1e3) gas_gwh
from gen where delivery_date between date '2026-06-01' and date '2026-06-30';

-- 8. LA CONSULTA CLAVE: qué se sabía antes del cierre para predecir D = 2026-12-02
--    (12:00 de Madrid de D-1 = 11:00 UTC en invierno, 10:00 UTC en verano)
set variable corte = timestamptz '2026-12-01 11:00:00+00';
select 'load_fc' tabla, max(delivery_date) ultimo_dia from load_fc
  where published_at_utc < getvariable('corte')
union all select 'ws_fc', max(delivery_date) from ws_fc
  where published_at_utc < getvariable('corte')
union all select 'load_act', max(delivery_date) from load_act
  where published_at_utc < getvariable('corte')
union all select 'prices', max(delivery_date) from prices
  where published_at_utc < getvariable('corte');

-- 9. Previsión meteo a 2 días para Madrid, en hora local
select timezone('Europe/Madrid', delivery_start_utc) hora_madrid, temperature_2m,
       wind_speed_100m, shortwave_radiation, cloud_cover, published_at_utc
from meteo where location = 'madrid' and lead_days = 2
  and delivery_start_utc >= timestamptz '2026-07-15 00:00:00+02'
order by 1 limit 24;

-- 10. Precios extremos: los 10 cuartos de hora más caros y más baratos de 2026
(select 'max' tipo, timezone('Europe/Madrid', delivery_start_utc) hora, price_es from omie
 where year(delivery_date) = 2026 order by price_es desc limit 10)
union all
(select 'min', timezone('Europe/Madrid', delivery_start_utc), price_es from omie
 where year(delivery_date) = 2026 order by price_es limit 10);
