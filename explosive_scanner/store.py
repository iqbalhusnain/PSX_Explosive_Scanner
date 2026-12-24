"""Fast local persistence for scan results.

Scan output is written as a hive-partitioned Parquet dataset
(``year=YYYY/month=MM``) and read back lazily with polars, so a date-range or
single-symbol query only touches the files it needs. Re-saving a row with the
same key keeps the newest version.

The store is deliberately source-agnostic: it never reads market data, it only
persists the rows a scanner already produced. Nothing here knows where the
prices came from.

Typical use::

    from explosive_scanner.store import ScanStore

    store = ScanStore("scan_history")          # key = (date, symbol)
    store.append(results["rows"])              # small scanner output
    df = store.load(start="2026-01-01", end="2026-12-31", symbols=["AAA"])

    # Intraday rows with their own key and timestamp column:
    intraday = ScanStore(
        "scan_history_1h",
        time_col="scan_time",
        key=("scan_time", "rank", "symbol"),
    )
"""
from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from datetime import date, datetime, timezone
from typing import Any, Iterable, Sequence

import pandas as pd
import polars as pl

DEFAULT_TIME_COL = "date"
DEFAULT_KEY = ("date", "symbol")
MANIFEST_NAME = "store.json"
STORE_VERSION = 1


class ScanStoreError(RuntimeError):
    """Raised when the store is asked to do something it cannot do."""


# ---------------------------------------------------------------------------
# dtype (de)serialisation so an empty store still knows its columns
# ---------------------------------------------------------------------------
_SIMPLE_DTYPES = {
    "Boolean": pl.Boolean,
    "Int8": pl.Int8,
    "Int16": pl.Int16,
    "Int32": pl.Int32,
    "Int64": pl.Int64,
    "UInt8": pl.UInt8,
    "UInt16": pl.UInt16,
    "UInt32": pl.UInt32,
    "UInt64": pl.UInt64,
    "Float32": pl.Float32,
    "Float64": pl.Float64,
    "String": pl.String,
    "Date": pl.Date,
    "Null": pl.Null,
}


def _dtype_to_str(dtype: pl.DataType) -> str:
    return str(dtype)


def _dtype_from_str(text: str) -> pl.DataType:
    if text.startswith("Datetime"):
        unit = re.search(r"time_unit='?([a-z]+)'?", text)
        tz = re.search(r"time_zone='([^']+)'", text)
        return pl.Datetime(
            unit.group(1) if unit else "us",
            tz.group(1) if tz else None,
        )
    return _SIMPLE_DTYPES.get(text, pl.String)


# ---------------------------------------------------------------------------
# input normalisation
# ---------------------------------------------------------------------------
def _as_polars(rows: Any) -> pl.DataFrame:
    """Accept polars, pandas, a dict, or an iterable of dicts."""
    if isinstance(rows, pl.DataFrame):
        return rows
    if isinstance(rows, pd.DataFrame):
        return pl.from_pandas(rows, nan_to_null=True)
    if isinstance(rows, dict):
        return pl.from_dicts([rows], infer_schema_length=None)
    materialised = list(rows)
    if not materialised:
        return pl.DataFrame()
    if isinstance(materialised[0], dict):
        return pl.from_dicts(materialised, infer_schema_length=None)
    raise ScanStoreError(
        "rows must be a DataFrame or an iterable of dicts, got "
        f"{type(materialised[0]).__name__}"
    )


def _align(df: pl.DataFrame, schema: dict[str, pl.DataType]) -> pl.DataFrame:
    """Project ``df`` onto ``schema``, filling absent columns with nulls."""
    exprs: list[pl.Expr] = []
    for name, dtype in schema.items():
        if name in df.columns:
            exprs.append(pl.col(name).cast(dtype, strict=False).alias(name))
        else:
            exprs.append(pl.lit(None, dtype=dtype).alias(name))
    return df.select(exprs)


def _parse_year_month(series: pl.Series) -> tuple[pl.Series, pl.Series]:
    """Return integer year/month series for a string, date or datetime column."""
    if series.dtype == pl.Date or isinstance(series.dtype, pl.Datetime):
        stamps = series.to_pandas()
    else:
        stamps = pd.to_datetime(series.to_pandas(), format="mixed", errors="coerce")
    if stamps.isna().all():
        raise ScanStoreError("time column contains no parseable timestamps")
    years = pl.Series("year", stamps.dt.year.astype("int32").tolist(), dtype=pl.Int32)
    months = pl.Series("month", stamps.dt.month.astype("int32").tolist(), dtype=pl.Int32)
    return years, months


