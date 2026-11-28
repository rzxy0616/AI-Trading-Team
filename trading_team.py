import json
import math
from datetime import datetime, timezone
from market_data import get_all_market_data
from technical_analysis import analyze
from risk_manager import RiskManager
from paper_trader import (
    initialize,
    open_position,
    close_position,
    monitor_positions,
    get_account_summary,
)
# ==============================
# 系统安全配置
# ==============================
MODE = "PAPER_ONLY"
SYMBOLS = ["BTCUSD", "ETHUSD", "ZECUSD"]
INITIAL_BALANCE = 100.0
LEVERAGE = 2
MAX_LEVERAGE = 3
# 每笔交易最大风险：模拟账户余额的 1%
RISK_PER_TRADE = 0.01
# 最大同时持仓数量
MAX_OPEN_POSITIONS = 2
# 止损止盈比例
STOP_LOSS_RATE = 0.02
TAKE_PROFIT_RATE = 0.03
REPORT_FILE = "trading_report.json"
def safe_number(value):
    try:
        number = float(value)
        return math.isfinite(number)
    except (TypeError, ValueError):
        return False
def calculate_position_size(balance, entry, stop_loss):
    """
    根据账户风险比例计算模拟仓位。
    """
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
    """
    将技术分析指标完整写入交易报告。
    """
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
    # 2. 先检查已有持仓
    close_results = monitor_positions(prices)
    for result in close_results:
        print("持仓监控结果:", result)
    # 3. 获取当前账户
    account = get_account_summary()
    reports = []
    # 4. 分析各个币种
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
                "risk_review": None,
                "execution": None
            }
            # 透传全部新增技术指标
            add_analysis_indicators(result, analysis)
            # 6. 只接受明确的多空信号
            if signal not in ("WATCH_LONG", "WATCH_SHORT"):
                result["reason"] = "No confirmed trading signal"
                reports.append(result)
                print(json.dumps(
                    result,
                    indent=2,
                    ensure_ascii=False
                ))
                continue
            side = (
                "LONG"
                if signal == "WATCH_LONG"
                else "SHORT"
            )
            # 7. 计算止损和止盈
            if side == "LONG":
                stop_loss = entry * (1 - STOP_LOSS_RATE)
                take_profit = entry * (1 + TAKE_PROFIT_RATE)
            else:
                stop_loss = entry * (1 + STOP_LOSS_RATE)
                take_profit = entry * (1 - TAKE_PROFIT_RATE)
            result["side"] = side
            result["stop_loss"] = stop_loss
            result["take_profit"] = take_profit
            # 8. 检查账户和持仓限制
            account = get_account_summary()
            if account["open_positions"] >= MAX_OPEN_POSITIONS:
                result["reason"] = "Maximum open positions reached"
                reports.append(result)
                print(json.dumps(
                    result,
                    indent=2,
                    ensure_ascii=False
                ))
                continue
            balance = account["available_balance"]
            quantity = calculate_position_size(
                balance,
                entry,
                stop_loss
            )
            if quantity <= 0:
                result["reason"] = "Position size invalid"
                reports.append(result)
                continue
            # 9. 风险审核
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
            # 风控结果必须明确允许
            if not isinstance(risk_review, dict):
                result["reason"] = "Risk review invalid"
                reports.append(result)
                continue
            if risk_review.get("approved") is not True:
                result["reason"] = "Risk review not approved"
                reports.append(result)
                continue
            # 10. 模拟开仓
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
            except ValueError as error:
                error_message = str(error)
                # 重复持仓是正常交易拒绝，不是分析故障
                if error_message == "Position already exists":
                    result["status"] = "NO_TRADE"
                    result["trade_action"] = "NO_TRADE"
                    result["reason"] = "Position already exists"
                else:
                    raise
            reports.append(result)
            print(json.dumps(
                result,
                indent=2,
                ensure_ascii=False
            ))
        except Exception as error:
            # 已经完成技术分析时，保留已有指标和风控信息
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
                    "reason": str(error)
                })
            print(f"{symbol} 处理失败: {error}")
    # 11. 最终账户统计
    final_account = get_account_summary()
    # 12. 生成完整报告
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
