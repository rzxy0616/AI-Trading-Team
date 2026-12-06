from polymarket.paper_team import Market
from polymarket.analysis_team import analyze_markets


def sample_market(price=0.55, liquidity=5000, volume=10000):
    return Market("m1", "Example event?", "Yes", "t1", price, volume, liquidity)


def test_analysis_reports_market_implied_probability_not_fair_value():
    result = analyze_markets([sample_market()], {"t1": [0.50, 0.52]})[0]
    assert result["market_implied_probability"] == 0.55
    assert "fair_value" not in result
    assert result["execution"] == "DISABLED"


def test_risk_manager_never_authorizes_orders():
    result = analyze_markets([sample_market()], {"t1": [0.50, 0.52]})[0]
    assert result["agents"]["risk_manager"]["order_authorized"] is False


def test_insufficient_history_is_watch_only():
    result = analyze_markets([sample_market()], {})[0]
    assert result["decision"] == "WATCH_ONLY"
    assert result["agents"]["price_momentum"]["state"] == "INSUFFICIENT_HISTORY"


def test_extreme_probability_is_flagged():
    result = analyze_markets([sample_market(price=0.03)], {"t1": [0.04, 0.035]})[0]
    assert result["agents"]["uncertainty"] == "EXTREME_PRICE_REQUIRES_EXTRA_REVIEW"
    assert result["decision"] == "WATCH_ONLY"


def test_low_liquidity_is_rejected_for_research():
    result = analyze_markets([sample_market(liquidity=100)], {"t1": [0.50, 0.52]})[0]
    assert result["agents"]["liquidity"]["state"] == "LOW"
    assert result["decision"] == "WATCH_ONLY"