# ---------------------------------------------------------------------------
# store
# ---------------------------------------------------------------------------
class ScanStore:
    """Append-only Parquet store with newest-wins deduplication.

    Parameters
    ----------
    root:
        Directory that holds the dataset. Created on first write.
    time_col:
        Column used to derive ``year``/``month`` partitions and to filter by
        date. Defaults to ``"date"`` (the public scanner's column).
    key:
        Columns that identify one row. Re-appending the same key replaces the
        earlier version.
    """

    def __init__(
        self,
        root: str,
        *,
        time_col: str = DEFAULT_TIME_COL,
        key: Sequence[str] = DEFAULT_KEY,
    ) -> None:
        self.root = os.path.abspath(root)
        self.time_col = time_col
        self.key = tuple(key)
        self.manifest_path = os.path.join(self.root, MANIFEST_NAME)

    # -- internals ---------------------------------------------------------
    def _files(self) -> list[str]:
        if not os.path.isdir(self.root):
            return []
        out: list[str] = []
        for base, _dirs, names in os.walk(self.root):
            for name in names:
                if name.endswith(".parquet"):
                    out.append(os.path.join(base, name))
        return sorted(out)

    def _load_manifest(self) -> dict:
        if not os.path.exists(self.manifest_path):
            return {}
        try:
            with open(self.manifest_path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_manifest(self, manifest: dict) -> None:
        os.makedirs(self.root, exist_ok=True)
        tmp = self.manifest_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=2, sort_keys=True)
        os.replace(tmp, self.manifest_path)

    def _columns(self, manifest: dict | None = None) -> dict[str, pl.DataType]:
        manifest = manifest if manifest is not None else self._load_manifest()
        raw = manifest.get("columns") or {}
        return {name: _dtype_from_str(text) for name, text in raw.items()}

    @staticmethod
    def _count_rows(files: Iterable[str]) -> int:
        try:
            import pyarrow.parquet as pq
        except ImportError:  # pragma: no cover - pyarrow is a dependency
            return 0
        total = 0
        for path in files:
            try:
                total += pq.ParquetFile(path).metadata.num_rows
            except Exception:
                continue
        return total

    def _write_partitioned(self, df: pl.DataFrame, root: str) -> int:
        """Write ``df`` under ``root/year=.../month=...`` and return file count."""
        if df.height == 0:
            return 0
        years, months = _parse_year_month(df[self.time_col])
        df = df.with_columns(years, months)
        written = 0
        for part_key, part in df.partition_by(
            ["year", "month"], as_dict=True, include_key=False
        ).items():
            year, month = int(part_key[0]), int(part_key[1])
            folder = os.path.join(root, f"year={year}", f"month={month:02d}")
            os.makedirs(folder, exist_ok=True)
            name = "part-{}-{}.parquet".format(
                datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f"),
                uuid.uuid4().hex[:8],
            )
            target = os.path.join(folder, name)
            tmp = target + ".tmp"
            part.write_parquet(tmp, compression="zstd", row_group_size=100_000)
            os.replace(tmp, target)
            written += 1
        return written

    def _swap_in(self, new_root: str) -> None:
        """Replace this store's partition folders with the freshly written ones."""
        os.makedirs(self.root, exist_ok=True)
        trash = os.path.join(self.root, f".trash-{uuid.uuid4().hex[:8]}")
        os.makedirs(trash, exist_ok=True)
        for name in os.listdir(self.root):
            path = os.path.join(self.root, name)
            if not os.path.isdir(path) or not name.startswith("year="):
                continue
            os.replace(path, os.path.join(trash, name))
        for name in os.listdir(new_root):
            path = os.path.join(new_root, name)
            if os.path.isdir(path) and name.startswith("year="):
                os.replace(path, os.path.join(self.root, name))
        shutil.rmtree(trash, ignore_errors=True)
        shutil.rmtree(new_root, ignore_errors=True)

    # -- public API --------------------------------------------------------
    def append(self, rows: Any) -> int:
        """Add rows, replacing any earlier row with the same key.

        Returns the number of input rows written (before deduplication).
        """
        df = _as_polars(rows)
        if df.height == 0:
            return 0
        missing = [c for c in (self.time_col, *self.key) if c not in df.columns]
        if missing:
            raise ScanStoreError(
                f"missing required column(s) {missing}; got {df.columns}"
            )

        manifest = self._load_manifest()
        if not manifest:
            manifest = {
                "version": STORE_VERSION,
                "time_col": self.time_col,
                "key": list(self.key),
                "columns": {},
                "next_seq": 0,
                "n_rows": 0,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }

        current = self._columns(manifest)
        target: dict[str, pl.DataType] = dict(current)
        new_columns = [c for c in df.columns if c not in target]
        for name in new_columns:
            target[name] = df.schema[name]
        # Internal bookkeeping columns always exist.
        target.setdefault("saved_at", pl.Datetime("us", "UTC"))
        target.setdefault("saved_seq", pl.Int64)

        start_seq = int(manifest.get("next_seq", 0))
        df = df.with_columns(
            pl.lit(datetime.now(timezone.utc), dtype=pl.Datetime("us", "UTC")).alias(
                "saved_at"
            ),
            (pl.int_range(start_seq, start_seq + df.height, dtype=pl.Int64)).alias(
                "saved_seq"
            ),
        )
        df = _align(df, target)

        manifest["columns"] = {k: _dtype_to_str(v) for k, v in target.items()}
        manifest["next_seq"] = start_seq + df.height
        manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
        manifest["deduped"] = False
        # Reserve the sequence range before writing parts.
        self._save_manifest(manifest)

        if new_columns and self._files():
            # A new column appeared: rewrite the whole dataset so every file
            # shares one schema (Parquet readers do not union schemas well).
            combined = self._read_all(target)
            combined = pl.concat([combined, df], how="diagonal_relaxed")
            self._rewrite(combined, target)
        else:
            self._write_partitioned(df, self.root)

        manifest["n_rows"] = self._count_rows(self._files())
        self._save_manifest(manifest)
        return df.height

    def _read_all(self, schema: dict[str, pl.DataType] | None = None) -> pl.DataFrame:
        files = self._files()
        target = schema or self._columns()
        if not files:
            return pl.DataFrame(schema=target)
        frames = [pl.read_parquet(path) for path in files]
        return pl.concat(frames, how="diagonal_relaxed")

    def _rewrite(
        self, df: pl.DataFrame, schema: dict[str, pl.DataType] | None = None
    ) -> None:
        target = schema or self._columns()
        if target:
            df = _align(df, target)
        if "saved_seq" in df.columns and set(self.key).issubset(df.columns):
            df = df.sort("saved_seq").unique(
                subset=list(self.key), keep="last", maintain_order=True
            )
        tmp_root = os.path.join(
            os.path.dirname(self.root), f".{os.path.basename(self.root)}-{uuid.uuid4().hex[:8]}"
        )
        os.makedirs(tmp_root, exist_ok=True)
        try:
            self._write_partitioned(df, tmp_root)
            self._swap_in(tmp_root)
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)

    def load(
        self,
        *,
        start: str | date | datetime | None = None,
        end: str | date | datetime | None = None,
        symbols: str | Sequence[str] | None = None,
        columns: Sequence[str] | None = None,
        dedupe: bool | None = None,
    ) -> pl.DataFrame:
        """Return the newest version of every matching row.

        ``start``/``end`` are inclusive calendar dates when the time column is
        text (the scanner stores ``YYYY-MM-DD``). They are compared directly
        when the column is a date/datetime.

        ``dedupe=None`` (the default) skips the newest-wins pass when the store
        is known to be compacted, which makes full reads cheaper. Pass ``True``
        to force it or ``False`` to accept physical rows as they lie.
        """
        manifest = self._load_manifest()
        target = self._columns(manifest)
        if dedupe is None:
            dedupe = not bool(manifest.get("deduped", False))

        selected = list(columns) if columns is not None else list(target)
        needed = list(selected)
        if dedupe:
            # Keep the full row identity until newest-wins has been applied.
            for name in (*self.key, "saved_seq"):
                if name in target and name not in needed:
                    needed.append(name)

        files = self._files()
        if not files:
            return pl.DataFrame(
                schema={c: target[c] for c in selected if c in target}
            )

        lf = pl.scan_parquet(
            os.path.join(self.root, "**", "*.parquet"),
            hive_partitioning=True,
            missing_columns="insert",
            extra_columns="ignore",
        )

        # Partition pruning: a filter on the hive columns skips whole folders.
        partitions = self._partition_filter(start, end)
        if partitions is not None:
            lf = lf.filter(partitions)

        if start is not None or end is not None:
            lf = lf.filter(self._time_filter(start, end))

        if symbols is not None:
            wanted = [symbols] if isinstance(symbols, str) else list(symbols)
            lf = lf.filter(pl.col("symbol").is_in(wanted))

        present = [c for c in needed if c in lf.collect_schema()]
        lf = lf.select(present)
        out = lf.collect()
        if dedupe and out.height and set(self.key).issubset(out.columns):
            out = (
                out.sort("saved_seq")
                .unique(subset=list(self.key), keep="last", maintain_order=True)
                .sort("saved_seq")
            )
        if columns is not None:
            out = out.select([c for c in selected if c in out.columns])
        return out

    def _partition_filter(self, start, end) -> pl.Expr | None:
        if start is None and end is None:
            return None
        lo = self._as_date(start) if start is not None else None
        hi = self._as_date(end) if end is not None else None
        expr = pl.lit(True)
        if lo is not None:
            expr = expr & (
                (pl.col("year") > lo.year)
                | ((pl.col("year") == lo.year) & (pl.col("month") >= lo.month))
            )
        if hi is not None:
            expr = expr & (
                (pl.col("year") < hi.year)
                | ((pl.col("year") == hi.year) & (pl.col("month") <= hi.month))
            )
        return expr

    def _time_filter(self, start, end) -> pl.Expr:
        dtype = self._columns().get(self.time_col, pl.String)
        if dtype == pl.Date or isinstance(dtype, pl.Datetime):
            lo = pd.Timestamp(start) if start is not None else None
            hi = pd.Timestamp(end) if end is not None else None
            tz = getattr(dtype, "time_zone", None)
            if tz:
                if lo is not None and lo.tzinfo is None:
                    lo = lo.tz_localize(tz)
                if hi is not None and hi.tzinfo is None:
                    hi = hi.tz_localize(tz)
            expr = pl.lit(True)
            if lo is not None:
                expr = expr & (pl.col(self.time_col) >= pl.lit(lo.to_pydatetime()))
            if hi is not None:
                expr = expr & (
                    pl.col(self.time_col)
                    < pl.lit((hi + pd.Timedelta(days=1)).to_pydatetime())
                )
            return expr
        # Text timestamps: compare the leading YYYY-MM-DD.
        lo = self._as_date(start).isoformat() if start is not None else None
        hi = self._as_date(end).isoformat() if end is not None else None
        day = pl.col(self.time_col).cast(pl.String).str.slice(0, 10)
        expr = pl.lit(True)
        if lo is not None:
            expr = expr & (day >= lo)
        if hi is not None:
            expr = expr & (day <= hi)
        return expr

    @staticmethod
    def _as_date(value: str | date | datetime) -> date:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return pd.Timestamp(value).date()

    def compact(self) -> dict:
        """Rewrite the dataset with one file per partition and dedupe rows."""
        files = self._files()
        before = len(files)
        if not files:
            return {"files_before": 0, "files_after": 0, "rows": 0}
        target = self._columns()
        df = self._read_all(target)
        if "saved_seq" in df.columns and set(self.key).issubset(df.columns):
            df = df.sort("saved_seq").unique(
                subset=list(self.key), keep="last", maintain_order=True
            )
        self._rewrite(df, target)
        after = self._files()
        manifest = self._load_manifest()
        manifest["n_rows"] = self._count_rows(after)
        manifest["compacted_at"] = datetime.now(timezone.utc).isoformat()
        manifest["columns"] = {k: _dtype_to_str(v) for k, v in target.items()}
        manifest["deduped"] = True
        manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._save_manifest(manifest)
        return {"files_before": before, "files_after": len(after), "rows": df.height}

    def stats(self, *, dedupe: bool = True) -> dict:
        """Small JSON-friendly summary, cheap enough to call on every run.

        ``rows`` is the deduplicated (logical) row count; ``physical_rows`` is
        what is actually stored on disk before newest-wins replacement.
        """
        files = self._files()
        manifest = self._load_manifest()
        physical = self._count_rows(files)
        logical = physical
        if dedupe and files and set(self.key).issubset(self._columns(manifest)):
            lf = pl.scan_parquet(
                os.path.join(self.root, "**", "*.parquet"),
                hive_partitioning=True,
                missing_columns="insert",
                extra_columns="ignore",
            )
            if set(self.key).issubset(lf.collect_schema()):
                logical = int(
                    lf.select(list(self.key)).unique().select(pl.len()).collect().item()
                )
        partitions = sorted(
            {
                os.path.relpath(os.path.dirname(p), self.root).replace("\\", "/")
                for p in files
            }
        )
        return {
            "root": self.root,
            "time_col": self.time_col,
            "key": list(self.key),
            "files": len(files),
            "rows": int(logical),
            "physical_rows": int(physical),
            "partitions": partitions,
            "size_mb": round(
                sum(os.path.getsize(p) for p in files) / 1_000_000, 2
            )
            if files
            else 0.0,
            "next_seq": int(manifest.get("next_seq", 0)),
            "updated_at": manifest.get("updated_at"),
        }


__all__ = ["ScanStore", "ScanStoreError"]
