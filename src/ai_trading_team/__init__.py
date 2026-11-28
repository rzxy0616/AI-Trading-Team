"""AI Trading Team — paper-trading research system.

Six agents, one job each: Scout (scan), Lab (research), Shield (risk),
Pilot (paper execution), Reporter (journal), Coordinator (user interface).
"""

from .config import ConfigError, TradingConfig, load_config, validate_safety_invariants
from .journal import Journal
from .models import (
    Bar,
    ContractSpec,
    OrderProposal,
    OrderType,
    Quote,
    RiskDecision,
    Setup,
    SetupStatus,
    Side,
    UserApproval,
)
from .pipeline import TradingPipeline
from .risk import RiskEngine
from .specs import ContractRegistry, equity_spec
from .state import AccountState, KillSwitch, Position

__version__ = "0.1.0"

__all__ = [
    "AccountState",
    "Bar",
    "ConfigError",
    "ContractRegistry",
    "ContractSpec",
    "Journal",
    "KillSwitch",
    "OrderProposal",
    "OrderType",
    "Position",
    "Quote",
    "RiskDecision",
    "RiskEngine",
    "Setup",
    "SetupStatus",
    "Side",
    "TradingConfig",
    "TradingPipeline",
    "UserApproval",
    "equity_spec",
    "load_config",
    "validate_safety_invariants",
]
