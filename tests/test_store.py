from __future__ import annotations

import os

import polars as pl

from explosive_scanner.store import ScanStore


def _rows():
    return [
        {"date": "2026-12-14", "symbol": "AAA", "explosive_score": 50.0, "close": 10.5},
        {"date": "2026-12-14", "symbol": "BBB", "explosive_score": 60.0, "close": 20.0},
        {"date": "2026-12-13", "symbol": "AAA", "explosive_score": 40.0, "close": 10.0},
    ]


def test_roundtrip_and_key_upsert(tmp_path):
    store = ScanStore(str(tmp_path / "history"))
    assert store.append(_rows()) == 3

    first = store.load()
    assert first.height == 3
    assert set(first["symbol"].to_list()) == {"AAA", "BBB"}

    # Same key, newer value: the old row is replaced, not duplicated.
    store.append({"date": "2026-12-14", "symbol": "AAA", "explosive_score": 55.0})
    second = store.load(symbols=["AAA"])
    assert second.height == 2
    latest = second.filter(pl.col("date") == "2026-12-14")
    assert latest["explosive_score"].to_list() == [55.0]


def test_filter_by_date_and_symbol(tmp_path):
    store = ScanStore(str(tmp_path / "history"))
    store.append(_rows())

    day = store.load(start="2026-12-14", end="2026-12-14")
    assert day.height == 2
    assert sorted(day["symbol"].to_list()) == ["AAA", "BBB"]

    aaa = store.load(symbols="AAA")
    assert aaa.height == 2


def test_column_projection_and_empty_store(tmp_path):
    store = ScanStore(str(tmp_path / "history"))
    empty = store.load()
    assert empty.height == 0

    store.append(_rows())
    projected = store.load(columns=["symbol", "explosive_score"])
    assert "close" not in projected.columns
    assert projected.height == 3


def test_projected_load_keeps_only_latest_score_per_key(tmp_path):
    store = ScanStore(str(tmp_path / "history"))
    store.append(_rows())
    store.append({"date": "2026-12-14", "symbol": "AAA", "explosive_score": 55.0})

    scores = store.load(columns=["explosive_score"], symbols="AAA")
    assert scores.to_dict(as_series=False) == {"explosive_score": [40.0, 55.0]}
    physical = store.load(columns=["explosive_score"], symbols="AAA", dedupe=False)
    assert physical.height == 3


def test_projection_uses_the_full_intraday_key(tmp_path):
    store = ScanStore(
        str(tmp_path / "history_1h"),
        time_col="scan_time",
        key=("scan_time", "rank", "symbol"),
    )
    row = {"scan_time": "2026-12-14 10:00:00", "symbol": "AAA", "rank": 1, "score": 2}
    store.append([row, {**row, "rank": 2, "score": 1}])
    store.append({**row, "score": 3})

    projected = store.load(columns=["symbol", "score"])
    assert projected.to_dicts() == [{"symbol": "AAA", "score": 1}, {"symbol": "AAA", "score": 3}]


def test_schema_growth_is_unified(tmp_path):
    store = ScanStore(str(tmp_path / "history"))
    store.append(_rows())
    store.append(
        {"date": "2026-12-12", "symbol": "CCC", "explosive_score": 70.0, "new_flag": "x"}
    )
    loaded = store.load()
    assert loaded.height == 4
    assert "new_flag" in loaded.columns
    # Old rows get a null for the new column instead of being dropped.
    assert loaded.filter(pl.col("symbol") == "AAA")["new_flag"].is_null().all()


def test_compact_keeps_latest_and_reduces_files(tmp_path):
    store = ScanStore(str(tmp_path / "history"))
    store.append(_rows())
    store.append({"date": "2026-12-14", "symbol": "AAA", "explosive_score": 55.0})

    before = store.stats()
    result = store.compact()
    after = store.stats()

    assert result["rows"] == after["rows"] == 3
    assert result["files_after"] <= result["files_before"]
    assert before["rows"] == 3


def test_intraday_key_and_string_timestamps(tmp_path):
    store = ScanStore(
        str(tmp_path / "history_1h"),
        time_col="scan_time",
        key=("scan_time", "rank", "symbol"),
    )
    rows = [
        {"scan_time": "2026-12-14 10:00:00+05:00", "rank": 1, "symbol": "AAA", "score": 1.0},
        {"scan_time": "2026-12-14 10:00:00+05:00", "rank": 2, "symbol": "BBB", "score": 2.0},
        {"scan_time": "2026-11-01 10:00:00+05:00", "rank": 1, "symbol": "AAA", "score": 3.0},
    ]
    store.append(rows)
    all_rows = store.load()
    assert all_rows.height == 3

    december = store.load(start="2026-12-01", end="2026-12-31")
    assert december.height == 2
    assert set(december["symbol"].to_list()) == {"AAA", "BBB"}


def test_stats_reports_rows_and_partitions(tmp_path):
    store = ScanStore(str(tmp_path / "history"))
    store.append(_rows())
    stats = store.stats()
    assert stats["rows"] == 3
    assert stats["files"] >= 1
    assert stats["partitions"] == ["year=2026/month=12"]
    assert stats["size_mb"] >= 0.0
