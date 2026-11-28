"""Configuration loading and hard-invariant validation.

The YAML files are the single source of truth for limits, but this module
refuses to start if any paper-only safety invariant has been weakened.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional

import yaml


class ConfigError(RuntimeError):
    """Raised when configuration is missing or violates a safety invariant."""


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RISK_CONFIG = REPO_ROOT / "config" / "risk_rules.yaml"
DEFAULT_MARKET_CONFIG = REPO_ROOT / "config" / "market_rules.yaml"
DEFAULT_BACKTEST_CONFIG = REPO_ROOT / "config" / "backtest_rules.yaml"


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"config file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"config root must be a mapping: {path}")
    return data


@dataclass(frozen=True)
class TradingConfig:
    raw_risk: Mapping[str, Any]
    raw_market: Mapping[str, Any]
    raw_backtest: Optional[Mapping[str, Any]] = None

    # --- convenience accessors -------------------------------------------------
    @property
    def paper_only(self) -> bool:
        return str(self.raw_risk.get("account", {}).get("mode", "")).lower() == "paper_only"

    @property
    def max_loss_per_trade_usd(self) -> float:
        return float(self.raw_risk["risk"]["max_loss_per_trade_usd"])

    @property
    def max_risk_fraction(self) -> float:
        return float(self.raw_risk["risk"]["max_risk_fraction"])

    @property
    def max_daily_loss_usd(self) -> float:
        return float(self.raw_risk["risk"]["max_daily_loss_usd"])

    @property
    def max_consecutive_losses(self) -> int:
        return int(self.raw_risk["risk"]["max_consecutive_losses"])

    @property
    def symbols(self) -> tuple[str, ...]:
        equities = self.raw_risk.get("markets", {}).get("equities", {}).get("symbols", [])
        cfds = self.raw_risk.get("markets", {}).get("forex_cfd", {}).get("symbols", [])
        return tuple(equities) + tuple(cfds)

    @property
    def cfd_symbols(self) -> tuple[str, ...]:
        return tuple(self.raw_risk.get("markets", {}).get("forex_cfd", {}).get("symbols", []))

    @property
    def watchlist(self) -> tuple[str, ...]:
        return tuple(self.raw_market.get("markets", {}).get("US_EQUITIES", {}).get("watchlist", ()))

    @property
    def max_quote_age_seconds(self) -> float:
        return float(self.raw_market.get("filters", {}).get("max_quote_age_seconds", 60))


def load_config(
    risk_path: Path | str = DEFAULT_RISK_CONFIG,
    market_path: Path | str = DEFAULT_MARKET_CONFIG,
) -> TradingConfig:
    risk = _load_yaml(Path(risk_path))
    market = _load_yaml(Path(market_path))
    backtest_path = Path(market_path).parent / "backtest_rules.yaml"
    backtest = _load_yaml(backtest_path) if backtest_path.exists() else {}
    config = TradingConfig(raw_risk=risk, raw_market=market, raw_backtest=backtest)
    validate_safety_invariants(config)
    return config


def validate_safety_invariants(config: TradingConfig) -> None:
    """Fail closed if any paper-only / approval invariant has been weakened."""
    account = config.raw_risk.get("account", {})
    execution = config.raw_risk.get("execution", {})
    security = config.raw_risk.get("security", {})
    market_exec = config.raw_market.get("execution", {})

    checks = {
        "account.mode must be paper_only": config.paper_only,
        "account.live_trading_enabled must be false": account.get("live_trading_enabled") is False,
        "execution.automatic_order_submission must be false": execution.get("automatic_order_submission") is False,
        "execution.require_explicit_user_approval_for_every_order must be true": execution.get(
            "require_explicit_user_approval_for_every_order"
        )
        is True,
        "execution.real_money_orders_allowed must be false": execution.get("real_money_orders_allowed") is False,
        "execution.require_stop_loss must be true": execution.get("require_stop_loss") is True,
        "execution.block_if_market_data_stale must be true": execution.get("block_if_market_data_stale") is True,
        "execution.block_duplicate_orders must be true": execution.get("block_duplicate_orders") is True,
        "security.api_keys_in_source_code must be false": security.get("api_keys_in_source_code") is False,
        "security.secrets_in_github_repository must be false": security.get("secrets_in_github_repository") is False,
        "market.execution.paper_only must be true": market_exec.get("paper_only") is True,
        "market.execution.require_shield_approval must be true": market_exec.get("require_shield_approval") is True,
    }
    if config.raw_backtest:
        bt = config.raw_backtest.get("backtesting", {})
        checks.update(
            {
                "backtesting.paper_only must be true": bt.get("paper_only") is True,
                "backtesting.prohibit_live_trading must be true": bt.get("prohibit_live_trading") is True,
                "backtesting data.prevent_future_data_leakage must be true": config.raw_backtest.get(
                    "data", {}
                ).get("prevent_future_data_leakage")
                is True,
            }
        )

    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise ConfigError("unsafe configuration: " + "; ".join(failed))

    # Hard caps may be tightened but never loosened by configuration.
    if config.max_loss_per_trade_usd <= 0 or config.max_loss_per_trade_usd > 15.0:
        raise ConfigError("risk.max_loss_per_trade_usd must be within (0, 15]")
    if config.max_daily_loss_usd <= 0 or config.max_daily_loss_usd > 90.0:
        raise ConfigError("risk.max_daily_loss_usd must be within (0, 90]")
    if config.max_consecutive_losses <= 0 or config.max_consecutive_losses > 3:
        raise ConfigError("risk.max_consecutive_losses must be within (0, 3]")
