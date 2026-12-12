from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STARTING_CASH = 50.0
MAX_POSITION_FRACTION = 0.06
MAX_OPEN_POSITIONS = 2
MIN_NOTIONAL = 1.0
MIN_LIQUIDITY = 1000.0
MIN_VOLUME_24H = 1000.0
ENTRY_MOMENTUM = 0.02
TAKE_PROFIT = 0.08
STOP_LOSS = 0.05
FEE_RATE = 0.002
SLIPPAGE_RATE = 0.003
MAX_DRAWDOWN = 0.10


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS paper_positions (
            token_id TEXT PRIMARY KEY, market_id TEXT NOT NULL, question TEXT NOT NULL,
            outcome TEXT NOT NULL, quantity REAL NOT NULL, entry_price REAL NOT NULL,
            entry_notional REAL NOT NULL, entry_fee REAL NOT NULL, opened_at TEXT NOT NULL,
            stop_price REAL NOT NULL, take_profit_price REAL NOT NULL, last_price REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS paper_fills (
            id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, market_id TEXT NOT NULL,
            token_id TEXT NOT NULL, question TEXT NOT NULL, outcome TEXT NOT NULL,
            side TEXT NOT NULL CHECK(side IN ('BUY', 'SELL')), quantity REAL NOT NULL,
            price REAL NOT NULL, notional REAL NOT NULL, fee REAL NOT NULL,
            realized_pnl REAL NOT NULL DEFAULT 0, reason TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status = 'SIMULATED_ONLY')
        );
        CREATE TABLE IF NOT EXISTS paper_performance (
            id INTEGER PRIMARY KEY CHECK(id = 1), realized_pnl REAL NOT NULL DEFAULT 0,
            wins INTEGER NOT NULL DEFAULT 0, losses INTEGER NOT NULL DEFAULT 0,
            halted INTEGER NOT NULL DEFAULT 0, halt_reason TEXT NOT NULL DEFAULT ''
        );
        INSERT OR IGNORE INTO paper_performance(id) VALUES(1);
        """
    )


def _market_map(markets: list[Any]) -> dict[str, Any]:
    return {str(m.token_id): m for m in markets if getattr(m, "token_id", None)}


def _equity(conn: sqlite3.Connection, cash: float, prices: dict[str, float]) -> tuple[float, float]:
    positions = conn.execute("SELECT token_id, quantity, entry_notional, entry_fee, last_price FROM paper_positions").fetchall()
    market_value = 0.0
    unrealized = 0.0
    for p in positions:
        price = prices.get(p["token_id"], float(p["last_price"]))
        proceeds = p["quantity"] * price * (1 - SLIPPAGE_RATE)
        exit_fee = proceeds * FEE_RATE
        market_value += p["quantity"] * price
        unrealized += proceeds - exit_fee - p["entry_notional"] - p["entry_fee"]
    return cash + market_value, unrealized


def run_paper_cycle(markets: list[Any], path: Path, odds_by_token: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Auditable paper fills only. This module has no wallet or live-order integration."""
    from polymarket.paper_team import initialize_db

    initialize_db(path, STARTING_CASH)
    now = _now()
    by_token = _market_map(markets)
    odds_by_token = odds_by_token or {}
    prices = {token: float(m.price) for token, m in by_token.items()}
    actions: list[str] = []

    with _connect(path) as conn:
        _ensure_tables(conn)
        account = conn.execute("SELECT starting_cash, cash FROM account WHERE id=1").fetchone()
        starting_cash, cash = float(account["starting_cash"]), float(account["cash"])

        # Manage exits before considering new entries.
        positions = conn.execute("SELECT * FROM paper_positions ORDER BY opened_at").fetchall()
        for pos in positions:
            market = by_token.get(pos["token_id"])
            if market is None:
                continue
            mid = float(market.price)
            conn.execute("UPDATE paper_positions SET last_price=? WHERE token_id=?", (mid, pos["token_id"]))
            reason = "TAKE_PROFIT" if mid >= float(pos["take_profit_price"]) else (
                "STOP_LOSS" if mid <= float(pos["stop_price"]) else None
            )
            if reason is None:
                continue
            fill_price = max(0.001, mid * (1 - SLIPPAGE_RATE))
            quantity = float(pos["quantity"])
            proceeds = quantity * fill_price
            fee = proceeds * FEE_RATE
            realized = proceeds - fee - float(pos["entry_notional"]) - float(pos["entry_fee"])
            cash += proceeds - fee
            conn.execute(
                "INSERT INTO paper_orders(created_at,token_id,question,outcome,side,price,notional,status) VALUES(?,?,?,?,?,?,?,'SIMULATED_ONLY')",
                (now, pos["token_id"], pos["question"], pos["outcome"], "SELL", fill_price, proceeds),
            )
            conn.execute(
                "INSERT INTO paper_fills(timestamp,market_id,token_id,question,outcome,side,quantity,price,notional,fee,realized_pnl,reason,status) VALUES(?,?,?,?,?,'SELL',?,?,?,?,?,?, 'SIMULATED_ONLY')",
                (now, pos["market_id"], pos["token_id"], pos["question"], pos["outcome"],
                 quantity, fill_price, proceeds, fee, realized, reason),
            )
            conn.execute("DELETE FROM paper_positions WHERE token_id=?", (pos["token_id"],))
            conn.execute(
                "UPDATE paper_performance SET realized_pnl=realized_pnl+?, wins=wins+?, losses=losses+? WHERE id=1",
                (realized, int(realized > 0), int(realized <= 0)),
            )
            actions.append("{}: {} / {}，模拟平仓盈亏 USD {:.4f}".format(reason, pos["question"], pos["outcome"], realized))

        equity, _ = _equity(conn, cash, prices)
        perf = conn.execute("SELECT * FROM paper_performance WHERE id=1").fetchone()
        if not perf["halted"] and equity <= starting_cash * (1 - MAX_DRAWDOWN):
            conn.execute(
                "UPDATE paper_performance SET halted=1, halt_reason=? WHERE id=1",
                ("Equity drawdown reached {:.0%}".format(MAX_DRAWDOWN),),
            )
            actions.append("风险熔断：净值触及初始本金的 90%，停止新开仓。")
        perf = conn.execute("SELECT * FROM paper_performance WHERE id=1").fetchone()
        open_rows = conn.execute("SELECT token_id FROM paper_positions").fetchall()
        open_tokens = {r["token_id"] for r in open_rows}
        open_count = len(open_tokens)

        # Entries require three persisted snapshots and a transparent upward-momentum rule.
        if not perf["halted"] and cash > MIN_NOTIONAL and open_count < MAX_OPEN_POSITIONS:
            for token, market in by_token.items():
                if token in open_tokens or open_count >= MAX_OPEN_POSITIONS:
                    continue
                odds = odds_by_token.get(token, {})
                if odds.get("status") != "READY" or float(odds.get("edge") or 0) < 0.03:
                    continue
                if float(market.liquidity) < MIN_LIQUIDITY or float(market.volume_24h) < MIN_VOLUME_24H:
                    continue
                if not 0.05 <= float(market.price) <= 0.95:
                    continue
                history = conn.execute(
                    "SELECT price FROM market_snapshots WHERE token_id=? ORDER BY id DESC LIMIT 3", (token,)
                ).fetchall()
                series = [float(r["price"]) for r in reversed(history)]
                if len(series) < 3 or not (series[0] < series[1] < series[2]):
                    continue
                if series[-1] - series[0] < ENTRY_MOMENTUM:
                    continue
                notional = min(starting_cash * MAX_POSITION_FRACTION, cash / (1 + FEE_RATE))
                if notional < MIN_NOTIONAL:
                    break
                fill_price = min(0.999, float(market.price) * (1 + SLIPPAGE_RATE))
                fee = notional * FEE_RATE
                quantity = notional / fill_price
                if cash < notional + fee:
                    continue
                cash -= notional + fee
                conn.execute(
                    "INSERT INTO paper_positions(token_id,market_id,question,outcome,quantity,entry_price,entry_notional,entry_fee,opened_at,stop_price,take_profit_price,last_price) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (token, market.market_id, market.question, market.outcome, quantity, fill_price,
                     notional, fee, now, fill_price * (1 - STOP_LOSS),
                     min(0.999, fill_price * (1 + TAKE_PROFIT)), float(market.price)),
                )
                conn.execute(
                    "INSERT INTO paper_orders(created_at,token_id,question,outcome,side,price,notional,status) VALUES(?,?,?,?, 'BUY',?,?, 'SIMULATED_ONLY')",
                    (now, token, market.question, market.outcome, fill_price, notional),
                )
                conn.execute(
                    "INSERT INTO paper_fills(timestamp,market_id,token_id,question,outcome,side,quantity,price,notional,fee,realized_pnl,reason,status) VALUES(?,?,?,?,?,'BUY',?,?,?,?,0,'MOMENTUM_ENTRY','SIMULATED_ONLY')",
                    (now, market.market_id, token, market.question, market.outcome,
                     quantity, fill_price, notional, fee),
                )
                open_tokens.add(token)
                open_count += 1
                actions.append("模拟买入：{} / {}，金额 USD {:.2f}".format(market.question, market.outcome, notional))

        conn.execute("UPDATE account SET cash=? WHERE id=1", (cash,))
        equity, unrealized = _equity(conn, cash, prices)
        perf = conn.execute("SELECT * FROM paper_performance WHERE id=1").fetchone()
        wins, losses = int(perf["wins"]), int(perf["losses"])
        total_closed = wins + losses
        positions_out = []
        for p in conn.execute("SELECT * FROM paper_positions ORDER BY opened_at"):
            current = prices.get(p["token_id"], float(p["last_price"]))
            liquidation = float(p["quantity"]) * current * (1 - SLIPPAGE_RATE)
            exit_fee = liquidation * FEE_RATE
            pnl = liquidation - exit_fee - float(p["entry_notional"]) - float(p["entry_fee"])
            positions_out.append({
                "token_id": p["token_id"], "market_id": p["market_id"],
                "question": p["question"], "outcome": p["outcome"],
                "quantity": round(float(p["quantity"]), 6),
                "entry_price": round(float(p["entry_price"]), 5),
                "current_price": round(current, 5), "unrealized_pnl": round(pnl, 4),
                "stop_price": round(float(p["stop_price"]), 5),
                "take_profit_price": round(float(p["take_profit_price"]), 5),
                "opened_at": p["opened_at"],
            })
        fills = [dict(r) for r in conn.execute(
            "SELECT timestamp,question,outcome,side,quantity,price,notional,fee,realized_pnl,reason,status FROM paper_fills ORDER BY id DESC LIMIT 100"
        )]
        account_out = {
            "starting_cash": round(starting_cash, 2), "cash": round(cash, 4),
            "realized_pnl": round(float(perf["realized_pnl"]), 4),
            "unrealized_pnl": round(unrealized, 4), "equity": round(equity, 4),
            "total_pnl": round(equity - starting_cash, 4),
            "win_rate": round(wins / total_closed, 4) if total_closed else 0.0,
            "closed_trades": total_closed,
            "simulated_fills": int(conn.execute("SELECT COUNT(*) FROM paper_fills").fetchone()[0]),
            "halted": bool(perf["halted"]), "halt_reason": perf["halt_reason"],
        }

    return {"account": account_out, "positions": positions_out, "trades": fills, "actions": actions}


