from explosive_scanner.config import Settings
from explosive_scanner.data_provider import SyntheticProvider
from explosive_scanner.scanner import run_scanner


def _settings():
    return Settings(
        data_dir=None,
        output_dir="explosive_scan_output",
        min_liquidity_value=0.0,
        max_stale_days=3,
        workers=4,
    )


def test_demo_scan_returns_ranked_rows():
    result = run_scanner(SyntheticProvider(n_symbols=20), _settings(), top_n=10)
    assert "error" not in result
    assert result["n_scanned"] > 0
    assert 0 < len(result["rows"]) <= 10
    scores = [row["explosive_score"] for row in result["rows"]]
    assert scores == sorted(scores, reverse=True)


def test_scan_respects_top_n():
    result = run_scanner(SyntheticProvider(n_symbols=20), _settings(), top_n=5)
    assert len(result["rows"]) <= 5


def test_symbol_subset():
    provider = SyntheticProvider(n_symbols=10)
    chosen = provider.symbols()[:3]
    result = run_scanner(provider, _settings(), symbols=chosen, top_n=10)
    assert result["n_scanned"] <= 3
