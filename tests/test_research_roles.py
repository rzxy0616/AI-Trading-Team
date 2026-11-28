from research_roles import (
    bull_research,
    bear_research,
    research_all,
)
from trading_team import evaluate_confirmation
def bullish_analysis():
    return {
        "symbol": "BTCUSD",
        "price": 110,
        "ema20": 105,
        "ema50": 100,
        "macd": 3,
        "macd_signal": 2,
        "macd_histogram": 1,
        "rsi": 55,
        "volume_ratio": 2.0,
        "signal": "WATCH_LONG",
    }
def bearish_analysis():
    return {
        "symbol": "BTCUSD",
        "price": 90,
        "ema20": 95,
        "ema50": 100,
        "macd": -3,
        "macd_signal": -2,
        "macd_histogram": -1,
        "rsi": 42,
        "volume_ratio": 2.0,
        "signal": "WATCH_SHORT",
    }
def confirmation_views(
    bull="BULL",
    bear="BEAR",
    decision="LONG",
    conflict=False,
):
    return (
        {"stance": bull},
        {"stance": bear},
        {
            "decision": decision,
            "conflict_with_technical": conflict,
        },
    )
def test_bull_research_independently_confirms_long():
    result = bull_research(bullish_analysis())
    assert result["stance"] == "BULL"
    assert result["score"] >= 4
    assert result["data_complete"] is True
    assert result["missing_fields"] == []
def test_bear_research_independently_confirms_short():
    result = bear_research(bearish_analysis())
    assert result["stance"] == "BEAR"
    assert result["score"] >= 4
    assert result["data_complete"] is True
    assert result["missing_fields"] == []
def test_director_decides_long():
    result = research_all(bullish_analysis())
    assert result["director_view"]["decision"] == "LONG"
    assert (
        result["director_view"]["conflict_with_technical"]
        is False
    )
def test_director_detects_conflict_with_technical():
    analysis = bullish_analysis()
    analysis["signal"] = "WATCH_SHORT"
    result = research_all(analysis)
    assert result["director_view"]["decision"] == "LONG"
    assert (
        result["director_view"]["conflict_with_technical"]
        is True
    )
def test_neutral_signal_cannot_be_released_by_director():
    bull, bear, director = confirmation_views(
        bull="BULL",
        bear="BEAR",
        decision="LONG",
        conflict=False,
    )
    result = evaluate_confirmation(
        "NEUTRAL",
        bull,
        bear,
        director,
    )
    assert result["research_approved"] is False
    assert result["blocked_reason"] == "No confirmed technical signal"
def test_researcher_not_confirmed_blocks_trade():
    bull, bear, director = confirmation_views(
        bull="NO_BULL",
        bear="BEAR",
        decision="LONG",
        conflict=False,
    )
    result = evaluate_confirmation(
        "WATCH_LONG",
        bull,
        bear,
        director,
    )
    assert result["research_approved"] is False
    assert result["researcher_confirmed"] is False
    assert result["blocked_reason"] == "Research not confirmed"
def test_director_rejection_blocks_trade():
    bull, bear, director = confirmation_views(
        bull="BULL",
        bear="BEAR",
        decision="NEUTRAL",
        conflict=False,
    )
    result = evaluate_confirmation(
        "WATCH_LONG",
        bull,
        bear,
        director,
    )
    assert result["research_approved"] is False
    assert result["director_confirmed"] is False
    assert result["blocked_reason"] == "Strategy director rejected"
def test_technical_conflict_blocks_trade():
    bull, bear, director = confirmation_views(
        bull="BULL",
        bear="BEAR",
        decision="LONG",
        conflict=True,
    )
    result = evaluate_confirmation(
        "WATCH_LONG",
        bull,
        bear,
        director,
    )
    assert result["research_approved"] is False
    assert result["no_conflict"] is False
    assert result["blocked_reason"] == "Technical conflict detected"
def test_all_four_confirmation_gates_pass():
    bull, bear, director = confirmation_views(
        bull="BULL",
        bear="BEAR",
        decision="LONG",
        conflict=False,
    )
    result = evaluate_confirmation(
        "WATCH_LONG",
        bull,
        bear,
        director,
    )
    assert result["research_approved"] is True
    assert result["researcher_confirmed"] is True
    assert result["director_confirmed"] is True
    assert result["no_conflict"] is True
    assert result["blocked_reason"] is None
def test_missing_fields_are_reported():
    analysis = {
        "symbol": "BTCUSD",
        "price": 100,
        "rsi": 45,
        "signal": "NEUTRAL",
    }
    result = research_all(analysis)
    expected_missing = {
        "ema20",
        "ema50",
        "volume_ratio",
        "macd_histogram",
    }
    assert result["bull_view"]["data_complete"] is False
    assert result["bear_view"]["data_complete"] is False
    assert set(result["bull_view"]["missing_fields"]) == expected_missing
    assert set(result["bear_view"]["missing_fields"]) == expected_missing
def test_missing_macd_signal_still_reports_missing_histogram():
    analysis = {
        "symbol": "BTCUSD",
        "price": 100,
        "ema20": 105,
        "ema50": 110,
        "macd": -2,
        "rsi": 45,
        "volume_ratio": 1.2,
        "signal": "NEUTRAL",
    }
    result = research_all(analysis)
    assert result["bull_view"]["data_complete"] is False
    assert result["bear_view"]["data_complete"] is False
    assert "macd_histogram" in result["bull_view"]["missing_fields"]
    assert "macd_histogram" in result["bear_view"]["missing_fields"]
