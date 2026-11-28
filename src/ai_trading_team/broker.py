"""PILOT's execution side: a simulated (paper) broker only.

There is deliberately no live-account code path in this repository. The paper
broker models spread, fees and slippage and refuses orders it cannot verify.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from .models import ContractSpec, Fill, OrderProposal, OrderType, Quote, Side, ensure_utc, utcnow


@dataclass
class PaperBroker:
    account_label: str = "paper-sim-001"
    fee_bps: float = 2.0
    slippage_ticks: float = 1.0
    _order_seq: int = 0
    _fills: list[Fill] = field(default_factory=list)

    @property
    def account_id(self) -> str:
        return self.account_label

    def _fill_price(self, proposal: OrderProposal, quote: Quote, spec: ContractSpec) -> float:
        slip = spec.tick_size * self.slippage_ticks
        if proposal.side is Side.BUY:
            return (quote.ask if proposal.entry_type is OrderType.MARKET else quote.bid + slip) + slip
        return (quote.bid if proposal.entry_type is OrderType.MARKET else quote.ask - slip) - slip

    def execute(self, proposal: OrderProposal, quote: Quote, spec: ContractSpec, now: Optional[datetime] = None) -> Fill:
        now = ensure_utc(now or utcnow())
        if quote.symbol != proposal.symbol:
            raise ValueError("quote does not match proposal symbol")
        if spec.symbol != proposal.symbol:
            raise ValueError("contract spec does not match proposal symbol")

        self._order_seq += 1
        order_id = hashlib.sha256(f"{self.account_label}:{proposal.signature()}:{self._order_seq}".encode()).hexdigest()[:16]
        price = self._fill_price(proposal, quote, spec)
        notional = proposal.qty * price * spec.point_value
        fees = notional * (self.fee_bps / 10_000.0)
        slippage = proposal.qty * spec.tick_size * self.slippage_ticks * spec.point_value
        fill = Fill(
            order_id=order_id,
            symbol=proposal.symbol,
            side=proposal.side,
            qty=proposal.qty,
            price=price,
            fees_usd=fees,
            slippage_usd=slippage,
            timestamp=now,
        )
        self._fills.append(fill)
        return fill

    @property
    def fills(self) -> list[Fill]:
        return list(self._fills)
