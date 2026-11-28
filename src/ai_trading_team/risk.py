"""SHIELD: independent risk manager.

Pure function of proposal + market data + account state: it never places
orders and never mutates state. Any hard-rule failure rejects the order.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

from .config import TradingConfig
from .models import (
    ContractSpec,
    OrderProposal,
    Quote,
    RiskDecision,
    Side,
    ensure_utc,
    utcnow,
)
from .state import AccountState


DEFAULT_FEE_BPS = 2.0
DEFAULT_SLIPPAGE_TICKS = 1


class MissingContractSpec(RuntimeError):
    pass


@dataclass
class RiskEngine:
    config: TradingConfig
    max_quote_age_seconds: float = 60.0
    duplicate_window_seconds: float = 300.0
    fee_bps: float = DEFAULT_FEE_BPS
    slippage_ticks: float = DEFAULT_SLIPPAGE_TICKS

    # ------------------------------------------------------------------ helpers
    def _reference_price(self, proposal: OrderProposal, quote: Quote) -> float:
        if proposal.entry_type.value == "market":
            return quote.ask if proposal.side is Side.BUY else quote.bid
        if proposal.entry_price is None:
            raise ValueError("limit order requires entry_price")
        return proposal.entry_price

    def _loss_per_unit(self, proposal: OrderProposal, spec: ContractSpec, ref_price: float) -> float:
        return abs(ref_price - proposal.stop_price) * spec.point_value

    def _costs(self, qty: float, ref_price: float, spec: ContractSpec) -> float:
        notional = qty * ref_price * max(spec.point_value, 0.0)
        fees = notional * (self.fee_bps / 10_000.0)
        slippage = qty * spec.tick_size * self.slippage_ticks * max(spec.point_value, 0.0)
        return fees + slippage

    def _max_qty(self, per_unit_loss: float, budget_usd: float, spec: ContractSpec) -> float:
        if per_unit_loss <= 0:
            return 0.0
        raw = budget_usd / per_unit_loss
        steps = int(raw // spec.qty_step)
        qty = steps * spec.qty_step
        return max(qty, 0.0)

    # ---------------------------------------------------------------- evaluation
    def evaluate(
        self,
        proposal: OrderProposal,
        quote: Optional[Quote],
        spec: Optional[ContractSpec],
        account: AccountState,
        now: Optional[datetime] = None,
        recent_signatures: Iterable[str] = (),
    ) -> RiskDecision:
        now = ensure_utc(now or utcnow())
        reasons: list[str] = []

        if not self.config.paper_only:
            reasons.append("account_not_paper")
        if account.halted:
            reasons.append(f"kill_switch_tripped: {account.halt_reason}")

        if quote is None:
            return self._reject(reasons + ["missing_quote"], account)
        if quote.symbol != proposal.symbol:
            reasons.append("quote_symbol_mismatch")

        max_age = self.max_quote_age_seconds
        age = quote.age_seconds(now)
        if age > max_age:
            reasons.append(f"stale_market_data: {age:.0f}s > {max_age:.0f}s")

        if spec is None:
            reasons.append("missing_contract_spec")
        elif spec.symbol != proposal.symbol:
            reasons.append("contract_spec_symbol_mismatch")
        elif spec.instrument_type == "equity" and proposal.symbol in self.config.cfd_symbols:
            reasons.append("equity_spec_used_for_cfd")

        # duplicate-order guard
        sig = proposal.signature()
        if sig in set(recent_signatures):
            reasons.append("duplicate_order")
        if abs((now - proposal.created_at).total_seconds()) > self.duplicate_window_seconds:
            reasons.append("proposal_expired")

        # stop-loss direction and presence
        ref_price = self._reference_price(proposal, quote) if quote else None
        if ref_price is not None:
            if proposal.side is Side.BUY and proposal.stop_price >= ref_price:
                reasons.append("stop_not_below_entry")
            if proposal.side is Side.SELL and proposal.stop_price <= ref_price:
                reasons.append("stop_not_above_entry")

        # daily loss / consecutive loss
        daily_remaining = self.config.max_daily_loss_usd + min(account.realized_pnl_today_usd, 0.0)
        if account.realized_pnl_today_usd <= -self.config.max_daily_loss_usd:
            reasons.append("daily_loss_limit_reached")
            if spec is not None:
                return self._reject(reasons, account, planned_loss=0.0, costs=0.0, remaining=0.0, halt=True)
        if account.consecutive_losses >= self.config.max_consecutive_losses:
            reasons.append("consecutive_loss_limit_reached")
            if spec is not None:
                return self._reject(reasons, account, planned_loss=0.0, costs=0.0, remaining=daily_remaining, halt=True)

        if reasons or spec is None or ref_price is None:
            return self._reject(reasons, account, remaining=max(daily_remaining, 0.0))

        per_unit = self._loss_per_unit(proposal, spec, ref_price)
        if per_unit <= 0:
            return self._reject(reasons + ["zero_risk_distance"], account, remaining=max(0.0, daily_remaining))

        # Hard cap: never above config limit; also capped by equity fraction.
        budget = min(self.config.max_loss_per_trade_usd, account.equity_usd * self.config.max_risk_fraction)
        budget = min(budget, max(daily_remaining, 0.0))
        max_qty = self._max_qty(per_unit, budget, spec)
        if max_qty < spec.min_qty:
            return self._reject(
                reasons + ["max_qty_below_min_unit"],
                account,
                remaining=max(daily_remaining, 0.0),
            )

        planned_loss = per_unit * proposal.qty
        costs = self._costs(proposal.qty, ref_price, spec)

        if proposal.qty > max_qty:
            reasons.append(f"qty_exceeds_max: {proposal.qty} > {max_qty}")
        if planned_loss > self.config.max_loss_per_trade_usd + 1e-9:
            reasons.append(f"planned_loss_exceeds_cap: {planned_loss:.2f}")
        if planned_loss + costs > daily_remaining + 1e-9:
            reasons.append("daily_risk_budget_exceeded")

        if reasons:
            return self._reject(reasons, account, planned_loss=planned_loss, costs=costs, remaining=max(daily_remaining, 0.0))

        return RiskDecision(
            approved=True,
            reasons=(),
            max_qty=max_qty,
            planned_loss_usd=planned_loss,
            estimated_costs_usd=costs,
            daily_risk_remaining_usd=max(daily_remaining - (planned_loss + costs), 0.0),
            must_halt=False,
        )

    def _reject(
        self,
        reasons: list[str],
        account: AccountState,
        planned_loss: float = 0.0,
        costs: float = 0.0,
        remaining: float = 0.0,
        halt: bool = False,
    ) -> RiskDecision:
        return RiskDecision(
            approved=False,
            reasons=tuple(reasons),
            max_qty=0.0,
            planned_loss_usd=planned_loss,
            estimated_costs_usd=costs,
            daily_risk_remaining_usd=max(remaining, 0.0),
            must_halt=halt,
        )
