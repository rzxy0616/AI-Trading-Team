import pytest

from ai_trading_team.agents.base import AgentError
from ai_trading_team.agents.coordinator import Coordinator
from ai_trading_team.config import load_config
from ai_trading_team.journal import Journal
from ai_trading_team.models import OrderType, Side, UserApproval
from ai_trading_team.pipeline import TradingPipeline
from ai_trading_team.specs import ContractRegistry, equity_spec
from ai_trading_team.state import AccountState

from conftest import NOW, make_bars, make_proposal, make_quote


@pytest.fixture
def pipeline(tmp_path):
    config = load_config()
    registry = ContractRegistry({s: equity_spec(s) for s in config.symbols if s != "XAUUSD"})
    return TradingPipeline(
        config=config,
        account=AccountState(),
        registry=registry,
        journal=Journal(path=tmp_path / "journal.jsonl"),
    )


def test_scan_cycle_logs_scout_report(pipeline):
    report = pipeline.scan({"NVDA": make_quote()}, {"NVDA": {"1m": make_bars()}}, now=NOW)
    assert report.agent == "scout"
    assert pipeline.journal.entries()[-1]["kind"] == "report:scout"


def test_approval_request_contains_the_seven_mandatory_fields(pipeline):
    proposal = make_proposal(qty=2, stop=119.50)
    request, shield_report = pipeline.request_approval(proposal, make_quote(), now=NOW)
    assert request is not None
    text = request.render()
    for field in ("1. Instrument", "2. Direction", "3. Entry", "4. Quantity", "5. Stop-loss", "6. Max estimated loss", "7. Shield decision"):
        assert field in text
    assert request.paper_account_id.startswith("paper-")
    assert request.order_signature == proposal.signature()
    assert shield_report.payload["approved"] is True


def test_rejected_order_never_produces_an_approval_request(pipeline):
    proposal = make_proposal(qty=40, stop=118.00)
    request, shield_report = pipeline.request_approval(proposal, make_quote(), now=NOW)
    assert request is None
    assert shield_report.payload["approved"] is False
    assert pipeline.journal.entries()[-1]["kind"] == "rejection"


def test_end_to_end_approved_execution(pipeline):
    proposal = make_proposal(qty=2, stop=119.50)
    request, _ = pipeline.request_approval(proposal, make_quote(), now=NOW)
    assert request is not None
    approval = UserApproval.for_proposal(proposal, approved_by="user", note="ok")
    report = pipeline.execute_approved(proposal, approval, make_quote(), now=NOW)
    assert report.agent == "pilot"
    assert pipeline.account.positions["NVDA"].qty == 2
    assert pipeline.journal.verify()


def test_proposal_change_after_approval_is_refused(pipeline):
    proposal = make_proposal(qty=2, stop=119.50)
    approval = UserApproval.for_proposal(proposal, approved_by="user")
    changed = make_proposal(qty=1, stop=119.50)
    from ai_trading_team.agents.pilot import ExecutionBlocked

    with pytest.raises(ExecutionBlocked):
        pipeline.execute_approved(changed, approval, make_quote(), now=NOW)


def test_coordinator_presents_exactly_one_decision():
    coordinator = Coordinator(paper_account_id="paper-sim-001")
    assert coordinator.require_decision(["approve or skip"]) == "approve or skip"
    with pytest.raises(AgentError):
        coordinator.require_decision(["approve", "skip"])


def test_daily_summary_surfaces_halt_state(pipeline):
    pipeline.account.halted = True
    pipeline.account.halt_reason = "daily_loss_limit_reached"
    report = pipeline.summary([])
    assert "HALTED" in report.summary
    assert report.payload["halt_reason"] == "daily_loss_limit_reached"


def test_symbol_outside_registry_is_rejected(pipeline):
    proposal = make_proposal(symbol="XAUUSD", qty=1, stop=2640.00)
    quote = make_quote(symbol="XAUUSD", bid=2650.0, ask=2650.4)
    request, shield_report = pipeline.request_approval(proposal, quote, now=NOW)
    assert request is None
    assert "missing_contract_spec" in shield_report.payload["reasons"]
