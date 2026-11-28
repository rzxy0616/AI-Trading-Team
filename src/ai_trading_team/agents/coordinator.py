"""COORDINATOR: the only user-facing agent. It never approves or executes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from ..models import ContractSpec, OrderProposal, Quote, RiskDecision
from .base import AgentError, AgentReport


@dataclass(frozen=True)
class ApprovalRequest:
    """The seven mandatory fields the user must see before approving."""

    instrument: str
    direction: str
    entry_type: str
    entry_price: str
    quantity: float
    stop_loss: float
    take_profit: str
    max_estimated_loss_usd: float
    shield_decision: str
    paper_account_id: str
    order_signature: str

    def render(self) -> str:
        return "\n".join(
            [
                f"1. Instrument: {self.instrument}",
                f"2. Direction: {self.direction}",
                f"3. Entry: {self.entry_type} @ {self.entry_price}",
                f"4. Quantity: {self.quantity}",
                f"5. Stop-loss: {self.stop_loss} / Take-profit: {self.take_profit}",
                f"6. Max estimated loss incl. costs: {self.max_estimated_loss_usd:.2f} USD",
                f"7. Shield decision: {self.shield_decision}",
                f"Paper account: {self.paper_account_id}",
                f"Order signature: {self.order_signature}",
                "Any change to this order voids the approval.",
            ]
        )


class Coordinator:
    def __init__(self, paper_account_id: str) -> None:
        self.paper_account_id = paper_account_id

    def build_approval_request(
        self,
        proposal: OrderProposal,
        decision: RiskDecision,
        quote: Quote,
        spec: Optional[ContractSpec] = None,
    ) -> ApprovalRequest:
        if not decision.approved:
            raise AgentError("cannot ask for approval on a rejected order")
        entry_price = (
            f"market ({quote.ask:.4f} ask)" if proposal.entry_type.value == "market" else f"{proposal.entry_price}"
        )
        return ApprovalRequest(
            instrument=proposal.symbol,
            direction=proposal.side.value.upper(),
            entry_type=proposal.entry_type.value,
            entry_price=entry_price,
            quantity=proposal.qty,
            stop_loss=proposal.stop_price,
            take_profit="none" if proposal.target_price is None else str(proposal.target_price),
            max_estimated_loss_usd=decision.planned_loss_usd + decision.estimated_costs_usd,
            shield_decision=decision.summary(),
            paper_account_id=self.paper_account_id,
            order_signature=proposal.signature(),
        )

    def daily_summary(self, reports: Iterable[AgentReport], halted: bool = False, halt_reason: str = "") -> AgentReport:
        by_agent = {r.agent: r.summary for r in reports}
        blocked = [r for r in reports if r.blocked_reason]
        headline = "SYSTEM HALTED — manual restart required" if halted else "System running (paper only)"
        return AgentReport(
            agent="coordinator",
            summary=f"{headline}; {len(by_agent)} agent reports, {len(blocked)} blocked",
            payload={
                "agents": by_agent,
                "blocked": [{"agent": r.agent, "reason": r.blocked_reason} for r in blocked],
                "halted": halted,
                "halt_reason": halt_reason,
            },
        )

    def require_decision(self, options: Iterable[str]) -> str:
        """Surface exactly one decision for the user instead of acting on their behalf."""
        opts = list(options)
        if len(opts) != 1:
            raise AgentError("exactly one decision must be presented to the user")
        return opts[0]
