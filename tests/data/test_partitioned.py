"""Monthly parquets: upsert rewrites only what changes, and new values win."""

import pandas as pd

from aem.data.partitioned import read_dataset, upsert


def frame(start: str, periods: int, value: float) -> pd.DataFrame:
    t = pd.date_range(start, periods=periods, freq="h", tz="UTC")
    return pd.DataFrame({"delivery_start_utc": t, "zone": "ES", "v": value})


def test_upsert_splits_by_madrid_month_and_overwrites(tmp_path):
    # 31/01 23:00 UTC is already 1 February in Madrid
    df = frame("2024-01-31 21:00", 3, 1.0)
    assert upsert(tmp_path, df, ["zone", "delivery_start_utc"]) == ["2024-01", "2024-02"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2024-01.parquet", "2024-02.parquet"]
    # same information: nothing is rewritten
    assert upsert(tmp_path, df, ["zone", "delivery_start_utc"]) == []
    # revision of one February hour: only February changes and the new value wins
    rev = frame("2024-01-31 23:00", 1, 2.0)
    assert upsert(tmp_path, rev, ["zone", "delivery_start_utc"]) == ["2024-02"]
    out = read_dataset(tmp_path).sort_values("delivery_start_utc")
    assert list(out["v"]) == [1.0, 1.0, 2.0]
