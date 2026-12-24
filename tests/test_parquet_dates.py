import pandas as pd
import pytest

from explosive_scanner.config import Settings
from explosive_scanner.data_provider import LocalParquetProvider
from explosive_scanner.scanner import get_latest_indicators


def _bars(tz=None):
    times = pd.bdate_range("2026-01-01 15:30", periods=65, tz=tz, normalize=False)
    close = pd.Series(range(100, 165), dtype=float)
    return pd.DataFrame({
        "time": times, "open": close, "high": close + 1, "low": close - 1,
        "close": close, "volume": 1_000_000,
    })


@pytest.mark.parametrize(
    "source", ["time", "date", "index", "named_index", "time_index", "unnamed_index"]
)
def test_as_of_scan_uses_local_bar_dates(tmp_path, source):
    bars = _bars(tz="Asia/Karachi")
    cutoff = bars.loc[59, "time"].date().isoformat()
    index_names = {"named_index": "session", "time_index": "time", "unnamed_index": None}
    if source in index_names:
        bars = bars.set_index("time").rename_axis(index_names[source])
    else:
        bars = bars.rename(columns={"time": source})
    bars.iloc[::-1].to_parquet(tmp_path / "ABC.parquet")

    settings = Settings(None, "out", 0, 0, 1)
    row = get_latest_indicators(LocalParquetProvider(tmp_path), "ABC", settings, cutoff)
    assert row is not None
    assert row["date"] == cutoff
    assert row["close"] == 159.0


def test_cutoff_includes_that_days_close_but_respects_an_explicit_time(tmp_path):
    bars = _bars()
    bars.rename(columns={"time": "date"}).to_parquet(tmp_path / "ABC.parquet", index=False)
    day = bars.loc[59, "time"].date().isoformat()
    provider = LocalParquetProvider(tmp_path)
    assert provider.load_ohlcv("ABC", cutoff_date=day).iloc[-1]["close"] == 159.0
    assert provider.load_ohlcv("ABC", cutoff_date=day + " 10:00").iloc[-1]["close"] == 158.0


def test_missing_date_does_not_turn_row_numbers_into_timestamps(tmp_path):
    _bars().drop(columns="time").to_parquet(tmp_path / "ABC.parquet", index=False)
    assert LocalParquetProvider(tmp_path).load_ohlcv("ABC") is None


def test_staleness_uses_the_configured_number_of_calendar_days(tmp_path):
    bars = _bars()
    bars["time"] = bars["time"].dt.normalize()
    bars.rename(columns={"time": "date"}).to_parquet(tmp_path / "ABC.parquet", index=False)
    provider = LocalParquetProvider(tmp_path)
    settings = Settings(None, "out", 0, 3, 1)
    last_day = bars.iloc[-1]["time"]
    for age in (3, 4):
        cutoff = (last_day + pd.Timedelta(days=age)).date().isoformat()
        row = get_latest_indicators(provider, "ABC", settings, cutoff)
        assert (row is not None) == (age == 3)
