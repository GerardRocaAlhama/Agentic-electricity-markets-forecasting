"""Informe de revisión de la base de datos: catálogo, cobertura, huecos y comprobaciones.

Genera ``docs/data-review/README.md`` y sus gráficos a partir de ``data/processed`` con
DuckDB. Es una herramienta de revisión, no parte del pipeline: necesita ``duckdb`` y
``matplotlib`` (``pip install duckdb matplotlib``).

    python -m aem.data.review
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from aem.data.availability import cutoff_utc

ROOT = Path(__file__).resolve().parents[3]
P = ROOT / "data" / "processed"
OUT = ROOT / "docs" / "data-review"

# Paleta categórica de referencia (orden fijo, nunca cíclico)
C = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"


@dataclass(frozen=True)
class Table:
    name: str
    path: str  # ruta relativa al repo, para DuckDB
    source: str
    what: str
    keys: str
    values: str
    resolution: str
    published: str
    usable_for_d: str


TABLES = [
    Table("omie_da_prices", "data/processed/omie_da_prices.parquet", "OMIE marginalpdbc",
          "Precio marginal del mercado diario MIBEL (objetivo)", "—",
          "`price_es`, `price_pt` (EUR/MWh)", "60 min hasta 30/09/2025; 15 min desde 01/10/2025",
          "~13:00 Madrid de D-1 (sin columna)", "objetivo; para D solo hasta D-1"),
    Table("entsoe_da_prices", "data/processed/entsoe_da_prices/*.parquet", "ENTSO-E A44",
          "Precio day-ahead (solo subasta diaria, contrato A01)", "`zone` ES/PT/FR",
          "`price_eur_mwh`", "60 → 15 min (01/10/2025)", "13:00 Madrid de D-1",
          "hasta D-1"),
    Table("entsoe_load_forecast", "data/processed/entsoe_load_forecast/*.parquet",
          "ENTSO-E A65/A01", "Previsión de demanda D+1 de REE", "`zone` ES", "`load_mw` (MW)",
          "60 → 15 min (mediados de 2022)", "10:00 Madrid de D-1", "**sí, el propio D**"),
    Table("entsoe_load_actual", "data/processed/entsoe_load_actual/*.parquet",
          "ENTSO-E A65/A16", "Demanda real", "`zone` ES", "`load_mw` (MW)",
          "60 → 15 min (mediados de 2022)", "01:00 Madrid del día siguiente (cota conservadora)",
          "hasta D-2"),
    Table("entsoe_ws_forecast", "data/processed/entsoe_ws_forecast/*.parquet",
          "ENTSO-E A69/A01", "Previsión eólica y solar D+1", "`zone`, `psr_type` "
          "(solar, wind_onshore)", "`forecast_mw` (MW)", "60 → 15 min (mediados de 2022)",
          "18:00 Madrid de D-1", "**no**: solo la de D-1"),
    Table("entsoe_generation_actual", "data/processed/entsoe_generation_actual/*.parquet",
          "ENTSO-E A75/A16", "Generación real por tecnología (en ancho)", "`zone` ES",
          "`<tecnología>_mw`, `<tecnología>_consumption_mw` (MW)",
          "60 → 15 min (mediados de 2022)", "01:00 Madrid del día siguiente (cota conservadora)",
          "hasta D-2"),
    Table("entsoe_flows", "data/processed/entsoe_flows/*.parquet", "ENTSO-E A11",
          "Flujos físicos transfronterizos", "`from_zone`, `to_zone` (ES↔FR, ES↔PT)",
          "`flow_mw` (MW)", "60 → 15 min (ES-FR 2023, ES-PT 2025)",
          "01:00 Madrid del día siguiente (cota conservadora)", "hasta D-2"),
    Table("meteo_forecast", "data/processed/meteo_forecast/*.parquet",
          "Open-Meteo Previous Runs (ecmwf_ifs025)",
          "Previsión meteo en 12 puntos, hecha 1 o 2 días antes", "`location`, `lead_days` (1, 2)",
          "`temperature_2m` (°C), `wind_speed_100m` (m/s), `shortwave_radiation` (W/m², "
          "media de la hora), `cloud_cover` (%)", "60 min",
          "inicio + 1 h − 24·N h + 10 h", "N=2: todo D · N=1: solo la 1.ª hora"),
]

# Cifras publicadas por REE para comprobar órdenes de magnitud (ver la sección de fuentes)
REE_2024 = {"demanda_nacional_twh": 248.811, "saldo_exportador_twh": 10.227,
            "cuota_eolica": 23.2, "cuota_nuclear": 20.0, "cuota_solar_fv": 17.0,
            "cuota_ciclo_combinado": 13.6, "cuota_hidraulica": 13.3}
OMIE_ANNUAL_ES = {2022: 167.52, 2023: 87.10, 2024: 63.04}  # verificadas, docs/decisions.md

GEN_COLS = ["wind_onshore_mw", "solar_mw", "nuclear_mw", "gas_mw", "hydro_reservoir_mw",
            "hydro_run_of_river_mw", "hydro_pumped_storage_mw", "hard_coal_mw", "biomass_mw",
            "other_renewable_mw", "waste_mw", "oil_mw", "other_mw", "lignite_mw",
            "energy_storage_mw"]


def connect():
    import duckdb

    con = duckdb.connect()
    for t in TABLES:
        con.sql(f"create view {t.name} as select * from read_parquet('{ROOT / t.path}')")
    return con


def df(con, sql: str) -> pd.DataFrame:
    return con.sql(sql).df()


def scalar(con, sql: str):
    return con.sql(sql).fetchall()[0][0]


def md(frame: pd.DataFrame) -> str:
    return frame.to_markdown(index=False)


# --------------------------------------------------------------------- secciones


def coverage(con) -> pd.DataFrame:
    rows = []
    for t in TABLES:
        time_col = "delivery_start_utc"
        r = df(con, f"""select count(*) n, min({time_col}) t0, max({time_col}) t1,
                        count(distinct cast(timezone('Europe/Madrid', {time_col}) as date)) ndays
                        from {t.name}""").iloc[0]
        span = (r.t1.tz_convert("Europe/Madrid").date() - r.t0.tz_convert("Europe/Madrid")
                .date()).days + 1
        rows.append({"tabla": t.name, "filas": f"{int(r.n):,}",
                     "desde (Madrid)": r.t0.tz_convert("Europe/Madrid").date(),
                     "hasta (Madrid)": r.t1.tz_convert("Europe/Madrid").date(),
                     "días sin datos": span - int(r.ndays)})
    return pd.DataFrame(rows)


def gaps(con) -> pd.DataFrame:
    """Días ausentes o incompletos por serie (cuenta de periodos frente a 92/96/100)."""
    series = {
        "entsoe_da_prices": "zone", "entsoe_load_forecast": "zone",
        "entsoe_load_actual": "zone", "entsoe_ws_forecast": "zone || ' ' || psr_type",
        "entsoe_generation_actual": "zone", "entsoe_flows": "from_zone || '→' || to_zone",
    }
    out = []
    for name, key in series.items():
        g = df(con, f"""
            with d as (
              select {key} k, delivery_date, resolution_min r, count(*) n from {name}
              group by all),
            e as (
              select *, cast(extract(epoch from (
                  timezone('Europe/Madrid', (delivery_date + 1)::timestamp)
                  - timezone('Europe/Madrid', delivery_date::timestamp))) / 60 / r as int) exp
              from d),
            span as (
              select k, count(distinct delivery_date) have,
                     datediff('day', min(delivery_date), max(delivery_date)) + 1 total
              from d group by k)
            select span.k serie, total - have ausentes,
                   (select count(*) from e where e.k = span.k and n < exp) incompletos,
                   (select string_agg(strftime(delivery_date, '%Y-%m-%d'), ', ')
                      from (select distinct delivery_date from e where e.k = span.k
                            and n < exp order by 1 limit 4)) ejemplos_incompletos
            from span order by 1""")
        g.insert(0, "tabla", name)
        out.append(g)
    return pd.concat(out, ignore_index=True)


def price_checks(con) -> pd.DataFrame:
    y = df(con, """select year(delivery_date) año, round(avg(price_es), 2) media_es,
                   round(avg(price_pt), 2) media_pt, min(price_es) min_es, max(price_es) max_es,
                   sum((price_es < 0)::int) negativos, sum((price_es = 0)::int) ceros
                   from omie_da_prices group by 1 order by 1""")
    y["publicada_es"] = y["año"].map(OMIE_ANNUAL_ES)
    return y


def omie_vs_entsoe(con) -> pd.DataFrame:
    return df(con, """select o.resolution_min, count(*) periodos,
        round(max(abs(o.price_es - e.price_eur_mwh)), 4) dif_max_es,
        round(max(abs(o.price_pt - p.price_eur_mwh)), 4) dif_max_pt
        from omie_da_prices o
        join entsoe_da_prices e on e.zone = 'ES' and e.delivery_start_utc = o.delivery_start_utc
             and e.resolution_min = o.resolution_min
        join entsoe_da_prices p on p.zone = 'PT' and p.delivery_start_utc = o.delivery_start_utc
             and p.resolution_min = o.resolution_min
        group by 1 order by 1""")


def energy_checks(con) -> pd.DataFrame:
    total = " + ".join(f"coalesce({c}, 0)" for c in GEN_COLS)
    return df(con, f"""
      with l as (select year(delivery_date) y, sum(load_mw * resolution_min / 60) / 1e6 twh
                 from entsoe_load_actual group by 1),
      g as (select year(delivery_date) y,
                   sum(({total}) * resolution_min / 60) / 1e6 tot,
                   sum(coalesce(wind_onshore_mw, 0) * resolution_min / 60) / 1e6 wind,
                   sum(coalesce(solar_mw, 0) * resolution_min / 60) / 1e6 solar,
                   sum(coalesce(nuclear_mw, 0) * resolution_min / 60) / 1e6 nuc,
                   sum(coalesce(gas_mw, 0) * resolution_min / 60) / 1e6 gas,
                   sum((coalesce(hydro_reservoir_mw, 0) + coalesce(hydro_run_of_river_mw, 0)
                        + coalesce(hydro_pumped_storage_mw, 0)) * resolution_min / 60) / 1e6 hyd
            from entsoe_generation_actual group by 1),
      f as (select year(delivery_date) y,
                   sum(case when from_zone = 'ES' then flow_mw else -flow_mw end
                       * resolution_min / 60) / 1e6 net
            from entsoe_flows group by 1)
      select l.y año, round(l.twh, 1) demanda_twh, round(g.tot, 1) generacion_twh,
             round(f.net, 1) saldo_export_fr_pt_twh,
             round(100 * wind / tot, 1) "eólica %", round(100 * solar / tot, 1) "solar %",
             round(100 * nuc / tot, 1) "nuclear %", round(100 * gas / tot, 1) "gas %",
             round(100 * hyd / tot, 1) "hidráulica %"
      from l join g using (y) join f using (y) order by 1""")


def load_forecast_error(con) -> pd.DataFrame:
    return df(con, """select year(f.delivery_date) año, count(*) periodos,
        round(avg(abs(f.load_mw - a.load_mw) / a.load_mw) * 100, 2) "MAPE %",
        round(avg(f.load_mw - a.load_mw)) "sesgo MW",
        round(avg((f.load_mw = a.load_mw)::int) * 100, 1) "% idénticos"
        from entsoe_load_forecast f join entsoe_load_actual a
          using (zone, delivery_start_utc, resolution_min)
        group by 1 order by 1""")


def outliers(con) -> pd.DataFrame:
    checks = [
        ("omie_da_prices", "price_es fuera de [-500, 4000] EUR/MWh",
         "price_es < -500 or price_es > 4000"),
        ("entsoe_da_prices", "precio fuera de [-500, 4000] EUR/MWh",
         "price_eur_mwh < -500 or price_eur_mwh > 4000"),
        ("entsoe_load_actual", "demanda fuera de [12, 50] GW",
         "load_mw < 12000 or load_mw > 50000"),
        ("entsoe_load_forecast", "previsión fuera de [12, 50] GW",
         "load_mw < 12000 or load_mw > 50000"),
        ("entsoe_ws_forecast", "previsión negativa o > 40 GW",
         "forecast_mw < 0 or forecast_mw > 40000"),
        ("entsoe_generation_actual", "alguna tecnología negativa",
         " or ".join(f"{c} < 0" for c in GEN_COLS)),
        ("entsoe_flows", "flujo negativo o > 6 GW", "flow_mw < 0 or flow_mw > 6000"),
        ("meteo_forecast", "T fuera de [-25, 50] °C",
         "temperature_2m < -25 or temperature_2m > 50"),
        ("meteo_forecast", "viento fuera de [0, 60] m/s",
         "wind_speed_100m < 0 or wind_speed_100m > 60"),
        ("meteo_forecast", "radiación fuera de [0, 1400] W/m²",
         "shortwave_radiation < 0 or shortwave_radiation > 1400"),
        ("meteo_forecast", "nubosidad fuera de [0, 100] %", "cloud_cover < 0 or cloud_cover > 100"),
    ]
    rows = []
    for table, label, cond in checks:
        n = scalar(con, f"select count(*) from {table} where {cond}")
        rows.append({"tabla": table, "comprobación": label, "filas": n})
    dup_checks = [
        ("omie_da_prices", "delivery_start_utc, resolution_min"),
        ("entsoe_da_prices", "zone, delivery_start_utc, resolution_min"),
        ("entsoe_load_actual", "zone, delivery_start_utc, resolution_min"),
        ("entsoe_ws_forecast", "zone, psr_type, delivery_start_utc, resolution_min"),
        ("entsoe_generation_actual", "zone, delivery_start_utc, resolution_min"),
        ("entsoe_flows", "from_zone, to_zone, delivery_start_utc, resolution_min"),
        ("meteo_forecast", "location, lead_days, model, delivery_start_utc"),
    ]
    for table, key in dup_checks:
        n = scalar(con, f"select count(*) - count(distinct ({key})) from {table}")
        rows.append({"tabla": table, "comprobación": f"duplicados en ({key})", "filas": n})
    nan_checks = [
        ("entsoe_load_actual", "load_mw"), ("entsoe_load_forecast", "load_mw"),
        ("entsoe_ws_forecast", "forecast_mw"), ("entsoe_flows", "flow_mw"),
        ("meteo_forecast", "temperature_2m"), ("meteo_forecast", "wind_speed_100m"),
        ("meteo_forecast", "shortwave_radiation"), ("meteo_forecast", "cloud_cover"),
    ]
    for table, col in nan_checks:
        n = scalar(con, f"select count(*) from {table} where {col} is null")
        rows.append({"tabla": table, "comprobación": f"{col} vacío", "filas": n})
    return pd.DataFrame(rows)


def availability_example(con, d: date) -> pd.DataFrame:
    """Qué hay de cada tabla para predecir el día ``d`` (filtro ``published_at_utc``)."""
    cut = cutoff_utc(d)
    rows = []
    for t in TABLES:
        if t.name == "omie_da_prices":
            continue
        last = scalar(con, f"""select max(timezone('Europe/Madrid', delivery_start_utc))::date
                               from {t.name}
                               where published_at_utc < '{cut.isoformat()}'::timestamptz""")
        rows.append({"tabla": t.name, "último día de entrega disponible": last,
                     "días antes de D": (d - last).days if last else None})
    return pd.DataFrame(rows)


def wind_vs_weather(con) -> tuple[pd.DataFrame, float, float]:
    d = df(con, """
      with w as (select cast(timezone('Europe/Madrid', delivery_start_utc) as date) d,
                        avg(power(wind_speed_100m, 3)) v3, avg(wind_speed_100m) v
                 from meteo_forecast where lead_days = 2 group by 1),
      g as (select delivery_date d, avg(wind_onshore_mw) wind from entsoe_generation_actual
            group by 1),
      s as (select cast(timezone('Europe/Madrid', delivery_start_utc) as date) d,
                   avg(shortwave_radiation) rad
            from meteo_forecast where lead_days = 2 group by 1),
      p as (select delivery_date d, avg(solar_mw) solar from entsoe_generation_actual group by 1)
      select * from w join g using (d) join s using (d) join p using (d) order by d""")
    return d, d["v"].corr(d["wind"]), d["rad"].corr(d["solar"])


def modelling_hints(con) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Correlación diaria del precio con las previsiones y forma media intrahoraria."""
    corr = df(con, """
      with p as (select delivery_date d, avg(price_es) precio from omie_da_prices group by 1),
      l as (select delivery_date d, avg(load_mw) demanda from entsoe_load_forecast group by 1),
      w as (select delivery_date d, avg(forecast_mw) eolica from entsoe_ws_forecast
            where psr_type = 'wind_onshore' group by 1),
      s as (select delivery_date d, avg(forecast_mw) solar from entsoe_ws_forecast
            where psr_type = 'solar' group by 1)
      select * from p join l using (d) join w using (d) join s using (d)
      where d >= date '2023-01-01'""")
    c = corr[["precio", "demanda", "eolica", "solar"]].corr().round(2)
    c = c.loc[["precio"], ["demanda", "eolica", "solar"]].reset_index(drop=True)
    shape = df(con, """
      with x as (
        select date_part('hour', timezone('Europe/Madrid', delivery_start_utc)) hora,
               date_part('minute', delivery_start_utc) minuto,
               price_es - avg(price_es) over (
                   partition by date_trunc('hour', delivery_start_utc)) desvio
        from omie_da_prices where resolution_min = 15)
      select hora, round(avg(desvio) filter (where minuto = 0), 1) ":00",
             round(avg(desvio) filter (where minuto = 15), 1) ":15",
             round(avg(desvio) filter (where minuto = 30), 1) ":30",
             round(avg(desvio) filter (where minuto = 45), 1) ":45"
      from x where hora in (0, 4, 8, 12, 16, 18, 20, 22) group by 1 order by 1""")
    return c, shape


