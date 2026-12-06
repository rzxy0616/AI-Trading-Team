import json
import sqlite3

from polymarket.paper_team import (
    Market,
    account_summary,
    initialize_db,
    normalize_markets,
    save_snapshot,
)


def test_normalize_binary_market_with_json_strings():
    rows = [{
        "id": "m-1",
        "question": "Will it happen?",
        "outcomes": '["Yes", "No"]',
        "outcomePrices": '["0.62", "0.38"]',
        "clobTokenIds": '["token-yes", "token-no"]',
        "volume24hr": "12000",
        "liquidity": "5000",
    }]
    result = normalize_markets(rows)
    assert len(result) == 2
    assert result[0].outcome == "Yes"
    assert result[0].price == 0.62
    assert result[1].token_id == "token-no"


def test_skip_non_binary_and_invalid_prices():
    rows = [
        {"outcomes": '["A", "B", "C"]', "outcomePrices": "[0.2,0.3,0.5]", "clobTokenIds": '["1","2","3"]'},
        {"outcomes": '["Yes","No"]', "outcomePrices": '["bad","0.5"]', "clobTokenIds": '["1","2"]'},
    ]
    assert normalize_markets(rows) == []


def test_paper_account_initializes_once_and_snapshots(tmp_path):
    db = tmp_path / "paper.db"
    initialize_db(db, 50.0)
    initialize_db(db, 999.0)
    markets = [Market("m", "Question", "Yes", "t", 0.4, 2000, 900)]
    save_snapshot(markets, db)
    summary = account_summary(db)
    assert summary == {"starting_cash": 50.0, "cash": 50.0, "simulated_orders": 0}
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM market_snapshots").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM paper_orders").fetchone()[0] == 0
