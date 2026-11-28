from copy import deepcopy

from src.main import (
    load_yaml,
    check_risk_rules,
    check_market_rules,
    check_backtest_rules,
    ROOT,
    RISK_FILE,
    MARKET_FILE,
    BACKTEST_FILE,
)


def test_all_configuration_files_exist():
    assert RISK_FILE.exists()
    assert MARKET_FILE.exists()
    assert BACKTEST_FILE.exists()


def test_risk_configuration_passes():
    rules = load_yaml(RISK_FILE)
    assert all(check_risk_rules(rules).values())


def test_market_configuration_passes():
    rules = load_yaml(MARKET_FILE)
    assert all(check_market_rules(rules).values())


def test_backtest_configuration_passes():
    rules = load_yaml(BACKTEST_FILE)
    assert all(check_backtest_rules(rules).values())


def test_live_trading_is_blocked():
    rules = load_yaml(RISK_FILE)
    rules = deepcopy(rules)
    rules["account"]["live_trading_enabled"] = True

    checks = check_risk_rules(rules)
    assert checks["live trading disabled"] is False


def test_excessive_trade_risk_is_blocked():
    rules = load_yaml(RISK_FILE)
    rules = deepcopy(rules)
    rules["risk"]["max_loss_per_trade_usd"] = 20

    checks = check_risk_rules(rules)
    assert checks["single trade loss limit is $15"] is False


def test_user_approval_cannot_be_disabled():
    rules = load_yaml(RISK_FILE)
    rules = deepcopy(rules)
    rules["execution"]["require_explicit_user_approval_for_every_order"] = False

    checks = check_risk_rules(rules)
    assert checks["user approval required"] is False


def test_real_money_orders_are_blocked():
    rules = load_yaml(RISK_FILE)
    rules = deepcopy(rules)
    rules["execution"]["real_money_orders_allowed"] = True

    checks = check_risk_rules(rules)
    assert checks["real money orders disabled"] is False


def test_unknown_gold_contract_is_blocked():
    rules = load_yaml(MARKET_FILE)
    rules = deepcopy(rules)
    rules["markets"]["XAUUSD"]["contract_specification_required"] = False

    checks = check_market_rules(rules)
    assert checks["XAUUSD contract verification required"] is False


def test_backtest_without_slippage_is_blocked():
    rules = load_yaml(BACKTEST_FILE)
    rules = deepcopy(rules)
    rules["costs"]["include_slippage"] = False

    checks = check_backtest_rules(rules)
    assert checks["slippage included"] is False
