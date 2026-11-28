import json
import math
from datetime import datetime, timezone
from market_data import get_all_market_data
from technical_analysis import analyze
from risk_manager import RiskManager
from research_roles import research_all
from paper_trader import (
    initialize,
    open_position,
    close_position,
    monitor_positions,
    get_account_summary,
)
MODE = "PAPER_ONLY"
SYMBOLS = ["BTCUSD", "ETHUSD", "ZECUSD"]
INITIAL_BALANCE = 100.0
LEVERAGE = 2
MAX_LEVERAGE = 3
RISK_PER_TRADE = 0.01
MAX_OPEN_POSITIONS = 2
STOP_LOSS_RATE = 0.02
TAKE_PROFIT_RATE = 0.03
REPORT_FILE = "trading_report.json"
EXECUTION_BLOCKERS = {
    "MAX_OPEN_POSITIONS",
    "RISK_REVIEW",
    "POSITION_SIZE",
    "POSITION_EXISTS",
    "NONE",
}
def safe_number(value):
    try:
        number = float(value)
        return math.isfinite(number)
    except (TypeError, ValueError):
        return False
def evaluate_confirmation(
    signal,
    bull_view,
    bear_view,
    director_view
):
    """
    四道研究确认闸门。
    1. 技术信号必须是 WATCH_LONG / WATCH_SHORT
    2. 对应研究员必须达标
    3. 主管方向必须与技术方向一致
    4. conflict_with_technical 必须严格为 False
    主管没有单方面放行权。
    """
    direction_map = {
        "WATCH_LONG": "LONG",
        "WATCH_SHORT": "SHORT",
    }
    direction = direction_map.get(signal)
    if direction is None:
        return {
            "research_approved": False,
            "blocked_reason": "No confirmed technical signal",
            "researcher_confirmed": False,
            "director_confirmed": False,
            "no_conflict": False,
            "technical_direction": None,
            "director_direction": director_view.get("decision"),
        }
    if direction == "LONG":
        researcher_confirmed = (
            bull_view.get("stance") == "BULL"
        )
    else:
        researcher_confirmed = (
            bear_view.get("stance") == "BEAR"
        )
    director_confirmed = (
        director_view.get("decision") == direction
    )
    no_conflict = (
        director_view.get("conflict_with_technical") is False
    )
    if not researcher_confirmed:
        blocked_reason = "Research not confirmed"
    elif not director_confirmed:
        blocked_reason = "Strategy director rejected"
    elif not no_conflict:
        blocked_reason = "Technical conflict detected"
    else:
        blocked_reason = None
    approved = (
        researcher_confirmed
        and director_confirmed
        and no_conflict
    )
    return {
        "research_approved": approved,
        "blocked_reason": blocked_reason,
        "researcher_confirmed": researcher_confirmed,
        "director_confirmed": director_confirmed,
        "no_conflict": no_conflict,
        "technical_direction": direction,
        "director_direction": director_view.get("decision"),
    }
def calculate_position_size(balance, entry, stop_loss):
    risk_amount = balance * RISK_PER_TRADE
    risk_per_unit = abs(entry - stop_loss)
    if risk_per_unit <= 0:
        return 0
    quantity_by_risk = risk_amount / risk_per_unit
    quantity_by_margin = (
        balance * 0.25 * LEVERAGE / entry
    )
    quantity = min(
        quantity_by_risk,
        quantity_by_margin
    )
    if not safe_number(quantity) or quantity <= 0:
        return 0
    return quantity
def add_analysis_indicators(result, analysis):
    fields = [
        "ema20",
        "ema50",
        "macd_signal",
        "macd_histogram",
        "volume_ratio",
        "long_score",
        "short_score",
        "long_conditions",
        "short_conditions",
    ]
    for field in fields:
        result[field] = analysis.get(field)
def build_trade_scenarios(entry):
    return {
        "long_scenario": {
            "entry": entry,
            "stop_loss": entry * (1 - STOP_LOSS_RATE),
            "take_profit": entry * (1 + TAKE_PROFIT_RATE),
        },
        "short_scenario": {
            "entry": entry,
            "stop_loss": entry * (1 + STOP_LOSS_RATE),
            "take_profit": entry * (1 - TAKE_PROFIT_RATE),
        }
    }
def set_execution_blocker(result, blocker, reason):
    if blocker not in EXECUTION_BLOCKERS:
        raise ValueError(
            f"Invalid execution blocker: {blocker}"
        )
    result["execution_blocked_by"] = blocker
    result["reason"] = reason
