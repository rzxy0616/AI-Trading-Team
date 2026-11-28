"""End-to-end coordination of the six agents for one bar/scan cycle.

Coordinator collects reports; Scout proposes; Lab researches; Shield reviews;
the user decides; Pilot executes; Journal records. Nothing in this class can
skip a gate.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping, Optional

from .agents.base import AgentReport
from .agents.coordinator import ApprovalRequest, Coordinator
from .agents.pilot import Pilot
from .agents.reporter import Reporter
from .agents.scout import MarketScanner
from .agents.shield import Shield
from .broker import PaperBroker
from .config import TradingConfig
from .journal import Journal
from .models import Bar, ContractSpec, OrderProposal, Quote, UserApproval
from .specs import ContractRegistry
from .state import AccountState


@dataclass
class TradingPipeline:
    config: TradingConfig
    account: AccountState
    registry: ContractRegistry
    journal: Journal
    broker: Optional[PaperBroker] = None

    def __post_init__(self) -> None:
        if self.broker is None:
            self.broker = PaperBroker()
        self.scanner = MarketScanner(max_quote_age_seconds=self.config.max_quote_age_seconds)
        self.shield = Shield(self.config, self.account)
        self.pilot = Pilot(self.broker, self.journal, max_quote_age_seconds=self.config.max_quote_age_seconds)
        self.reporter = Reporter(self.journal)
        self.coordinator = Coordinator(paper_account_id=self.broker.account_id)

    # ------------------------------------------------------------------ cycle
    def scan(
        self,
        quotes: Mapping[str, Quote],
        bars: Mapping[str, Mapping[str, list[Bar]]],
        now: Optional[datetime] = None,
    ) -> AgentReport:
        report = self.scanner.scan(self.config.symbols, quotes, bars, now=now)
        self.reporter.record_report(report, now=now)
        return report

    def request_approval(
        self,
        proposal: OrderProposal,
        quote: Quote,
        now: Optional[datetime] = None,
    ) -> tuple[Optional[ApprovalRequest], AgentReport]:
        spec = self.registry.get(proposal.symbol)
        decision = self.shield.review(proposal, quote, spec, recent_signatures=self._recent_signatures(), now=now)
        shield_report = self.shield.report(decision, proposal.symbol)
        self.reporter.record_report(shield_report, now=now)
        if not decision.approved:
            self.reporter.record_rejection(proposal.symbol, decision.reasons, now=now)
            return None, shield_report
        request = self.coordinator.build_approval_request(proposal, decision, quote, spec)
        return request, shield_report

    def execute_approved(
        self,
        proposal: OrderProposal,
        approval: Optional[UserApproval],
        quote: Quote,
        now: Optional[datetime] = None,
    ) -> AgentReport:
        spec = self.registry.get(proposal.symbol)
        if spec is None:
            raise ValueError("missing contract specification")
        decision = self.shield.review(proposal, quote, spec, recent_signatures=self._recent_signatures(), now=now)
        if not decision.approved:
            self.reporter.record_rejection(proposal.symbol, decision.reasons)
            raise ValueError("shield rejected: " + "; ".join(decision.reasons))
        fill = self.pilot.execute(proposal, decision, approval, quote, spec, self.account, now=now)
        report = self.pilot.report(fill)
        self.reporter.record_report(report, now=now)
        return report

    def summary(self, reports: Optional[list[AgentReport]] = None) -> AgentReport:
        return self.coordinator.daily_summary(
            reports or [],
            halted=self.account.halted,
            halt_reason=self.account.halt_reason or "",
        )

    def _recent_signatures(self) -> list[str]:
        return [e["payload"].get("signature", "") for e in self.journal.entries() if e["kind"] == "fill"]
