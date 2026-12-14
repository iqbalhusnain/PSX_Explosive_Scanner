"""Guard: fail if data-looking files ever get committed."""
from __future__ import annotations

import pathlib
import subprocess

import pytest

DATA_SUFFIXES = {
    ".parquet",
    ".csv",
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
        if pathlib.Path(p).suffix.lower() in DATA_SUFFIXES
        or p.replace("\\", "/").startswith("data/")
    ]
    assert not bad, f"data files must not be tracked by git: {bad[:20]}"


def test_env_is_gitignored():
    tracked = _tracked_files()
    assert ".env" not in tracked
