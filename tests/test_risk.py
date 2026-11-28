from datetime import timedelta

import pytest

from ai_trading_team.config import load_config
from ai_trading_team.models import ContractSpec, OrderType, Side
from ai_trading_team.risk import RiskEngine
from ai_trading_team.state import AccountState, KillSwitch

from conftest import NOW, make_proposal, make_quote, make_spec


@pytest.fixture
def engine():
    return RiskEngine(load_config(), max_quote_age_seconds=60, duplicate_window_seconds=300)


@pytest.fixture
def account():
    return AccountState(starting_balance_usd=3000.0)


def test_sane_order_is_approved_within_cap(engine, account):
    proposal = make_proposal(qty=4, stop=119.20)  # 0.82 USD/unit * 4 ≈ 3.28 USD
    decision = engine.evaluate(proposal, make_quote(), make_spec(), account, now=NOW)
    assert decision.approved, decision.reasons
    assert decision.max_qty >= 4
    assert decision.planned_loss_usd <= 15.0


def test_per_trade_loss_cap_rejects_oversized_order(engine, account):
    proposal = make_proposal(qty=30, stop=118.60)  # ~42 USD risk
    decision = engine.evaluate(proposal, make_quote(), make_spec(), account, now=NOW)
    assert not decision.approved
    assert any("qty_exceeds_max" in r or "planned_loss_exceeds_cap" in r for r in decision.reasons)


def test_max_qty_respects_both_absolute_and_fractional_caps(engine, account):
    decision = engine.evaluate(make_proposal(qty=1, stop=110.00), make_quote(), make_spec(), account, now=NOW)
    # risk fraction 0.5% of 3000 = 15 USD == absolute cap, 10.02 USD risk per unit
    assert decision.max_qty == 1
    assert decision.approved


def test_stale_quote_is_blocked(engine, account):
    quote = make_quote(age_s=90)
    decision = engine.evaluate(make_proposal(), quote, make_spec(), account, now=NOW)
    assert not decision.approved
    assert any("stale_market_data" in r for r in decision.reasons)


def test_missing_contract_spec_is_blocked(engine, account):
    decision = engine.evaluate(make_proposal(), make_quote(), None, account, now=NOW)
    assert not decision.approved
    assert "missing_contract_spec" in decision.reasons


def test_stop_on_wrong_side_is_blocked(engine, account):
    # BUY with a stop above entry
    decision = engine.evaluate(make_proposal(stop=122.00), make_quote(), make_spec(), account, now=NOW)
    assert not decision.approved
    assert "stop_not_below_entry" in decision.reasons


def test_duplicate_signature_is_blocked(engine, account):
    proposal = make_proposal()
    decision = engine.evaluate(proposal, make_quote(), make_spec(), account, now=NOW, recent_signatures=[proposal.signature()])
    assert not decision.approved
    assert "duplicate_order" in decision.reasons


def test_expired_proposal_is_blocked(engine, account):
    proposal = make_proposal()
    late = NOW + timedelta(seconds=600)
    decision = engine.evaluate(proposal, make_quote(age_s=1), make_spec(), account, now=late)
    assert not decision.approved
    assert "proposal_expired" in decision.reasons


def test_daily_loss_limit_trips_kill_switch(engine, account):
    account.realized_pnl_today_usd = -95.0
    decision = engine.evaluate(make_proposal(), make_quote(), make_spec(), account, now=NOW)
    assert not decision.approved
    assert decision.must_halt
    assert "daily_loss_limit_reached" in decision.reasons


def test_consecutive_losses_trip_kill_switch(engine, account):
    account.consecutive_losses = 3
    decision = engine.evaluate(make_proposal(), make_quote(), make_spec(), account, now=NOW)
    assert not decision.approved
    assert decision.must_halt


def test_kill_switch_requires_explicit_user_restart(account):
    switch = KillSwitch(account)
    switch.trip("test")
    assert switch.is_tripped
    with pytest.raises(PermissionError):
        switch.manual_restart("coordinator", "let me trade again")
    switch.manual_restart("user", "reviewed positions manually")
    assert not switch.is_tripped
    assert switch.restart_events[-1]["previous_halt_reason"] == "test"


def test_xauusd_rejects_equity_style_spec(engine, account):
    from ai_trading_team.specs import equity_spec

    quote = make_quote(symbol="XAUUSD", bid=2650.00, ask=2650.40)
    proposal = make_proposal(symbol="XAUUSD", qty=1, entry=2650.40, stop=2648.00, target=2656.00)

    decision_with_equity_spec = engine.evaluate(proposal, quote, equity_spec("XAUUSD"), account, now=NOW)
    assert not decision_with_equity_spec.approved
    assert "equity_spec_used_for_cfd" in decision_with_equity_spec.reasons

    decision_without_spec = engine.evaluate(proposal, quote, None, account, now=NOW)
    assert not decision_without_spec.approved
    assert "missing_contract_spec" in decision_without_spec.reasons
