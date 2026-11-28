STRONG = 6
BULL_LEVEL = 4
WEAK = 2
LOW_VOLUME_RATIO = 0.8
HIGH_VOLUME_RATIO = 1.5
def safe_get(analysis, key, default=None):
    if not isinstance(analysis, dict):
        return default
    return analysis.get(key, default)
def _to_number(value):
    try:
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            return None
        return number
    except (TypeError, ValueError):
        return None
def classify_volume(volume_ratio):
    value = _to_number(volume_ratio)
    if value is None:
        return "UNKNOWN_VOLUME"
    if value < LOW_VOLUME_RATIO:
        return "LOW_VOLUME"
    if value >= HIGH_VOLUME_RATIO:
        return "HIGH_VOLUME"
    return "NORMAL_VOLUME"
def _levels(score):
    if score >= STRONG:
        return "STRONG"
    if score >= BULL_LEVEL:
        return "MODERATE"
    if score >= WEAK:
        return "WEAK"
    return "NONE"
def _data_completeness(analysis):
    """
    检查研究评分所需字段是否完整。
    MACD histogram 缺失时，如果 macd 和 signal
    都存在，仍可使用原来的备用判断方式。
    """
    required = [
        "price",
        "ema20",
        "ema50",
        "rsi",
        "volume_ratio",
    ]
    missing = []
    for field in required:
        if _to_number(safe_get(analysis, field)) is None:
            missing.append(field)
    histogram = _to_number(
        safe_get(analysis, "macd_histogram")
    )
    macd = _to_number(safe_get(analysis, "macd"))
    signal = _to_number(safe_get(analysis, "macd_signal"))
    if histogram is None and (macd is None or signal is None):
        missing.append("macd_histogram")
    return {
        "data_complete": len(missing) == 0,
        "missing_fields": missing,
    }
def _levels_and_volume(analysis):
    volume_ratio = _to_number(
        safe_get(analysis, "volume_ratio")
    )
    return classify_volume(volume_ratio)
def bull_research(analysis):
    score = 0
    evidence = []
    cautions = []
    price = _to_number(safe_get(analysis, "price"))
    ema20 = _to_number(safe_get(analysis, "ema20"))
    ema50 = _to_number(safe_get(analysis, "ema50"))
    histogram = _to_number(
        safe_get(analysis, "macd_histogram")
    )
    macd = _to_number(safe_get(analysis, "macd"))
    signal = _to_number(safe_get(analysis, "macd_signal"))
    rsi = _to_number(safe_get(analysis, "rsi"))
    volume_ratio = _to_number(
        safe_get(analysis, "volume_ratio")
    )
    # 趋势判断：保持原评分规则
    if price is not None and ema20 is not None and ema50 is not None:
        if price > ema20 > ema50:
            score += 2
            evidence.append("Price above EMA20 and EMA50")
        elif price > ema20:
            score += 1
            evidence.append("Price above EMA20")
        else:
            cautions.append("Bullish trend not confirmed")
    else:
        cautions.append("Trend data unavailable")
    # MACD 判断：保持原评分规则
    if histogram is not None:
        if histogram > 0:
            score += 2
            evidence.append("MACD histogram positive")
        else:
            cautions.append("MACD histogram not positive")
    elif macd is not None and signal is not None:
        if macd > signal:
            score += 2
            evidence.append("MACD above signal")
        else:
            cautions.append("MACD not above signal")
    else:
        cautions.append("MACD data unavailable")
    # RSI 判断：保持原评分规则
    if rsi is not None:
        if 50 <= rsi <= 68:
            score += 1
            evidence.append("RSI bullish range")
        elif rsi > 68:
            score += 1
            evidence.append("RSI strong but elevated")
            cautions.append("RSI elevated")
        elif rsi < 40:
            cautions.append("RSI weak")
    else:
        cautions.append("RSI data unavailable")
    # 成交量判断：保持原评分规则
    if volume_ratio is not None:
        if volume_ratio >= 1.0:
            score += 2
            evidence.append("Volume supports movement")
        else:
            cautions.append("Volume below average")
    else:
        cautions.append("Volume data unavailable")
    completeness = _data_completeness(analysis)
    return {
        "role": "BULL_RESEARCHER",
        "stance": "BULL" if score >= BULL_LEVEL else "NO_BULL",
        "level": _levels(score),
        "score": score,
        "max_score": 8,
        "evidence": evidence,
        "cautions": cautions,
        "volume_state": _levels_and_volume(analysis),
        "data_complete": completeness["data_complete"],
        "missing_fields": completeness["missing_fields"],
    }
