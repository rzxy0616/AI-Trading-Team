from pathlib import Path
import sys
import yaml


ROOT = Path(__file__).resolve().parent.parent

RISK_FILE = ROOT / "config" / "risk_rules.yaml"
MARKET_FILE = ROOT / "config" / "market_rules.yaml"
BACKTEST_FILE = ROOT / "config" / "backtest_rules.yaml"


def load_yaml(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing configuration: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML configuration: {path}")

    return data


def check_risk_rules(rules):
    account = rules.get("account", {})
    risk = rules.get("risk", {})
    execution = rules.get("execution", {})

    checks = {
        "paper trading only": account.get("mode") == "paper_only",
        "live trading disabled": account.get("live_trading_enabled") is False,
        "single trade loss limit is $15": risk.get("max_loss_per_trade_usd") == 15,
        "daily loss limit is $90": risk.get("max_daily_loss_usd") == 90,
        "maximum consecutive losses is 3": risk.get("max_consecutive_losses") == 3,
        "automatic order submission disabled": execution.get("automatic_order_submission") is False,
        "user approval required": execution.get("require_explicit_user_approval_for_every_order") is True,
        "real money orders disabled": execution.get("real_money_orders_allowed") is False,
    }

    return checks


def check_market_rules(rules):
    markets = rules.get("markets", {})
    equities = markets.get("US_EQUITIES", {})
    gold = markets.get("XAUUSD", {})

    checks = {
        "US equity market configured": equities.get("enabled") is True,
        "NASDAQ configured": "NASDAQ" in equities.get("exchanges", []),
        "NYSE configured": "NYSE" in equities.get("exchanges", []),
        "XAUUSD configured": gold.get("enabled") is True,
        "XAUUSD contract verification required": gold.get("contract_specification_required") is True,
    }

    return checks


def check_backtest_rules(rules):
    validation = rules.get("validation", {})
    costs = rules.get("costs", {})
    acceptance = rules.get("acceptance", {})

    checks = {
        "out-of-sample validation enabled": validation.get("out_of_sample_testing") is True,
        "future data leakage prevention enabled": validation.get("prevent_lookahead_bias") is True,
        "spread included": costs.get("include_spread") is True,
        "slippage included": costs.get("include_slippage") is True,
        "positive out-of-sample expectancy required": acceptance.get("require_positive_out_of_sample_expectancy") is True,
    }

    return checks


def print_checks(title, checks):
    print("\n" + title)
    print("-" * 45)

    for name, passed in checks.items():
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {name}")

    return all(checks.values())


def main():
    print("=" * 45)
    print("AI TRADING TEAM - SAFETY STARTUP")
    print("Mode: PAPER ONLY")
    print("Live trading: DISABLED")
    print("=" * 45)

    try:
        risk_rules = load_yaml(RISK_FILE)
        market_rules = load_yaml(MARKET_FILE)
        backtest_rules = load_yaml(BACKTEST_FILE)

        results = [
            print_checks("RISK CHECKS", check_risk_rules(risk_rules)),
            print_checks("MARKET CHECKS", check_market_rules(market_rules)),
            print_checks("BACKTEST CHECKS", check_backtest_rules(backtest_rules)),
        ]

        if not all(results):
            print("\nSTARTUP BLOCKED: One or more safety checks failed.")
            return 1

        print("\nALL CONFIGURATION CHECKS PASSED.")
        print("Safety framework loaded successfully.")
        print("No market connection or order execution has been started.")
        print("Next stage: build market data and agent modules.")

        return 0

    except Exception as error:
        print(f"\nSTARTUP BLOCKED: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
