"""TEMPORAL: guarda crudos pequeños de ENTSO-E A44 para inspeccionar las series de ES."""

from datetime import date
from pathlib import Path

import requests

from aem.data import entsoe

OUT = Path("data/verify/raw")
OUT.mkdir(parents=True, exist_ok=True)
s = requests.Session()
for zone, d in (("ES", date(2025, 11, 5)), ("ES", date(2025, 9, 15)), ("PT", date(2025, 11, 5)),
                ("ES", date(2026, 11, 29)), ("FR", date(2026, 11, 21))):
    start = entsoe._local_midnight_utc(d)
    end = entsoe._local_midnight_utc(date.fromordinal(d.toordinal() + 1))
    body = entsoe.fetch(s, entsoe.DATASETS["da_prices"].params(zone), start, end)
    (OUT / f"a44_{zone}_{d}.xml").write_bytes(body or b"NO DATA")
