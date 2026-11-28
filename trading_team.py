
import json
from datetime import datetime, timezone

from market_data import get_all_market_data
from technical_analysis import analyze
from risk_manager import RiskManager


# 所有行情统一使用 USD 报价
SYMBOLS = ["BTCUSD", "ETHUSD", "ZECUSD"]

# 模拟账户参数，不代表真实账户余额
PAPER_BALANCE = 100.0
LEVERAGE = 2

MODE = "PAPER_ONLY"


def run_trading_team():

    print("================================")
    print("       AI TRADING TEAM")
    print("================================")

    market_data = get_all_market_data()

    market_map = {
        item["symbol"]: item
        for item in market_data
    }

    risk_manager = RiskManager()

    reports = []

    for symbol in SYMBOLS:

        print(f"\n分析资产: {symbol}")

        try:
            market = market_map.get(symbol)

            if not market:
                raise ValueError(
                    f"Market data missing: {symbol}"
                )

            if "error" in market:
                raise RuntimeError(
                    f"Market data error: {market['error']}"
                )

            # 强制检查报价货币
            if market.get("quote_currency") != "USD":
                raise ValueError(
                    "Quote currency mismatch: expected USD"
                )

            entry = float(market["price"])

            if entry <= 0:
                raise ValueError("Invalid entry price")

            # 技术分析使用相同的 USD 交易对标识
            analysis = analyze(symbol)

            signal = analysis["signal"]

            result = {
                "symbol": symbol,
                "exchange_pair": market["exchange_pair"],
                "base_currency": market["base_currency"],
                "quote_currency": "USD",
                "price": entry,
                "change_24h": market["change_24h"],
                "rsi": analysis["rsi"],
                "macd": analysis["macd"],
                "signal": signal,
                "risk_review": None
            }

            if signal == "WATCH_LONG":

                stop_loss = entry * 0.98
                take_profit = entry * 1.03

                result["risk_review"] = risk_manager.evaluate(
                    symbol=symbol,
                    side="LONG",
                    balance=PAPER_BALANCE,
                    entry=entry,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    leverage=LEVERAGE
                )

            elif signal == "WATCH_SHORT":

                stop_loss = entry * 1.02
                take_profit = entry * 0.97

                result["risk_review"] = risk_manager.evaluate(
                    symbol=symbol,
                    side="SHORT",
                    balance=PAPER_BALANCE,
                    entry=entry,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    leverage=LEVERAGE
                )

            reports.append(result)

            print(json.dumps(
                result,
                indent=2,
                ensure_ascii=False
            ))

        except Exception as error:

            reports.append({
                "symbol": symbol,
                "quote_currency": "USD",
                "status": "ERROR",
                "message": str(error)
            })

            print(f"{symbol} 分析失败: {error}")

    final_report = {
        "team": "AI Trading Team",
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "mode": MODE,
        "account_currency": "USD",
        "paper_balance": PAPER_BALANCE,
        "reports": reports
    }

    with open(
        "trading_report.json",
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
    print("AI TRADING TEAM ANALYSIS FINISHED")
    print("报告已生成: trading_report.json")
    print("交易模式: PAPER_ONLY")
    print("账户货币: USD")
    print("================================")


if __name__ == "__main__":
    run_trading_team()
