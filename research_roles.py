"""research_roles.py

第一版多角色研究模块（纯规则、无网络、无副作用）。

角色
----
1. BULL_RESEARCHER  多头研究员：只看支持做多的证据，独立给出多头观点。
2. BEAR_RESEARCHER  空头研究员：只看支持做空的证据，独立给出空头观点。
3. STRATEGY_DIRECTOR 策略主管：比较两份独立观点，给出 LONG / SHORT / NEUTRAL。

设计约束
--------
- 不修改 technical_analysis 的信号阈值，不修改风控阈值。
- 每个角色只读取自己立场相关的指标，避免互相污染。
- 所有函数为纯函数：输入 analysis 字典，输出可 JSON 序列化的字典。
- 决策三值只有 LONG / SHORT / NEUTRAL，并且保留原始 technical 信号用于对照。
"""

# 观点强度分档（研究员内部使用，不影响 technical_analysis 的 4/5 规则）
STRONG = 6
BULL_LEVEL = 4
WEAK = 2

# 成交量状态标签（只做标注，不改变信号条件）
LOW_VOLUME_RATIO = 0.8
HIGH_VOLUME_RATIO = 1.5


def safe_get(analysis, key, default=None):
    if not isinstance(analysis, dict):
        return default
    return analysis.get(key, default)


def classify_volume(volume_ratio):
    """把成交量比翻译成状态标签，不改动任何交易条件。"""
    if volume_ratio is None:
        return "UNKNOWN_VOLUME"
    try:
        ratio = float(volume_ratio)
    except (TypeError, ValueError):
        return "UNKNOWN_VOLUME"
    if ratio < LOW_VOLUME_RATIO:
        return "LOW_VOLUME"
    if ratio >= HIGH_VOLUME_RATIO:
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


def bull_research(analysis):
    """多头研究员：只从多头角度评估，不参考空头结论。"""
    symbol = safe_get(analysis, "symbol")
    price = safe_get(analysis, "price")
    ema20 = safe_get(analysis, "ema20")
    ema50 = safe_get(analysis, "ema50")
    rsi = safe_get(analysis, "rsi")
    macd = safe_get(analysis, "macd")
    macd_signal = safe_get(analysis, "macd_signal")
    histogram = safe_get(analysis, "macd_histogram")
    volume_ratio = safe_get(analysis, "volume_ratio")

    evidence = []
    cautions = []
    score = 0

    if price is not None and ema20 is not None and ema50 is not None:
        if price > ema20 > ema50:
            score += 2
            evidence.append("价格在 EMA20 之上，且 EMA20 高于 EMA50，多头趋势成立")
        elif price > ema20:
            score += 1
            evidence.append("价格在 EMA20 之上，但 EMA20 尚未高于 EMA50")
        else:
            cautions.append("价格未站上 EMA20，多头趋势不成立")

    if histogram is not None:
        if histogram > 0:
            score += 2
            evidence.append("MACD 柱为正，动能偏多")
        else:
            cautions.append("MACD 柱为负，动能未转多")

    if macd is not None and macd_signal is not None and histogram is None:
        if macd > macd_signal:
            score += 2
            evidence.append("MACD 快线高于信号线")

    if rsi is not None:
        if 50 <= rsi <= 68:
            score += 1
            evidence.append(f"RSI {rsi} 处于多头动能区间 50-68")
        elif rsi > 68:
            score += 1
            cautions.append(f"RSI {rsi} 已偏高，追多存在回撤风险")
        elif rsi < 40:
            cautions.append(f"RSI {rsi} 偏弱，多头缺乏动能")

    if volume_ratio is not None:
        if volume_ratio >= 1.0:
            score += 2
            evidence.append(f"成交量比 {volume_ratio} 达到均量，多头有量能确认")
        else:
            cautions.append(f"成交量比 {volume_ratio} 低于均量，多头量能不足")

    return {
        "role": "BULL_RESEARCHER",
        "symbol": symbol,
        "stance": "BULL" if score >= BULL_LEVEL else "NO_BULL",
        "level": _levels(score),
        "score": score,
        "max_score": 8,
        "evidence": evidence,
        "cautions": cautions,
        "volume_state": classify_volume(volume_ratio),
    }


