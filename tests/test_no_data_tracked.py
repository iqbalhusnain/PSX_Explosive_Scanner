"""Guard: fail if data-looking files ever get committed."""
from __future__ import annotations

import pathlib
import subprocess

import pytest

DATA_SUFFIXES = {
    ".parquet",
    ".tsv",
    ".xlsx",
    ".xls",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".pkl",
    ".joblib",
    ".npy",
    ".npz",
}

# `results/` holds deliberately published backtest artefacts (trade logs and
# summaries). Raw market data must still never be committed, so CSV/JSON under
# results/ is allowed while data/, *.parquet, databases and binaries stay banned.
PUBLISHED_PREFIXES = ("results/",)


def _is_published(path: str) -> bool:
    normalised = path.replace("\\", "/")
    return any(normalised.startswith(p) for p in PUBLISHED_PREFIXES)


def _tracked_files() -> list[str]:
    try:
        out = subprocess.run(
            ["git", "ls-files"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except Exception:
        pytest.skip("not a git checkout")
    return [line for line in out.splitlines() if line.strip()]


def test_no_data_files_are_tracked():
    tracked = _tracked_files()
    bad = [
        p
        for p in tracked
        if not _is_published(p)
        and (
            pathlib.Path(p).suffix.lower() in DATA_SUFFIXES
            or p.replace("\\", "/").startswith("data/")
        )
    ]
    assert not bad, f"data files must not be tracked by git: {bad[:20]}"


def test_published_results_do_not_include_raw_bars():
    """Even inside results/, binary market-data formats stay banned."""
    tracked = _tracked_files()
    banned = {".parquet", ".db", ".sqlite", ".sqlite3", ".pkl", ".joblib", ".npy", ".npz"}
    bad = [p for p in tracked if _is_published(p) and pathlib.Path(p).suffix.lower() in banned]
    assert not bad, f"binary data files must not be published: {bad[:20]}"


def test_env_is_gitignored():
    tracked = _tracked_files()
    assert ".env" not in tracked
