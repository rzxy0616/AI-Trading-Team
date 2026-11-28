"""Core data models for the AI Trading Team.

Everything here is deliberately plain data: no I/O, no network, no implicit
defaults that could silently relax a safety rule.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware (UTC)")
    return ts.astimezone(timezone.utc)


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"


class SetupStatus(str, Enum):
    WATCH = "WATCH"
    CANDIDATE = "CANDIDATE"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class Quote:
    symbol: str
    bid: float
    ask: float
    timestamp: datetime
    source: str

    def __post_init__(self) -> None:
        if self.bid <= 0 or self.ask <= 0:
            raise ValueError(f"invalid quote for {self.symbol}: bid={self.bid} ask={self.ask}")
        if self.ask < self.bid:
            raise ValueError(f"crossed quote for {self.symbol}")
        ensure_utc(self.timestamp)

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2.0

    @property
    def spread(self) -> float:
        return self.ask - self.bid

    def age_seconds(self, now: Optional[datetime] = None) -> float:
        now = ensure_utc(now or utcnow())
        return (now - ensure_utc(self.timestamp)).total_seconds()


@dataclass(frozen=True)
class Bar:
    symbol: str
    timeframe: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    timestamp: datetime


@dataclass(frozen=True)
class ContractSpec:
    """Instrument specification. XAUUSD must be supplied by the broker, never guessed."""

    symbol: str
    instrument_type: str
    tick_size: float
    point_value: float
    min_qty: float = 1.0
    qty_step: float = 1.0

    def __post_init__(self) -> None:
        if self.point_value <= 0:
            raise ValueError("point_value must be positive")
        if self.tick_size <= 0:
            raise ValueError("tick_size must be positive")


@dataclass(frozen=True)
class OrderProposal:
    symbol: str
    side: Side
    qty: float
    entry_type: OrderType
    entry_price: Optional[float]
    stop_price: float
    target_price: Optional[float]
    setup_id: str
    created_at: datetime = field(default_factory=utcnow)

    def __post_init__(self) -> None:
        ensure_utc(self.created_at)
        if self.qty <= 0:
            raise ValueError("qty must be positive")
        if self.entry_price is not None and self.entry_price <= 0:
            raise ValueError("entry_price must be positive")
        if self.stop_price <= 0:
            raise ValueError("stop_price must be positive")

    def canonical(self) -> dict:
        return {
            "symbol": self.symbol,
            "side": self.side.value,
            "qty": round(self.qty, 8),
            "entry_type": self.entry_type.value,
            "entry_price": None if self.entry_price is None else round(self.entry_price, 8),
            "stop_price": round(self.stop_price, 8),
            "target_price": None if self.target_price is None else round(self.target_price, 8),
            "setup_id": self.setup_id,
        }

    def signature(self) -> str:
        blob = json.dumps(self.canonical(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode()).hexdigest()


@dataclass(frozen=True)
class UserApproval:
    order_signature: str
    approved_by: str
    approved_at: datetime
    note: str = ""

    def __post_init__(self) -> None:
        ensure_utc(self.approved_at)

    @classmethod
    def for_proposal(cls, proposal: OrderProposal, approved_by: str, note: str = "") -> "UserApproval":
        return cls(
            order_signature=proposal.signature(),
            approved_by=approved_by,
            approved_at=utcnow(),
            note=note,
        )

    def covers(self, proposal: OrderProposal) -> bool:
        return self.approved_by == "user" and self.order_signature == proposal.signature()


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    reasons: tuple[str, ...]
    max_qty: float
    planned_loss_usd: float
    estimated_costs_usd: float
    daily_risk_remaining_usd: float
    must_halt: bool = False

    def summary(self) -> str:
        state = "APPROVED FOR USER REVIEW" if self.approved else "REJECTED"
        detail = "" if self.approved else " — " + "; ".join(self.reasons)
        return f"{state}{detail}"


@dataclass(frozen=True)
class Fill:
    order_id: str
    symbol: str
    side: Side
    qty: float
    price: float
    fees_usd: float
    slippage_usd: float
    timestamp: datetime
    status: str = "filled"


@dataclass(frozen=True)
class Setup:
    symbol: str
    strategy: str
    status: SetupStatus
    observed_price: Optional[float]
    source: str
    timestamp: datetime
    reasons: tuple[str, ...] = ()
    invalidation: Optional[float] = None
    confidence: str = "low"

    def to_row(self) -> dict:
        return {
            "symbol": self.symbol,
            "strategy": self.strategy,
            "status": self.status.value,
            "observed_price": self.observed_price,
            "source": self.source,
            "timestamp": ensure_utc(self.timestamp).isoformat(),
            "reasons": list(self.reasons),
            "invalidation": self.invalidation,
            "confidence": self.confidence,
        }
