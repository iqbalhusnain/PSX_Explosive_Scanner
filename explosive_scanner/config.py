"""Configuration from environment variables (with an optional local .env)."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _load_dotenv(path: str = ".env") -> None:
    """Minimal .env loader. Real environment variables always win."""
    if not os.path.exists(path):
        return
    try:
        with open(path, encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key:
                    os.environ.setdefault(key, value)
    except OSError:
        pass


@dataclass(frozen=True)
class Settings:
    data_dir: str | None
    output_dir: str
    min_liquidity_value: float
    max_stale_days: int
    workers: int
    history_dir: str | None = None


def load_settings() -> Settings:
    _load_dotenv()
    data_dir = os.environ.get("SCANNER_DATA_DIR", "").strip() or None
    history_dir = os.environ.get("SCANNER_HISTORY_DIR", "").strip() or None
    return Settings(
        data_dir=data_dir,
        output_dir=os.environ.get("SCANNER_OUTPUT_DIR", "explosive_scan_output"),
        min_liquidity_value=float(os.environ.get("SCANNER_MIN_LIQUIDITY_VALUE", "10000000")),
        max_stale_days=int(os.environ.get("SCANNER_MAX_STALE_DAYS", "3")),
        workers=int(os.environ.get("SCANNER_WORKERS", "12")),
        history_dir=history_dir,
    )
