from dataclasses import dataclass
import inspect

from polymarket.paper_team import initialize_db, save_snapshot
from polymarket.simulator import run_paper_cycle


@dataclass
class M:
    market_id: str = "m1"
    question: str = "Example event?"
    outcome: str = "Yes"
    token_id: str = "t1"
    price: float = 0.53
    volume_24h: float = 10000
    liquidity: float = 5000


def test_three_snapshots_create_only_simulated_buy(tmp_path):
    db = tmp_path / "paper.db"
    initialize_db(db, 50.0)
    for price in (0.50, 0.51, 0.53):
        save_snapshot([M(price=price)], db)
    odds = {"t1": {"status": "READY", "edge": 0.05}}
    ledger = run_paper_cycle([M()], db, odds_by_token=odds)
    assert ledger["account"]["starting_cash"] == 50.0
    assert ledger["account"]["simulated_fills"] == 1
    assert len(ledger["positions"]) == 1
    assert ledger["positions"][0]["outcome"] == "Yes"
    assert ledger["account"]["cash"] < 50.0
    assert ledger["trades"][0]["status"] == "SIMULATED_ONLY"


def test_insufficient_history_does_not_trade(tmp_path):
    db = tmp_path / "paper.db"
    initialize_db(db, 50.0)
    ledger = run_paper_cycle([M()], db)
    assert ledger["account"]["simulated_fills"] == 0
    assert ledger["positions"] == []


def test_low_liquidity_does_not_trade(tmp_path):
    db = tmp_path / "paper.db"
    initialize_db(db, 50.0)
    for price in (0.50, 0.51, 0.53):
        save_snapshot([M(price=price, liquidity=100)], db)
    ledger = run_paper_cycle([M(liquidity=100)], db)
    assert ledger["account"]["simulated_fills"] == 0


def test_module_contains_no_live_order_client():
    import polymarket.simulator as simulator
    source = inspect.getsource(simulator)
    assert "py_clob_client" not in source.lower()
    assert "create_order" not in source.lower()
    assert "private_key" not in source.lower()