def bear_research(analysis):
    score = 0
    evidence = []
    cautions = []
    price = _to_number(safe_get(analysis, "price"))
    ema20 = _to_number(safe_get(analysis, "ema20"))
    ema50 = _to_number(safe_get(analysis, "ema50"))
    histogram = _to_number(
        safe_get(analysis, "macd_histogram")
    )
    macd = _to_number(safe_get(analysis, "macd"))
    signal = _to_number(safe_get(analysis, "macd_signal"))
    rsi = _to_number(safe_get(analysis, "rsi"))
    volume_ratio = _to_number(
        safe_get(analysis, "volume_ratio")
    )
    # 趋势判断：保持原评分规则
    if price is not None and ema20 is not None and ema50 is not None:
        if price < ema20 < ema50:
            score += 2
            evidence.append("Price below EMA20 and EMA50")
        elif price < ema20:
            score += 1
            evidence.append("Price below EMA20")
        else:
            cautions.append("Bearish trend not confirmed")
    else:
        cautions.append("Trend data unavailable")
    # MACD 判断：保持原评分规则
    if histogram is not None:
        if histogram < 0:
            score += 2
            evidence.append("MACD histogram negative")
        else:
            cautions.append("MACD histogram not negative")
    elif macd is not None and signal is not None:
        if macd < signal:
            score += 2
            evidence.append("MACD below signal")
        else:
            cautions.append("MACD not below signal")
    else:
        cautions.append("MACD data unavailable")
    # RSI 判断：保持原评分规则
    if rsi is not None:
        if 32 <= rsi <= 50:
            score += 1
            evidence.append("RSI bearish range")
        elif rsi < 32:
            score += 1
            evidence.append("RSI weak but oversold")
            cautions.append("RSI oversold")
        elif rsi > 60:
            cautions.append("RSI strong")
    else:
        cautions.append("RSI data unavailable")
    # 成交量判断：保持原评分规则
    if volume_ratio is not None:
        if volume_ratio >= 1.0:
            score += 2
            evidence.append("Volume supports movement")
        else:
            cautions.append("Volume below average")
    else:
        cautions.append("Volume data unavailable")
    completeness = _data_completeness(analysis)
    return {
        "role": "BEAR_RESEARCHER",
        "stance": "BEAR" if score >= BULL_LEVEL else "NO_BEAR",
        "level": _levels(score),
        "score": score,
        "max_score": 8,
        "evidence": evidence,
        "cautions": cautions,
        "volume_state": _levels_and_volume(analysis),
        "data_complete": completeness["data_complete"],
        "missing_fields": completeness["missing_fields"],
    }
def strategy_director(bull, bear, analysis=None):
    bull_score = bull.get("score", 0)
    bear_score = bear.get("score", 0)
    margin = bull_score - bear_score
    if bull_score >= BULL_LEVEL and margin >= 2:
        decision = "LONG"
    elif bear_score >= BULL_LEVEL and -margin >= 2:
        decision = "SHORT"
    else:
        decision = "NEUTRAL"
    technical_signal = safe_get(
        analysis,
        "signal",
        "NEUTRAL"
    )
    conflict = (
        decision == "LONG" and technical_signal == "WATCH_SHORT"
    ) or (
        decision == "SHORT" and technical_signal == "WATCH_LONG"
    )
    return {
        "role": "STRATEGY_DIRECTOR",
        "symbol": safe_get(analysis, "symbol"),
        "decision": decision,
        "buy_votes": bull_score,
        "sell_votes": bear_score,
        "margin": margin,
        "technical_signal": technical_signal,
        "conflict_with_technical": conflict,
        "rationale": (
            "Bullish research leads"
            if decision == "LONG"
            else "Bearish research leads"
            if decision == "SHORT"
            else "No sufficient directional agreement"
        ),
    }
def research_all(analysis):
    bull_view = bull_research(analysis)
    bear_view = bear_research(analysis)
    director_view = strategy_director(
        bull_view,
        bear_view,
        analysis
    )
    return {
        "bull_view": bull_view,
        "bear_view": bear_view,
        "director_view": director_view,
    }
if __name__ == "__main__":
    sample = {
        "symbol": "BTCUSD",
        "price": 60000,
        "ema20": 60100,
        "ema50": 60500,
        "macd": -10,
        "macd_signal": -5,
        "macd_histogram": -5,
        "rsi": 42,
        "volume_ratio": 2.0,
        "signal": "WATCH_SHORT",
    }
    print(research_all(sample))
