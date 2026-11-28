"""PILOT: executes only an individually user-approved, Shield-approved paper order."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from ..broker import PaperBroker
from ..journal import Journal
from ..models import (
    ContractSpec,
    Fill,
    OrderProposal,
    Quote,
    RiskDecision,
    UserApproval,
    ensure_utc,
    utcnow,
)
from ..state import AccountState, Position
from .base import AgentError, AgentReport


class ExecutionBlocked(AgentError):
    """Raised whenever any gate is missing. Nothing is submitted."""


class Pilot:
    def __init__(self, broker: PaperBroker, journal: Journal, max_quote_age_seconds: float = 60.0) -> None:
        self.broker = broker
        self.journal = journal
        self.max_quote_age_seconds = max_quote_age_seconds
        self._seen_signatures: list[str] = []
        self._uncertain: set[str] = set()

    def execute(
        self,
        proposal: OrderProposal,
        decision: RiskDecision,
        approval: Optional[UserApproval],
        quote: Quote,
        spec: ContractSpec,
        account: AccountState,
        now: Optional[datetime] = None,
    ) -> Fill:
        now = ensure_utc(now or utcnow())

        if account.halted:
            raise ExecutionBlocked("kill switch is tripped")
        if not decision.approved:
            raise ExecutionBlocked("shield did not approve: " + "; ".join(decision.reasons))
        if approval is None or not approval.covers(proposal):
            raise ExecutionBlocked("no explicit user approval for this exact order")
        if quote.age_seconds(now) > self.max_quote_age_seconds:
            raise ExecutionBlocked("market data is stale")
        if proposal.signature() in self._seen_signatures:
            raise ExecutionBlocked("duplicate order signature")
        if proposal.symbol in self._uncertain:
            raise ExecutionBlocked("previous execution for this symbol is unreconciled")

        if proposal.qty > decision.max_qty:
            raise ExecutionBlocked(f"qty {proposal.qty} exceeds approved max {decision.max_qty}")

        try:
            fill = self.broker.execute(proposal, quote, spec, now=now)
        except Exception as exc:  # noqa: BLE001 - uncertainty must block retries
            self._uncertain.add(proposal.symbol)
            self.journal.record("execution_uncertain", {"symbol": proposal.symbol, "error": str(exc), "signature": proposal.signature()}, now=now)
            raise ExecutionBlocked(f"execution status uncertain: {exc}") from exc

        self._seen_signatures.append(proposal.signature())
        self._apply_fill(fill, proposal, account)
        self.journal.record(
            "fill",
            {
                "order_id": fill.order_id,
                "symbol": fill.symbol,
                "side": fill.side.value,
                "qty": fill.qty,
                "price": fill.price,
                "fees_usd": round(fill.fees_usd, 4),
                "slippage_usd": round(fill.slippage_usd, 4),
                "approval_at": approval.approved_at.isoformat(),
                "approval_by": approval.approved_by,
                "signature": proposal.signature(),
            },
            now=now,
        )
        return fill

    def _apply_fill(self, fill: Fill, proposal: OrderProposal, account: AccountState) -> None:
        current = account.positions.get(fill.symbol)
        signed_qty = fill.qty if proposal.side.value == "buy" else -fill.qty
        if current is None:
            account.positions[fill.symbol] = Position(
                symbol=fill.symbol, qty=signed_qty, avg_price=fill.price, stop_price=proposal.stop_price
            )
            return
        new_qty = current.qty + signed_qty
        if new_qty == 0:
            account.positions.pop(fill.symbol, None)
            return
        if (current.qty > 0) == (signed_qty > 0):
            total = abs(current.qty) + abs(signed_qty)
            avg = (current.avg_price * abs(current.qty) + fill.price * abs(signed_qty)) / total
            account.positions[fill.symbol] = Position(fill.symbol, new_qty, avg, proposal.stop_price)
        else:
            account.positions[fill.symbol] = Position(fill.symbol, new_qty, current.avg_price, proposal.stop_price)

    def report(self, fill: Fill) -> AgentReport:
        return AgentReport(
            agent="pilot",
            summary=f"filled {fill.symbol} {fill.side.value} {fill.qty} @ {fill.price:.4f}",
            payload={
                "order_id": fill.order_id,
                "symbol": fill.symbol,
                "qty": fill.qty,
                "price": fill.price,
                "fees_usd": round(fill.fees_usd, 4),
                "status": fill.status,
            },
        )
