"""Offline demo of one full cycle: Scout -> Shield -> user approval -> Pilot -> Journal.

Uses synthetic data so it runs without network access. It never touches a live
account: the only broker in this repository is the paper broker.
"""

from __future__ import annotations

import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ai_trading_team.config import load_config  # noqa: E402
from ai_trading_team.journal import Journal  # noqa: E402
from ai_trading_team.models import Bar, OrderProposal, OrderType, Quote, Side, UserApproval  # noqa: E402
from ai_trading_team.pipeline import TradingPipeline  # noqa: E402
from ai_trading_team.specs import ContractRegistry, equity_spec  # noqa: E402
from ai_trading_team.state import AccountState  # noqa: E402


def synthetic_bars(symbol: str, now: datetime, n: int = 40, drift: float = 0.35) -> list[Bar]:
    bars = []
    price = 118.0
    for i in range(n):
        ts = now - timedelta(minutes=n - i)
        close = price + i * drift + math.sin(i / 3.0) * 0.05
        bars.append(Bar(symbol, "1m", close - 0.05, close + 0.08, close - 0.10, close, 1200.0 + i * 10, ts))
    return bars


def main() -> int:
    now = datetime.now(timezone.utc)
    config = load_config()
    registry = ContractRegistry({s: equity_spec(s) for s in config.symbols if s != "XAUUSD"})
    account = AccountState()

    with TemporaryDirectory() as tmp:
        journal = Journal(path=Path(tmp) / "journal.jsonl")
        pipeline = TradingPipeline(config=config, account=account, registry=registry, journal=journal)

        bars = {s: {"1m": synthetic_bars(s, now)} for s in config.symbols if s != "XAUUSD"}
        quotes = {
            s: Quote(s, bid=128.00 + i, ask=128.02 + i, timestamp=now - timedelta(seconds=2), source="synthetic-demo")
            for i, s in enumerate(config.watchlist)
        }

        scout = pipeline.scan(quotes, bars, now=now)
        print("SCOUT :", scout.summary)
        candidates = [s for s in scout.payload["setups"] if s["status"] == "CANDIDATE"]
        if not candidates:
            print("no candidate setups; nothing to propose")
            return 0

        symbol = candidates[0]["symbol"]
        quote = quotes[symbol]
        proposal = OrderProposal(
            symbol=symbol,
            side=Side.BUY,
            qty=2,
            entry_type=OrderType.MARKET,
            entry_price=None,
            stop_price=round(quote.ask - 0.8, 2),
            target_price=round(quote.ask + 1.6, 2),
            setup_id=f"{symbol}-breakout-{now:%H%M}",
            created_at=now,
        )

        request, shield = pipeline.request_approval(proposal, quote, now=now)
        print("SHIELD:", shield.summary)
        if request is None:
            print("order rejected; no approval requested")
            return 0

        print("\nCOORDINATOR — approval request\n" + request.render())
        print("\n[Simulating the user's explicit approval for this exact order]")
        approval = UserApproval.for_proposal(proposal, approved_by="user", note="demo approval")
        pilot = pipeline.execute_approved(proposal, approval, quote, now=now)
        print("\nPILOT  :", pilot.summary)
        print("JOURNAL:", pipeline.summary([scout, shield, pilot]).summary)
        print("positions:", {k: (v.qty, round(v.avg_price, 2)) for k, v in account.positions.items()})
        print("journal chain verified:", journal.verify())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