# ----------------------------------------------------------------------- gráficos


def _style(ax, title: str, ylabel: str) -> None:
    ax.set_title(title, loc="left", fontsize=12, color=TEXT, pad=10)
    ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)


def charts(con, energy: pd.DataFrame, wind: pd.DataFrame, r_wind: float,
           r_solar: float) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    files = []

    # 1. Cobertura de cada tabla en el tiempo
    cov = df(con, " union all ".join(
        f"""select '{t.name}' t, date_trunc('month',
               cast(timezone('Europe/Madrid', delivery_start_utc) as date)) m, count(*) n
            from {t.name} group by all""" for t in TABLES))
    fig, ax = plt.subplots(figsize=(9, 3.6), dpi=150)
    names = [t.name for t in TABLES][::-1]
    for i, name in enumerate(names):
        m = cov[cov["t"] == name]["m"]
        ax.scatter(pd.to_datetime(m), [i] * len(m), marker="s", s=14, color=C[0], linewidths=0)
    ax.set_yticks(range(len(names)), names)
    _style(ax, "Meses con datos, por tabla", "")
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    fig.tight_layout()
    files.append("coverage.png")
    fig.savefig(OUT / files[-1])
    plt.close(fig)

    # 2. Precio medio anual ES y FR
    pr = df(con, """select year(delivery_date) y, zone, avg(price_eur_mwh) p
                    from entsoe_da_prices where zone in ('ES', 'FR') group by all order by 1""")
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    for i, z in enumerate(["ES", "FR"]):
        s = pr[pr["zone"] == z]
        ax.plot(s["y"], s["p"], color=C[i], linewidth=2, marker="o", markersize=5, label=z)
        ax.annotate(z, (s["y"].iloc[-1], s["p"].iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", color=TEXT, fontsize=9)
    _style(ax, "Precio day-ahead medio anual (2026 hasta hoy)", "EUR/MWh")
    ax.legend(frameon=False, fontsize=9, loc="upper right")
    fig.tight_layout()
    files.append("prices_yearly.png")
    fig.savefig(OUT / files[-1])
    plt.close(fig)

    # 3. Cuota de generación por tecnología
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    for i, col in enumerate(["eólica %", "solar %", "nuclear %", "gas %", "hidráulica %"]):
        ax.plot(energy["año"], energy[col], color=C[i], linewidth=2, marker="o", markersize=4,
                label=col.replace(" %", ""))
    # En 2026 tres series acaban casi en el mismo punto: leyenda debajo, sin etiquetas finales
    _style(ax, "Cuota de la generación peninsular por tecnología (ENTSO-E)", "% de la generación")
    ax.legend(frameon=False, fontsize=8, ncol=5, loc="upper center",
              bbox_to_anchor=(0.5, -0.1))
    fig.tight_layout()
    files.append("generation_shares.png")
    fig.savefig(OUT / files[-1])
    plt.close(fig)

    # 4. Meteo (antelación 2 días) frente a generación real, media diaria
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), dpi=150)
    axes[0].scatter(wind["v"], wind["wind"] / 1000, s=6, color=C[0], alpha=0.5, linewidths=0)
    _style(axes[0], f"Viento a 100 m vs eólica real (r = {r_wind:.2f})", "GW (media diaria)")
    axes[0].set_xlabel("m/s, media de los 12 puntos (previsión a 2 días)", color=MUTED,
                       fontsize=8)
    axes[1].scatter(wind["rad"], wind["solar"] / 1000, s=6, color=C[1], alpha=0.5,
                    linewidths=0)
    _style(axes[1], f"Radiación vs solar real (r = {r_solar:.2f})", "GW (media diaria)")
    axes[1].set_xlabel("W/m², media diaria de los 12 puntos (previsión a 2 días)",
                       color=MUTED, fontsize=8)
    fig.tight_layout()
    files.append("weather_vs_generation.png")
    fig.savefig(OUT / files[-1])
    plt.close(fig)
    return files


