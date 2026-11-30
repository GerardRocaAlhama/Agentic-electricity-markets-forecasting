"""TEMPORAL (se borra antes del merge): verifica con datos reales lo que no se puede
comprobar desde la sesión de Claude (sin red a las fuentes ni token). Escribe
data/verify/report.md."""

from datetime import date
from pathlib import Path

import pandas as pd

from aem.data import entsoe, meteo, omie

OUT = Path("data/verify/report.md")
L: list[str] = []


def p(s: str = "") -> None:
    print(s)
    L.append(s)


def section(t: str) -> None:
    p(f"\n## {t}\n")


def size_mb(path: Path) -> float:
    files = path.rglob("*") if path.is_dir() else [path]
    return sum(f.stat().st_size for f in files if f.is_file()) / 1e6


section("ENTSO-E: resumen por dataset")
DST = [date(2025, 3, 30), date(2025, 10, 26), date(2025, 10, 30), date(2025, 11, 5)]
for name, ds in entsoe.DATASETS.items():
    path = entsoe.processed_path(name)
    if not path.exists():
        p(f"### {name}: NO HAY PARQUET")
        continue
    df = pd.read_parquet(path)
    p(f"### {name}  ({size_mb(path):.2f} MB, {len(df)} filas)")
    keys = [c for c in ds.unique if c not in ("delivery_start_utc", "resolution_min")]
    g = df.groupby(keys).agg(first=("delivery_date", "min"), last=("delivery_date", "max"),
                             n=("delivery_date", "size"),
                             nan=(entsoe.value_columns(name, df)[0],
                                  lambda s: int(s.isna().sum())))
    p("```\n" + g.to_string() + "\n```")
    df["year"] = pd.to_datetime(df["delivery_date"]).dt.year
    p("resolución por año:\n```\n"
      + df.groupby(["year", "resolution_min"]).size().unstack(fill_value=0).to_string()
      + "\n```")
    for d in DST:
        sub = df[df["delivery_date"] == d]
        p(f"- {d}: " + ", ".join(f"{k}={v}" for k, v in
                                  sub.groupby(keys + ["resolution_min"]).size().items()))
    for msg in entsoe.check_quality(name, df.drop(columns="year"))[:10]:
        p(f"- calidad: {msg}")

section("ENTSO-E vs OMIE (mismo precio MIBEL)")
pr = pd.read_parquet(entsoe.processed_path("da_prices"))
om = pd.read_parquet(omie.PROCESSED_QH)
om = om[om.get("source", "omie") == "omie"] if "source" in om else om
for zone, col in (("ES", "price_es"), ("PT", "price_pt")):
    m = pr[pr["zone"] == zone].merge(om, on=["delivery_start_utc", "resolution_min"])
    diff = (m["price_eur_mwh"] - m[col]).abs()
    p(f"- {zone}: {len(m)} periodos comunes, |dif| máx {diff.max():.4f}, "
      f"{int((diff > 0.01).sum())} con dif > 0,01")
    bad = m[diff > 0.01].head(5)
    if len(bad):
        p("```\n" + bad[["delivery_start_utc", "resolution_min", "price_eur_mwh", col]]
          .to_string() + "\n```")

section("Previsión vs real de carga (sanity)")
lf = pd.read_parquet(entsoe.processed_path("load_forecast"))
la = pd.read_parquet(entsoe.processed_path("load_actual"))
m = lf.merge(la, on=["zone", "delivery_start_utc", "resolution_min"], suffixes=("_f", "_a"))
mape = ((m["load_mw_f"] - m["load_mw_a"]).abs() / m["load_mw_a"]).mean()
p(f"- {len(m)} periodos, MAPE previsión D-1 = {mape:.2%}")

section("OMIE tras fill-gaps")
om = pd.read_parquet(omie.PROCESSED_QH)
p(f"- días ausentes: {omie.missing_days(om)}")
if "source" in om:
    p(f"- filas por fuente: {om['source'].value_counts().to_dict()}")
    p(f"- días rellenados: {sorted(set(om.loc[om['source'] == 'entsoe', 'delivery_date']))}")

section("Open-Meteo")
if meteo.PROCESSED.exists():
    mt = pd.read_parquet(meteo.PROCESSED)
    p(f"{size_mb(meteo.PROCESSED):.2f} MB, {len(mt)} filas")
    g = mt.groupby(["location", "lead_days"]).agg(
        first=("delivery_start_utc", "min"), last=("delivery_start_utc", "max"),
        n=("delivery_start_utc", "size"))
    p("```\n" + g.to_string() + "\n```")
    p("fracción no nula por variable y antelación:\n```\n"
      + mt.groupby("lead_days")[list(meteo.VARIABLES)].apply(lambda x: x.notna().mean())
      .round(3).to_string() + "\n```")
    for msg in meteo.check_quality(mt)[:15]:
        p(f"- calidad: {msg}")
    a = mt[(mt["location"] == "madrid")].pivot_table(
        index="delivery_start_utc", columns="lead_days", values="temperature_2m")
    p(f"- Madrid: corr(T día-1, T día-2) = {a.corr().iloc[0, 1]:.3f}; "
      f"|dif| media = {(a[1] - a[2]).abs().mean():.2f} °C")
else:
    p("NO HAY PARQUET")

section("Probe")
if entsoe.PROBE_CSV.exists():
    p("```\n" + pd.read_csv(entsoe.PROBE_CSV).to_string(index=False) + "\n```")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("# Verificación con datos reales\n" + "\n".join(L) + "\n")
