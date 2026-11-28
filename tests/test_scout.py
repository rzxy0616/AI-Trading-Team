from datetime import timedelta

from ai_trading_team.agents.scout import MarketScanner
from ai_trading_team.config import load_config
from ai_trading_team.models import Bar, Quote, SetupStatus

from conftest import NOW, make_bars, make_quote


def test_blocks_stale_quote():
    scanner = MarketScanner()
    report = scanner.scan(["NVDA"], {"NVDA": make_quote(age_s=300)}, {"NVDA": {"1m": make_bars()}}, now=NOW)
    row = report.payload["setups"][0]
    assert row["status"] == SetupStatus.BLOCKED.value
    assert "stale_market_data" in row["reasons"]


def test_blocks_missing_quote_and_symbol_is_reported_not_invented():
    scanner = MarketScanner()
    report = scanner.scan(["NVDA", "TSLA"], {"NVDA": make_quote()}, {"NVDA": {"1m": make_bars()}}, now=NOW)
    rows = {r["symbol"]: r for r in report.payload["setups"]}
    assert rows["TSLA"]["status"] == SetupStatus.BLOCKED.value
    assert rows["TSLA"]["observed_price"] is None


def test_blocks_on_insufficient_candles():
    scanner = MarketScanner()
    report = scanner.scan(["NVDA"], {"NVDA": make_quote()}, {"NVDA": {"1m": make_bars(n=5)}}, now=NOW)
    row = report.payload["setups"][0]
    assert row["status"] == SetupStatus.BLOCKED.value
    assert "insufficient_candles" in row["reasons"]


def test_breakout_is_candidate_with_source_and_timestamp():
    bars_1m = make_bars(n=30, start=100.0, step=0.2)
    # force a clear breakout on the last closed candle
    last = bars_1m[-1]
    bars_1m[-1] = Bar("NVDA", "1m", last.open, last.high + 5, last.low, last.close + 5, last.volume, last.timestamp)
    scanner = MarketScanner()
    report = scanner.scan(["NVDA"], {"NVDA": make_quote()}, {"NVDA": {"1m": bars_1m}}, now=NOW)
    row = report.payload["setups"][0]
    assert row["status"] == SetupStatus.CANDIDATE.value
    assert row["strategy"] == "breakout"
    assert row["source"] == "test-feed"
    assert row["timestamp"]


def test_scanner_never_returns_order_instructions():
    scanner = MarketScanner()
    report = scanner.scan(["NVDA"], {"NVDA": make_quote()}, {"NVDA": {"1m": make_bars()}}, now=NOW)
    text = repr(report.payload).lower()
    for word in ("submit", "execute", "order_id"):
        assert word not in text
