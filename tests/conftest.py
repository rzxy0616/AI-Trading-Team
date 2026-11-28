import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ai_trading_team.models import (  # noqa: E402
    Bar,
    ContractSpec,
    OrderProposal,
    OrderType,
    Quote,
    Side,
    UserApproval,
)

NOW = datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def now() -> datetime:
    return NOW


def make_quote(symbol: str = "NVDA", bid: float = 120.00, ask: float = 120.02, age_s: float = 1.0) -> Quote:
    return Quote(symbol=symbol, bid=bid, ask=ask, timestamp=NOW - timedelta(seconds=age_s), source="test-feed")


def make_spec(symbol: str = "NVDA", tick: float = 0.01, point_value: float = 1.0, min_qty: float = 1.0) -> ContractSpec:
    return ContractSpec(
        symbol=symbol, instrument_type="equity", tick_size=tick, point_value=point_value, min_qty=min_qty, qty_step=1.0
    )


def make_proposal(
    symbol: str = "NVDA",
    side: Side = Side.BUY,
    qty: float = 10.0,
    entry: float = 120.02,
    stop: float = 118.60,
    target: float = 123.00,
) -> OrderProposal:
    return OrderProposal(
        symbol=symbol,
        side=side,
        qty=qty,
        entry_type=OrderType.MARKET,
        entry_price=None,
        stop_price=stop,
        target_price=target,
        setup_id="setup-1",
        created_at=NOW,
    )


def make_bars(symbol: str = "NVDA", n: int = 40, start: float = 110.0, step: float = 0.5, timeframe: str = "1m") -> list[Bar]:
    bars = []
    price = start
    for i in range(n):
        ts = NOW - timedelta(minutes=(n - i) * (1 if timeframe == "1m" else 5))
        bars.append(
            Bar(
                symbol=symbol,
                timeframe=timeframe,
                open=price,
                high=price + step,
                low=price - step,
                close=price + step,
                volume=1000.0 + i,
                timestamp=ts,
            )
        )
        price += step
    return bars


def approve(proposal: OrderProposal) -> UserApproval:
    return UserApproval(
        order_signature=proposal.signature(),
        approved_by="user",
        approved_at=NOW,
        note="explicit test approval",
    )
