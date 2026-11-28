"""Shared agent plumbing: a typed report every agent returns."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from ..models import ensure_utc, utcnow


class AgentError(RuntimeError):
    """Raised when an agent is asked to do something outside its single job."""


@dataclass(frozen=True)
class AgentReport:
    agent: str
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)
    blocked_reason: Optional[str] = None
    created_at: datetime = field(default_factory=utcnow)

    def __post_init__(self) -> None:
        ensure_utc(self.created_at)

    def to_journal(self) -> dict[str, Any]:
        return {
            "agent": self.agent,
            "summary": self.summary,
            "payload": self.payload,
            "blocked_reason": self.blocked_reason,
            "created_at": self.created_at.isoformat(),
        }
