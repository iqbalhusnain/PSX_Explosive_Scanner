from __future__ import annotations

from explosive_scanner.cli import main
from explosive_scanner.store import ScanStore


def test_cli_demo_save_writes_history(tmp_path):
    history = tmp_path / "history"
    main(
        [
            "--demo",
            "--top",
            "5",
            "--save",
            "--history-dir",
            str(history),
        ]
    )

    store = ScanStore(str(history))
    stats = store.stats()
    assert stats["rows"] >= 1
    loaded = store.load()
    assert loaded.height == stats["rows"]


def test_cli_store_stats_does_not_scan(tmp_path, capsys):
    history = tmp_path / "history"
    main(["--store-stats", "--history-dir", str(history)])
    out = capsys.readouterr().out
    assert '"rows": 0' in out