def run_trading_team():
    print("================================")
    print("       AI TRADING TEAM")
    print("================================")
    if MODE != "PAPER_ONLY":
        raise RuntimeError("Real trading is disabled")
    initialize()
    risk_manager = RiskManager()
    # 1. 获取市场行情
    market_data = get_all_market_data()
    market_map = {
        item["symbol"]: item
        for item in market_data
    }
    prices = {}
    for symbol in SYMBOLS:
        market = market_map.get(symbol)
        if not market or "error" in market:
            continue
        if market.get("quote_currency") != "USD":
            continue
        price = market.get("price")
        if safe_number(price) and float(price) > 0:
            prices[symbol] = float(price)
    # 2. 监控已有持仓
    close_results = monitor_positions(prices)
    for item in close_results:
        print("持仓监控结果:", item)
    # 3. 获取账户
    account = get_account_summary()
    reports = []
    # 4. 分析每个标的
    for symbol in SYMBOLS:
        print(f"\n分析资产: {symbol}")
        result = None
        try:
            market = market_map.get(symbol)
            if not market:
                raise ValueError("Market data missing")
            if "error" in market:
                raise RuntimeError(market["error"])
            if market.get("quote_currency") != "USD":
                raise ValueError("Quote currency mismatch")
            entry = float(market["price"])
            if not safe_number(entry) or entry <= 0:
                raise ValueError("Invalid market price")
            # 5. 技术分析
            analysis = analyze(symbol)
            signal = analysis.get("signal", "NEUTRAL")
            result = {
                "symbol": symbol,
                "price": entry,
                "quote_currency": "USD",
                "change_24h": market["change_24h"],
                "rsi": analysis.get("rsi"),
                "macd": analysis.get("macd"),
                "signal": signal,
                "status": "ANALYZED",
                "trade_action": "NO_TRADE",
                "reason": None,
                "side": None,
                "stop_loss": None,
                "take_profit": None,
                "risk_review": None,
                "execution": None,
                # 研究放行与实际执行分开记录
                "research_approved": False,
                "approved": False,
                "execution_blocked_by": "NONE",
            }
            add_analysis_indicators(result, analysis)
            result.update(build_trade_scenarios(entry))
            # 6. 多空研究员与主管
            research = research_all(analysis)
            bull_view = research["bull_view"]
            bear_view = research["bear_view"]
            director_view = research["director_view"]
            result["bull_view"] = bull_view
            result["bear_view"] = bear_view
            result["director_view"] = director_view
            # 7. 调用统一四道闸门函数
            confirmation = evaluate_confirmation(
                signal=signal,
                bull_view=bull_view,
                bear_view=bear_view,
                director_view=director_view,
            )
            result["strategy_confirmation"] = confirmation
            result["research_approved"] = (
                confirmation["research_approved"]
            )
            # 兼容旧版报告字段
            result["approved"] = (
                result["research_approved"]
            )
            # 8. 研究闸门未通过，不进入执行流程
            if not result["research_approved"]:
                result["reason"] = confirmation["blocked_reason"]
                reports.append(result)
                print(json.dumps(
                    result,
                    indent=2,
                    ensure_ascii=False
                ))
                continue
            # 9. 研究通过，确定方向
            side = confirmation["technical_direction"]
            result["side"] = side
            # 10. 计算止损和止盈
            if side == "LONG":
                stop_loss = entry * (1 - STOP_LOSS_RATE)
                take_profit = entry * (1 + TAKE_PROFIT_RATE)
            else:
                stop_loss = entry * (1 + STOP_LOSS_RATE)
                take_profit = entry * (1 - TAKE_PROFIT_RATE)
            result["stop_loss"] = stop_loss
            result["take_profit"] = take_profit
            # 11. 持仓上限
            account = get_account_summary()
            if account["open_positions"] >= MAX_OPEN_POSITIONS:
                set_execution_blocker(
                    result,
                    "MAX_OPEN_POSITIONS",
                    "Maximum open positions reached"
                )
                reports.append(result)
                print(json.dumps(
                    result,
                    indent=2,
                    ensure_ascii=False
                ))
                continue
            balance = account["available_balance"]
            # 12. 仓位计算
            quantity = calculate_position_size(
                balance,
                entry,
                stop_loss
            )
            if quantity <= 0:
                set_execution_blocker(
                    result,
                    "POSITION_SIZE",
                    "Position size invalid"
                )
                reports.append(result)
                continue
            # 13. 风险审核
            risk_review = risk_manager.evaluate(
                symbol=symbol,
                side=side,
                balance=balance,
                entry=entry,
                stop_loss=stop_loss,
                take_profit=take_profit,
                leverage=LEVERAGE
            )
            result["risk_review"] = risk_review
            if (
                not isinstance(risk_review, dict)
                or risk_review.get("approved") is not True
            ):
                set_execution_blocker(
                    result,
                    "RISK_REVIEW",
                    "Risk review not approved"
                )
                reports.append(result)
                continue
            # 14. 模拟开仓
            try:
                execution = open_position(
                    symbol=symbol,
                    side=side,
                    entry=entry,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    quantity=quantity,
                    leverage=LEVERAGE
                )
                result["trade_action"] = "PAPER_OPEN"
                result["status"] = "OPENED"
                result["execution"] = execution
                result["reason"] = None
                result["execution_blocked_by"] = "NONE"
            except ValueError as error:
                if str(error) == "Position already exists":
                    result["status"] = "NO_TRADE"
                    result["trade_action"] = "NO_TRADE"
                    set_execution_blocker(
                        result,
                        "POSITION_EXISTS",
                        "Position already exists"
                    )
                else:
                    raise
            reports.append(result)
            print(json.dumps(
                result,
                indent=2,
                ensure_ascii=False
            ))
        except Exception as error:
            if result is not None:
                result["status"] = "ERROR"
                result["trade_action"] = "NO_TRADE"
                result["reason"] = str(error)
                reports.append(result)
            else:
                reports.append({
                    "symbol": symbol,
                    "status": "ERROR",
                    "trade_action": "NO_TRADE",
                    "reason": str(error),
                    "research_approved": False,
                    "approved": False,
                    "execution_blocked_by": "NONE",
                })
            print(f"{symbol} 处理失败: {error}")
    # 15. 最终账户统计
    final_account = get_account_summary()
    final_report = {
        "team": "AI Trading Team",
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "mode": MODE,
        "account_currency": "USD",
        "paper_balance": INITIAL_BALANCE,
        "account": final_account,
        "closed_positions": close_results,
        "reports": reports
    }
    with open(
        REPORT_FILE,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            final_report,
            file,
            indent=2,
            ensure_ascii=False
        )
    print("\n================================")
    print("AI TRADING TEAM FINISHED")
    print("交易模式: PAPER_ONLY")
    print("模拟账户:", final_account)
    print("报告文件:", REPORT_FILE)
    print("================================")
if __name__ == "__main__":
    run_trading_team()