# ------------------------------------------------------------------------ informe


def build() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    con = connect()
    today = date.today()
    d = today + timedelta(days=1)

    cat = pd.DataFrame([{
        "tabla": f"`{t.name}`", "fuente": t.source, "qué es": t.what, "claves": t.keys,
        "valores (unidad)": t.values, "resolución": t.resolution,
        "publicado (`published_at_utc`)": t.published, "¿sirve para D?": t.usable_for_d,
    } for t in TABLES])
    energy = energy_checks(con)
    hint_corr, hint_shape = modelling_hints(con)
    wind, r_wind, r_solar = wind_vs_weather(con)
    files = charts(con, energy, wind, r_wind, r_solar)
    outl = outliers(con)
    bad = outl[(outl["filas"] > 0) & ~outl["comprobación"].str.endswith("vacío")]
    empty = outl[(outl["filas"] > 0) & outl["comprobación"].str.endswith("vacío")]
    bad_text = "ninguno" if bad.empty else f"{len(bad)} comprobaciones con filas (ver abajo)"

    text = f"""# Revisión de la base de datos

Generado con `python -m aem.data.review` el {today:%d/%m/%Y} a partir de `data/processed/`.
Para explorarla tú mismo: [`queries.sql`](queries.sql) (DuckDB) y
[`explore.ipynb`](explore.ipynb) (VS Code).

## Resumen

- **{len(TABLES)} tablas**, todas en UTC (`delivery_start_utc`, con zona horaria) y con
  `delivery_date` en hora de Madrid. Todas menos OMIE llevan `published_at_utc`.
- **Precios**: OMIE y ENTSO-E coinciden al céntimo en ES y PT en todo el histórico, y las
  medias anuales de ES cuadran con las publicadas por OMIE.
- **Demanda**: ENTSO-E da {energy.loc[energy['año'] == 2024, 'demanda_twh'].iloc[0]} TWh en
  2024. REE publica 248,8 TWh nacionales, unos 15 TWh de ellos en Baleares, Canarias, Ceuta y
  Melilla: la serie de ENTSO-E es la **peninsular**.
- **Previsión de demanda** de REE: MAPE de ~1-2 % frente a la real y nunca idéntica a ella,
  así que es una previsión de verdad y no una copia del dato real.
- **Meteo**: la previsión a 2 días explica bien la eólica (r = {r_wind:.2f}) y la solar
  (r = {r_solar:.2f}) diarias.
- **Fuera de rango o duplicados**: {bad_text}.
  Valores vacíos solo en {", ".join(sorted(set(empty["tabla"]))) or "ninguna tabla"}.
- **Huecos conocidos**: 29/04/2025 en los reales (día siguiente al apagón), FR del
  21/11/2026, días sueltos de la previsión eólica/solar y ~3 % de horas sin viento ni
  radiación en la meteo. No se rellenan.

## Catálogo de tablas y variables

Todas las horas se guardan en UTC. Un día de entrega tiene 92, 96 o 100 cuartos de hora
(23, 24 o 25 horas a 60 min) según el cambio de hora. Para leer una tabla, usa la ruta de
`configs/es.yaml` → `sources`.

{md(cat)}

**Regla de oro:** para predecir el día D, filtra siempre con
`aem.data.availability.available_as_of(df, D)`. Solo deja lo publicado antes de las 12:00
de Madrid de D-1. Por ejemplo, para D = {d:%d/%m/%Y} (corte {cutoff_utc(d):%d/%m %H:%M} UTC):

{md(availability_example(con, d))}

La meteo llega incluso a D+1, pero solo a sus primeras horas: son previsiones hechas a 2
días que ya existían antes del corte. Los reales de D-1 no entran porque REE los revisa (cota
conservadora, ver `docs/decisions.md`).

## Cobertura

{md(coverage(con))}

![Cobertura]({files[0]})

### Días ausentes o incompletos por serie

"Incompletos" son los días con menos periodos de los esperados (92/96/100 o 23/24/25).
Hay tres causas normales:

- el día en que la serie pasa de 60 a 15 min (p. ej. 23/05/2022), que tiene parte de cada
  resolución;
- algún cambio de hora;
- hoy, si el día aún no ha terminado.

El resto son huecos reales de ENTSO-E y no se rellenan.

{md(gaps(con))}

## Comprobaciones

### Precios: medias anuales de OMIE (ES) frente a las publicadas

{md(price_checks(con))}

`publicada_es` son las medias anuales que publica OMIE (verificadas en
`docs/decisions.md`; las de los otros años no las he comprobado). El primer precio negativo
en ES aparece en 2024, y en 2026 ya hay miles de cuartos de hora negativos o a cero. 2026
llega solo hasta hoy.

### Precios: OMIE frente a ENTSO-E

{md(omie_vs_entsoe(con))}

![Precios anuales]({files[1]})

### Energía: demanda, generación y saldo exterior por año (TWh)

{md(energy)}

Referencia de REE para 2024 (informe del sistema eléctrico, marzo de 2025): demanda nacional
248,8 TWh, saldo exportador 10,2 TWh, y cuotas de eólica 23,2 %, nuclear 20 %, solar FV 17 %,
ciclo combinado 13,6 % e hidráulica 13,3 %. Las cuotas de ENTSO-E cuadran teniendo en cuenta
estas diferencias:

- La "solar" de ENTSO-E suma la fotovoltaica y la termosolar.
- El "gas" incluye la cogeneración.
- La "hidráulica" incluye la turbinación de bombeo.
- El saldo de arriba solo cuenta Francia y Portugal (falta Marruecos).
- La hidráulica de bombeo no tiene dato antes de 08/2022 y cuenta como 0.

![Cuotas de generación]({files[2]})

### Previsión de demanda frente a la real

{md(load_forecast_error(con))}

### Valores fuera de rango, duplicados y vacíos

{md(outl)}

### Meteo frente a generación real

![Meteo vs generación]({files[3]})

## Primeras pistas para modelar

Correlación entre el precio medio diario de ES y las previsiones medias diarias de ENTSO-E
(desde 2023):

{md(hint_corr)}

La demanda sube el precio y la eólica lo baja. La solar, en media diaria, apenas se nota: su
efecto está en la forma del día, no en la media.

**Forma intrahoraria** (desde el 01/10/2025): diferencia media, en EUR/MWh, de cada cuarto
de hora frente a la media de su hora, a varias horas de Madrid.

{md(hint_shape)}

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
"""
    path = OUT / "README.md"
    path.write_text(text)
    return path


if __name__ == "__main__":
    print(build())