def bear_research(analysis):
    """空头研究员：只从空头角度评估，不参考多头结论。"""
    symbol = safe_get(analysis, "symbol")
    price = safe_get(analysis, "price")
    ema20 = safe_get(analysis, "ema20")
    ema50 = safe_get(analysis, "ema50")
    rsi = safe_get(analysis, "rsi")
    macd = safe_get(analysis, "macd")
    macd_signal = safe_get(analysis, "macd_signal")
    histogram = safe_get(analysis, "macd_histogram")
    volume_ratio = safe_get(analysis, "volume_ratio")

    evidence = []
    cautions = []
    score = 0

    if price is not None and ema20 is not None and ema50 is not None:
        if price < ema20 < ema50:
            score += 2
            evidence.append("价格在 EMA20 之下，且 EMA20 低于 EMA50，空头结构成立")
        elif price < ema20:
            score += 1
            evidence.append("价格在 EMA20 之下，但 EMA20 尚未低于 EMA50")
        else:
            cautions.append("价格仍在 EMA20 之上，空头结构不成立")

    if histogram is not None:
        if histogram < 0:
            score += 2
            evidence.append("MACD 柱为负，空头动能占优")
        else:
            cautions.append("MACD 柱为正，空头动能不足")

    if macd is not None and macd_signal is not None and histogram is None:
        if macd < macd_signal:
            score += 2
            evidence.append("MACD 快线低于信号线")

    if rsi is not None:
        if 32 <= rsi <= 50:
            score += 1
            evidence.append(f"RSI {rsi} 处于空头动能区间 32-50")
        elif rsi < 32:
            score += 1
            cautions.append(f"RSI {rsi} 已偏低，做空面临反弹风险")
        elif rsi > 60:
            cautions.append(f"RSI {rsi} 偏强，做空胜率下降")

    if volume_ratio is not None:
        if volume_ratio >= 1.0:
            score += 2
            evidence.append(f"成交量比 {volume_ratio} 达到均量，下跌有量能配合")
        else:
            cautions.append(f"成交量比 {volume_ratio} 低于均量，下跌量能不足")

    return {
        "role": "BEAR_RESEARCHER",
        "symbol": symbol,
        "stance": "BEAR" if score >= BULL_LEVEL else "NO_BEAR",
        "level": _levels(score),
        "score": score,
        "max_score": 8,
        "evidence": evidence,
        "cautions": cautions,
        "volume_state": classify_volume(volume_ratio),
    }


def strategy_director(bull, bear, analysis=None):
    """策略主管：比较多空两份独立观点，给出 LONG / SHORT / NEUTRAL。

    规则
    - 领先方必须达到 BULL_LEVEL（4 分）以上，且领先优势不少于 2 分。
    - 双方差距不足 2 分视为分歧过大，输出 NEUTRAL。
    - 原始 technical 信号只用于对照记录，不直接决定裁决。
    """
    symbol = safe_get(bull, "symbol") or safe_get(bear, "symbol")
    bull_score = safe_get(bull, "score", 0)
    bear_score = safe_get(bear, "score", 0)
    technical_signal = safe_get(analysis, "signal") if analysis else None

    margin = bull_score - bear_score

    if bull_score >= BULL_LEVEL and margin >= 2:
        decision = "LONG"
        rationale = f"多头 {bull_score} 分对空头 {bear_score} 分，多头领先 {margin} 分"
    elif bear_score >= BULL_LEVEL and -margin >= 2:
        decision = "SHORT"
        rationale = f"空头 {bear_score} 分对多头 {bull_score} 分，空头领先 {-margin} 分"
    else:
        decision = "NEUTRAL"
        if bull_score >= BULL_LEVEL and bear_score >= BULL_LEVEL:
            rationale = f"多空双方分歧过大（{bull_score} 对 {bear_score}），暂不交易"
        else:
            rationale = f"多空证据均不足（{bull_score} 对 {bear_score}），保持观望"

    conflict = False
    if decision == "LONG" and technical_signal == "WATCH_SHORT":
        conflict = True
    if decision == "SHORT" and technical_signal == "WATCH_LONG":
        conflict = True

    return {
        "role": "STRATEGY_DIRECTOR",
        "symbol": symbol,
        "decision": decision,
        "buy_votes": bull_score,
        "sell_votes": bear_score,
        "margin": margin,
        "technical_signal": technical_signal,
        "conflict_with_technical": conflict,
        "rationale": rationale,
    }


def research_all(analysis):
    """一次性产出三个角色的意见，供 trading_team 写入报告。"""
    bull = bull_research(analysis)
    bear = bear_research(analysis)
    director = strategy_director(bull, bear, analysis)
    return {
        "bull_view": bull,
        "bear_view": bear,
        "director_view": director,
    }


if __name__ == "__main__":
    sample = {
        "symbol": "BTCUSD",
        "price": 59738.7,
        "rsi": 36.52,
        "macd": -40.07,
        "macd_signal": -9.93,
        "macd_histogram": -30.14,
        "ema20": 59887.75,
        "ema50": 60057.88,
        "volume_ratio": 8.5542,
        "signal": "WATCH_SHORT",
    }
    import json

    print(json.dumps(research_all(sample), indent=2, ensure_ascii=False))
