"""JOURNAL agent: records every signal, decision, approval and result."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Optional

from ..journal import Journal
from ..models import ensure_utc, utcnow
from .base import AgentReport


class Reporter:
    def __init__(self, journal: Journal) -> None:
        self.journal = journal

    def record_report(self, report: AgentReport, now: Optional[datetime] = None) -> dict:
        return self.journal.record(f"report:{report.agent}", report.to_journal(), now=now)

    def record_approval(self, signature: str, approved: bool, note: str = "", now: Optional[datetime] = None) -> dict:
        return self.journal.record(
            "user_approval",
            {"order_signature": signature, "approved": approved, "note": note},
            now=now,
        )

    def record_rejection(self, symbol: str, reasons: Iterable[str], now: Optional[datetime] = None) -> dict:
        return self.journal.record("rejection", {"symbol": symbol, "reasons": list(reasons)}, now=now)

    def daily_review(self, extra: Optional[dict[str, Any]] = None, now: Optional[datetime] = None) -> AgentReport:
        now = ensure_utc(now or utcnow())
        entries = self.journal.entries()
        fills = [e for e in entries if e["kind"] == "fill"]
        rejections = [e for e in entries if e["kind"] == "rejection"]
        return AgentReport(
            agent="journal",
            summary=f"{len(fills)} fills, {len(rejections)} rejections, chain_ok={self.journal.verify()}",
            payload={
                "fills": len(fills),
                "rejections": len(rejections),
                "chain_ok": self.journal.verify(),
                "entries": len(entries),
                "extra": extra or {},
            },
            created_at=now,
        )
