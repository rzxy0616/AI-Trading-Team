
import sqlite3
import math
from datetime import datetime, timezone

DB_PATH = "paper_trading.db"

INITIAL_BALANCE = 100.0
FEE_RATE = 0.0005
MAX_LEVERAGE = 3


def valid_number(value):
    try:
        number = float(value)
        return math.isfinite(number) and number > 0
    except (TypeError, ValueError):
        return False


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def initialize():
    with connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS account (
            id INTEGER PRIMARY KEY,
            available_balance REAL NOT NULL,
            realized_pnl REAL NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS positions (
            symbol TEXT PRIMARY KEY,
            side TEXT NOT NULL,
            quantity REAL NOT NULL,
            entry_price REAL NOT NULL,
            stop_loss REAL NOT NULL,
            take_profit REAL NOT NULL,
            leverage INTEGER NOT NULL,
            margin REAL NOT NULL,
            entry_fee REAL NOT NULL,
            opened_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            quantity REAL NOT NULL,
            entry_price REAL NOT NULL,
            exit_price REAL NOT NULL,
            gross_pnl REAL NOT NULL,
            fees REAL NOT NULL,
            net_pnl REAL NOT NULL,
            reason TEXT NOT NULL,
            opened_at TEXT NOT NULL,
            closed_at TEXT NOT NULL
        );
        """)

        conn.execute("""
            INSERT OR IGNORE INTO account
            (id, available_balance, realized_pnl)
            VALUES (1, ?, 0)
        """, (INITIAL_BALANCE,))


def open_position(
    symbol,
    side,
    entry,
    stop_loss,
    take_profit,
    quantity,
    leverage=1
):
    initialize()

    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("Invalid symbol")

    if side not in ("LONG", "SHORT"):
        raise ValueError("Invalid side")

    if not all(valid_number(x) for x in (
        entry, stop_loss, take_profit, quantity
    )):
        raise ValueError("Invalid price or quantity")

    if (
        isinstance(leverage, bool)
        or not isinstance(leverage, int)
        or not 1 <= leverage <= MAX_LEVERAGE
    ):
        raise ValueError("Leverage exceeds simulation limit")

    entry = float(entry)
    stop_loss = float(stop_loss)
    take_profit = float(take_profit)
    quantity = float(quantity)

    if side == "LONG":
        valid = stop_loss < entry < take_profit
    else:
        valid = take_profit < entry < stop_loss

    if not valid:
        raise ValueError("Invalid SL/TP structure")

    notional = entry * quantity
    margin = notional / leverage
    entry_fee = notional * FEE_RATE
    required = margin + entry_fee

    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")

        exists = conn.execute(
            "SELECT 1 FROM positions WHERE symbol=?",
            (symbol,)
        ).fetchone()

        if exists:
            raise ValueError("Position already exists")

        account = conn.execute(
            "SELECT available_balance FROM account WHERE id=1"
        ).fetchone()

        if account is None or account["available_balance"] < required:
            raise ValueError("Insufficient paper balance")

        conn.execute("""
            UPDATE account
            SET available_balance = available_balance - ?
            WHERE id=1
        """, (required,))

        conn.execute("""
            INSERT INTO positions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            symbol, side, quantity, entry,
            stop_loss, take_profit, leverage,
            margin, entry_fee,
            datetime.now(timezone.utc).isoformat()
        ))

    return {
        "status": "OPENED",
        "symbol": symbol,
        "side": side,
        "quantity": quantity,
        "entry": entry,
        "margin": round(margin, 4),
        "entry_fee": round(entry_fee, 4)
    }


def close_position(symbol, exit_price, reason="MANUAL"):
    initialize()

    if not valid_number(exit_price):
        raise ValueError("Invalid exit price")

    exit_price = float(exit_price)

    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")

        position = conn.execute(
            "SELECT * FROM positions WHERE symbol=?",
            (symbol,)
        ).fetchone()

        if not position:
            return {"status": "NO_POSITION", "symbol": symbol}

        qty = position["quantity"]
        entry = position["entry_price"]
        side = position["side"]
        margin = position["margin"]

        if side == "LONG":
            raw_pnl = (exit_price - entry) * qty
        else:
            raw_pnl = (entry - exit_price) * qty

        exit_fee = exit_price * qty * FEE_RATE

        # 简化逐仓保护：亏损最多消耗已占用保证金
        if raw_pnl < -margin + exit_fee:
            raw_pnl = -margin + exit_fee
            reason = "SIMULATED_LIQUIDATION"

        gross_pnl = raw_pnl
        total_fees = position["entry_fee"] + exit_fee
        net_pnl = gross_pnl - total_fees

        returned_margin = max(
            0.0,
            margin + gross_pnl - exit_fee
        )

        conn.execute("""
            UPDATE account
            SET available_balance = available_balance + ?,
                realized_pnl = realized_pnl + ?
            WHERE id=1
        """, (returned_margin, net_pnl))

        conn.execute("""
            INSERT INTO trades (
                symbol, side, quantity,
                entry_price, exit_price,
                gross_pnl, fees, net_pnl,
                reason, opened_at, closed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            symbol, side, qty,
            entry, exit_price,
            gross_pnl, total_fees, net_pnl,
            reason, position["opened_at"],
            datetime.now(timezone.utc).isoformat()
        ))

        conn.execute(
            "DELETE FROM positions WHERE symbol=?",
            (symbol,)
        )

    return {
        "status": "CLOSED",
        "symbol": symbol,
        "side": side,
        "gross_pnl": round(gross_pnl, 4),
        "fees": round(total_fees, 4),
        "net_pnl": round(net_pnl, 4),
        "reason": reason
    }


def monitor_positions(prices):
    initialize()

    with connect() as conn:
        positions = conn.execute(
            "SELECT * FROM positions"
        ).fetchall()

    results = []

    for p in positions:
        price = prices.get(p["symbol"])

        if not valid_number(price):
            continue

        price = float(price)

        if p["side"] == "LONG":
            if price <= p["stop_loss"]:
                results.append(
                    close_position(p["symbol"], price, "STOP_LOSS")
                )
            elif price >= p["take_profit"]:
                results.append(
                    close_position(p["symbol"], price, "TAKE_PROFIT")
                )

        elif p["side"] == "SHORT":
            if price >= p["stop_loss"]:
                results.append(
                    close_position(p["symbol"], price, "STOP_LOSS")
                )
            elif price <= p["take_profit"]:
                results.append(
                    close_position(p["symbol"], price, "TAKE_PROFIT")
                )

    return results


def get_account_summary():
    initialize()

    with connect() as conn:
        account = conn.execute(
            "SELECT * FROM account WHERE id=1"
        ).fetchone()

        positions = conn.execute(
            "SELECT * FROM positions"
        ).fetchall()

        trades = conn.execute(
            "SELECT * FROM trades"
        ).fetchall()

    wins = sum(1 for t in trades if t["net_pnl"] > 0)

    return {
        "mode": "PAPER_ONLY",
        "currency": "USD",
        "available_balance": round(
            account["available_balance"], 4
        ),
        "realized_pnl": round(
            account["realized_pnl"], 4
        ),
        "open_positions": len(positions),
        "total_trades": len(trades),
        "winning_trades": wins,
        "win_rate": round(
            wins / len(trades) * 100, 2
        ) if trades else 0
    }


if __name__ == "__main__":
    initialize()
    print(get_account_summary())
