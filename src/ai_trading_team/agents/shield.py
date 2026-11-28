"""SHIELD wrapper: risk decisions plus kill-switch enforcement."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable, Optional

from ..config import TradingConfig
from ..models import ContractSpec, OrderProposal, Quote, RiskDecision
from ..risk import RiskEngine
from ..state import AccountState, KillSwitch
from .base import AgentReport


class Shield:
    def __init__(self, config: TradingConfig, state: AccountState, engine: Optional[RiskEngine] = None) -> None:
        self.config = config
        self.state = state
        self.switch = KillSwitch(state)
        self.engine = engine or RiskEngine(config)

    def review(
        self,
        proposal: OrderProposal,
        quote: Optional[Quote],
        spec: Optional[ContractSpec],
        recent_signatures: Iterable[str] = (),
        now: Optional[datetime] = None,
    ) -> RiskDecision:
        decision = self.engine.evaluate(
            proposal=proposal,
            quote=quote,
            spec=spec,
            account=self.state,
            now=now,
            recent_signatures=recent_signatures,
        )
        if decision.must_halt:
            self.switch.trip("hard_risk_limit_reached", now=now)
        return decision

    def report(self, decision: RiskDecision, symbol: str) -> AgentReport:
        return AgentReport(
            agent="shield",
            summary=f"{symbol}: {decision.summary()}",
            payload={
                "approved": decision.approved,
                "reasons": list(decision.reasons),
                "max_qty": decision.max_qty,
                "planned_loss_usd": round(decision.planned_loss_usd, 2),
                "daily_risk_remaining_usd": round(decision.daily_risk_remaining_usd, 2),
                "must_halt": decision.must_halt,
            },
            blocked_reason=None if decision.approved else ";".join(decision.reasons),
        )
