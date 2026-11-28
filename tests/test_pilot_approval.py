from datetime import timedelta

import pytest

from ai_trading_team.broker import PaperBroker
from ai_trading_team.config import load_config
from ai_trading_team.journal import Journal
from ai_trading_team.models import Side, UserApproval
from ai_trading_team.agents.pilot import ExecutionBlocked, Pilot
from ai_trading_team.risk import RiskEngine
from ai_trading_team.state import AccountState

from conftest import NOW, approve, make_proposal, make_quote, make_spec


@pytest.fixture
def setup(tmp_path):
    config = load_config()
    account = AccountState()
    broker = PaperBroker()
    journal = Journal(path=tmp_path / "journal.jsonl")
    pilot = Pilot(broker, journal, max_quote_age_seconds=60)
    engine = RiskEngine(config)
    proposal = make_proposal(qty=2, stop=119.00)
    quote = make_quote()
    spec = make_spec()
    decision = engine.evaluate(proposal, quote, spec, account, now=NOW)
    return account, broker, journal, pilot, proposal, quote, spec, decision


def test_without_user_approval_nothing_is_submitted(setup):
    account, broker, journal, pilot, proposal, quote, spec, decision = setup
    with pytest.raises(ExecutionBlocked, match="user approval"):
        pilot.execute(proposal, decision, None, quote, spec, account, now=NOW)
    assert broker.fills == []
    assert len(journal) == 0


def test_coordinator_approval_is_not_user_approval(setup):
    account, broker, journal, pilot, proposal, quote, spec, decision = setup
    fake = UserApproval(order_signature=proposal.signature(), approved_by="coordinator", approved_at=NOW)
    with pytest.raises(ExecutionBlocked):
        pilot.execute(proposal, decision, fake, quote, spec, account, now=NOW)
    assert broker.fills == []


def test_approval_is_bound_to_exact_order(setup):
    account, broker, journal, pilot, proposal, quote, spec, decision = setup
    approval = approve(proposal)
    changed = make_proposal(qty=3, stop=119.00)  # different quantity after approval
    with pytest.raises(ExecutionBlocked, match="user approval"):
        pilot.execute(changed, decision, approval, quote, spec, account, now=NOW)


def test_shield_rejection_blocks_execution(setup):
    account, broker, journal, pilot, proposal, quote, spec, decision = setup
    from ai_trading_team.models import RiskDecision

    rejected = RiskDecision(False, ("stale_market_data",), 0.0, 0.0, 0.0, 0.0)
    with pytest.raises(ExecutionBlocked, match="shield"):
        pilot.execute(proposal, rejected, approve(proposal), quote, spec, account, now=NOW)


def test_happy_path_fill_is_recorded_and_chained(setup):
    account, broker, journal, pilot, proposal, quote, spec, decision = setup
    fill = pilot.execute(proposal, decision, approve(proposal), quote, spec, account, now=NOW)
    assert fill.symbol == "NVDA"
    assert fill.qty == 2
    assert fill.fees_usd > 0
    assert journal.verify()
    kinds = [e["kind"] for e in journal.entries()]
    assert kinds == ["fill"]
    assert account.positions["NVDA"].qty == 2


def test_duplicate_execution_is_refused(setup):
    account, broker, journal, pilot, proposal, quote, spec, decision = setup
    approval = approve(proposal)
    pilot.execute(proposal, decision, approval, quote, spec, account, now=NOW)
    with pytest.raises(ExecutionBlocked, match="duplicate"):
        pilot.execute(proposal, decision, approval, quote, spec, account, now=NOW)


def test_stale_quote_blocks_execution(setup):
    account, broker, journal, pilot, proposal, quote, spec, decision = setup
    stale = make_quote(age_s=120)
    with pytest.raises(ExecutionBlocked, match="stale"):
        pilot.execute(proposal, decision, approve(proposal), stale, spec, account, now=NOW)


def test_tripped_kill_switch_blocks_everything(setup):
    account, broker, journal, pilot, proposal, quote, spec, decision = setup
    account.halted = True
    account.halt_reason = "daily_loss_limit_reached"
    with pytest.raises(ExecutionBlocked, match="kill switch"):
        pilot.execute(proposal, decision, approve(proposal), quote, spec, account, now=NOW)


def test_journal_detects_tampering(tmp_path):
    journal = Journal(path=tmp_path / "j.jsonl")
    journal.record("fill", {"symbol": "NVDA"})
    journal.record("report:shield", {"approved": False})
    assert journal.verify()
    lines = (tmp_path / "j.jsonl").read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace("NVDA", "TSLA")
    (tmp_path / "j.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    reloaded = Journal(path=tmp_path / "j.jsonl")
    assert not reloaded.verify()


def test_paper_broker_has_no_live_path():
    import inspect

    from ai_trading_team import broker

    source = inspect.getsource(broker)
    for forbidden in ("api_key", "Binance", "broker_api", "live_endpoint"):
        assert forbidden not in source
