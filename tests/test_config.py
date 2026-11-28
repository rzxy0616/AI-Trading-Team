import copy

import pytest
import yaml

from ai_trading_team.config import ConfigError, load_config, validate_safety_invariants, TradingConfig


def test_backtest_rules_are_paper_only():
    cfg = load_config()
    assert cfg.raw_backtest, "backtest_rules.yaml should be loaded"
    assert cfg.raw_backtest["backtesting"]["paper_only"] is True
    assert cfg.raw_backtest["backtesting"]["prohibit_live_trading"] is True
    assert cfg.raw_backtest["data"]["prevent_future_data_leakage"] is True


def test_repository_config_is_paper_only():
    cfg = load_config()
    assert cfg.paper_only
    assert cfg.max_loss_per_trade_usd == 15
    assert cfg.max_daily_loss_usd == 90
    assert cfg.max_consecutive_losses == 3
    assert "XAUUSD" in cfg.symbols
    assert cfg.max_quote_age_seconds == 60


def test_live_trading_flag_fails_closed():
    cfg = load_config()
    risky = copy.deepcopy(dict(cfg.raw_risk))
    risky["account"]["live_trading_enabled"] = True
    broken = TradingConfig(raw_risk=risky, raw_market=cfg.raw_market)
    with pytest.raises(ConfigError, match="live_trading_enabled"):
        validate_safety_invariants(broken)


def test_loosened_per_trade_cap_is_rejected():
    cfg = load_config()
    risky = copy.deepcopy(dict(cfg.raw_risk))
    risky["risk"]["max_loss_per_trade_usd"] = 50
    broken = TradingConfig(raw_risk=risky, raw_market=cfg.raw_market)
    with pytest.raises(ConfigError, match="max_loss_per_trade_usd"):
        validate_safety_invariants(broken)


def test_missing_config_file_raises(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(risk_path=tmp_path / "missing.yaml")
