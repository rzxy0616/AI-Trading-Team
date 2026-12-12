from __future__ import annotations

import argparse
import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GAMMA_BASE = "https://gamma-api.polymarket.com"
DB_PATH = Path(os.getenv("POLYMARKET_DB", "polymarket/paper_trading.db"))
STARTING_CASH = 50.0
MIN_VOLUME_24H = 1000.0
MAX_MARKETS = 500
USER_AGENT = "AI-Trading-Team-PaperResearch/2.1"


@dataclass(frozen=True)
class Market:
    market_id: str
    question: str
    outcome: str
    token_id: str
    price: float
    volume_24h: float
    liquidity: float


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def fetch_markets(limit: int = MAX_MARKETS) -> list[dict[str, Any]]:
    """Read public Gamma market metadata only."""
    params = urlencode({
        "active": "true", "closed": "false",
        "limit": min(max(int(limit), 1), MAX_MARKETS),
        "order": "volume24hr", "ascending": "false",
    })
    request = Request(
        f"{GAMMA_BASE}/markets?{params}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list):
        raise ValueError("Unexpected Gamma API response: expected a list")
    return payload


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
            return decoded if isinstance(decoded, list) else []
        except json.JSONDecodeError:
            return []
    return []


def normalize_markets(rows: list[dict[str, Any]]) -> list[Market]:
    normalized: list[Market] = []
    for row in rows:
        outcomes = _as_list(row.get("outcomes"))
        prices = _as_list(row.get("outcomePrices"))
        token_ids = _as_list(row.get("clobTokenIds"))
        if len(outcomes) != 2 or len(prices) != 2 or len(token_ids) != 2:
            continue
        try:
            volume = float(row.get("volume24hr") or 0)
            liquidity = float(row.get("liquidity") or 0)
            price_values = [float(prices[0]), float(prices[1])]
        except (TypeError, ValueError):
            continue
        for index, outcome in enumerate(outcomes):
            price = price_values[index]
            if not 0.01 <= price <= 0.99:
                continue
            normalized.append(Market(
                market_id=str(row.get("id") or row.get("conditionId") or ""),
                question=str(row.get("question") or "Untitled market"),
                outcome=str(outcome), token_id=str(token_ids[index]), price=price,
                volume_24h=volume, liquidity=liquidity,
            ))
    return normalized


def initialize_db(path: Path = DB_PATH, starting_cash: float = STARTING_CASH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS account (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                starting_cash REAL NOT NULL, cash REAL NOT NULL, created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS market_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT, captured_at TEXT NOT NULL,
                market_id TEXT NOT NULL, token_id TEXT NOT NULL, question TEXT NOT NULL,
                outcome TEXT NOT NULL, price REAL NOT NULL, volume_24h REAL NOT NULL,
                liquidity REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS paper_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
                token_id TEXT NOT NULL, question TEXT NOT NULL, outcome TEXT NOT NULL,
                side TEXT NOT NULL CHECK (side IN ('BUY', 'SELL')), price REAL NOT NULL,
                notional REAL NOT NULL, status TEXT NOT NULL CHECK (status = 'SIMULATED_ONLY')
            )
        """)
        conn.execute(
            "INSERT OR IGNORE INTO account(id, starting_cash, cash, created_at) VALUES(1, ?, ?, ?)",
            (starting_cash, starting_cash, utc_now()),
        )


def save_snapshot(markets: list[Market], path: Path = DB_PATH) -> None:
    now = utc_now()
    with sqlite3.connect(path) as conn:
        conn.executemany("""
            INSERT INTO market_snapshots(
                captured_at, market_id, token_id, question, outcome, price, volume_24h, liquidity
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            (now, m.market_id, m.token_id, m.question, m.outcome, m.price, m.volume_24h, m.liquidity)
            for m in markets
        ])


def account_summary(path: Path = DB_PATH) -> dict[str, float]:
    with sqlite3.connect(path) as conn:
        row = conn.execute("SELECT starting_cash, cash FROM account WHERE id=1").fetchone()
        orders = conn.execute("SELECT COUNT(*) FROM paper_orders").fetchone()[0]
    if row is None:
        raise RuntimeError("Paper account is not initialized")
    return {"starting_cash": float(row[0]), "cash": float(row[1]), "simulated_orders": int(orders)}


def run_scan(limit: int = MAX_MARKETS, path: Path = DB_PATH) -> dict[str, Any]:
    initialize_db(path)
    raw = fetch_markets(limit)
    markets = normalize_markets(raw)
    liquid = [m for m in markets if m.volume_24h >= MIN_VOLUME_24H]
    liquid.sort(key=lambda m: (m.volume_24h, m.liquidity), reverse=True)
    save_snapshot(liquid, path)

    # Independent ODDS evidence is optional but fail-closed: market quotes alone
    # never become an independent forecast.
    from polymarket.odds_engine import analyze_independent_probability
    evidence_path = Path(os.getenv("ODDS_EVIDENCE_FILE", "polymarket/odds_evidence.json"))
    try:
        evidence_payload = json.loads(evidence_path.read_text(encoding="utf-8")) if evidence_path.exists() else {}
    except (OSError, json.JSONDecodeError):
        evidence_payload = {}
    odds_by_token = {
        market.token_id: analyze_independent_probability(
            evidence_payload.get(market.token_id, []), market.price
        )
        for market in liquid
    }

    # The simulator runs after the new snapshot is persisted. It can only write to
    # the isolated paper ledger; it has no wallet, signing or live-order client.
    from polymarket.simulator import run_paper_cycle, write_dashboard
    ledger = run_paper_cycle(liquid, path, odds_by_token=odds_by_token)

    dashboard_markets = []
    with sqlite3.connect(path) as conn:
        for market in liquid[:100]:
            history = conn.execute(
                "SELECT price FROM market_snapshots WHERE token_id=? ORDER BY id DESC LIMIT 3",
                (market.token_id,),
            ).fetchall()
            series = [float(row[0]) for row in reversed(history)]
            candidate = (
                len(series) == 3 and series[0] < series[1] < series[2]
                and series[-1] - series[0] >= 0.02
                and market.liquidity >= 1000 and market.price not in (0.01, 0.99)
            )
            dashboard_markets.append({
                "market_id": market.market_id, "token_id": market.token_id,
                "question": market.question, "outcome": market.outcome,
                "market_price": round(market.price, 4),
                "volume_24h": round(market.volume_24h, 2),
                "liquidity": round(market.liquidity, 2),
                "odds": odds_by_token.get(market.token_id, {}),
                "decision": "ODDS_AND_MOMENTUM_CANDIDATE" if (
                    candidate and odds_by_token.get(market.token_id, {}).get("status") == "READY"
                    and (odds_by_token.get(market.token_id, {}).get("edge") or 0) >= 0.03
                ) else "WATCH_ONLY",
            })

    report = {
        "mode": "PAPER_ONLY",
        "timestamp": utc_now(),
        "markets_received": len(raw),
        "binary_outcomes_normalized": len(markets),
        "liquid_outcomes_saved": len(liquid),
        "simulated_orders_this_run": len(ledger["actions"]),
        "account": ledger["account"],
        "markets": dashboard_markets,
        "top_markets": dashboard_markets[:10],
        "safety": {
            "live_trading_enabled": False, "wallet_connected": False,
            "private_keys_required": False, "automatic_real_orders_enabled": False,
        },
        "note": "Paper simulation requires two fresh independent ODDS evidence sources plus momentum; without them it fails closed. No profitability claim.",
    }
    write_dashboard(report, ledger)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Polymarket public-data scanner and paper simulator")
    parser.add_argument("--limit", type=int, default=MAX_MARKETS)
    args = parser.parse_args()
    try:
        report = run_scan(args.limit)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (URLError, TimeoutError, ValueError, sqlite3.Error) as exc:
        print(json.dumps({
            "mode": "PAPER_ONLY", "timestamp": utc_now(), "error": str(exc),
            "safety": {"live_trading_enabled": False, "automatic_real_orders_enabled": False},
        }, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
