"""Account state and the kill switch.

The kill switch is sticky: once tripped, no agent can clear it. Only an
explicit manual restart by the user flips it back, and the restart is logged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from .models import ensure_utc, utcnow


@dataclass
class Position:
    symbol: str
    qty: float
    avg_price: float
    stop_price: Optional[float] = None


@dataclass
class AccountState:
    """Simulated paper account."""

    starting_balance_usd: float = 3000.0
    realized_pnl_today_usd: float = 0.0
    unrealized_pnl_usd: float = 0.0
    consecutive_losses: int = 0
    session_date: date = field(default_factory=lambda: utcnow().date())
    positions: dict[str, Position] = field(default_factory=dict)
    halted: bool = False
    halt_reason: Optional[str] = None
    halt_at: Optional[datetime] = None

    @property
    def equity_usd(self) -> float:
        return self.starting_balance_usd + self.realized_pnl_today_usd + self.unrealized_pnl_usd

    def roll_session_if_needed(self, now: Optional[datetime] = None) -> bool:
        today = ensure_utc(now or utcnow()).date()
        if today != self.session_date:
            self.session_date = today
            self.realized_pnl_today_usd = 0.0
            self.consecutive_losses = 0
            return True
        return False


class KillSwitch:
    """Trip-only latch. Requires explicit manual restart."""

    def __init__(self, state: AccountState) -> None:
        self._state = state
        self._restart_events: list[dict] = []

    @property
    def is_tripped(self) -> bool:
        return self._state.halted

    def trip(self, reason: str, now: Optional[datetime] = None) -> None:
        if self._state.halted:
            return
        self._state.halted = True
        self._state.halt_reason = reason
        self._state.halt_at = ensure_utc(now or utcnow())

    def manual_restart(self, requested_by: str, reason: str, now: Optional[datetime] = None) -> None:
        if requested_by != "user":
            raise PermissionError("only the user may restart trading after a kill switch")
        if not reason.strip():
            raise ValueError("restart requires a written reason")
        self._restart_events.append(
            {
                "at": ensure_utc(now or utcnow()).isoformat(),
                "requested_by": requested_by,
                "reason": reason,
                "previous_halt_reason": self._state.halt_reason,
            }
        )
        self._state.halted = False
        self._state.halt_reason = None
        self._state.halt_at = None

    @property
    def restart_events(self) -> list[dict]:
        return list(self._restart_events)