def write_dashboard(scan_report: dict[str, Any], ledger: dict[str, Any], data_dir: Path = Path("docs/data")) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    timestamp = scan_report["timestamp"]
    logs = [
        {"timestamp": timestamp, "message": "SCOUT：扫描 {} 个公开市场，筛选 {} 个流动性合格结果。".format(scan_report["markets_received"], scan_report["liquid_outcomes_saved"])},
        {"timestamp": timestamp, "message": "ODDS：展示市场隐含概率，不冒充独立预测概率。"},
        {"timestamp": timestamp, "message": "SENTIMENT：当前未接入付费新闻模型，保持观察标签。"},
        {"timestamp": timestamp, "message": "STRATEGIST：仅使用三次快照的透明动量规则筛选模拟候选。"},
        {"timestamp": timestamp, "message": "RISK MANAGER：单笔名义金额上限为初始本金 6%，最多 2 个持仓，净值回撤 10% 熔断。"},
        {"timestamp": timestamp, "message": "EXECUTOR：仅写入模拟账本，没有钱包、签名或真实订单接口。"},
    ]
    logs.extend({"timestamp": timestamp, "message": action} for action in ledger["actions"])
    latest = {
        "mode": "PAPER_ONLY", "timestamp": timestamp,
        "markets_received": scan_report["markets_received"],
        "liquid_outcomes_saved": scan_report["liquid_outcomes_saved"],
        "markets": scan_report["markets"], "logs": logs[-30:],
        "safety": {"live_trading_enabled": False, "wallet_connected": False, "real_orders_enabled": False},
    }
    (data_dir / "latest.json").write_text(json.dumps(latest, ensure_ascii=False, indent=2), encoding="utf-8")
    public_ledger = {k: v for k, v in ledger.items() if k != "actions"}
    (data_dir / "ledger.json").write_text(json.dumps(public_ledger, ensure_ascii=False, indent=2), encoding="utf-8")
