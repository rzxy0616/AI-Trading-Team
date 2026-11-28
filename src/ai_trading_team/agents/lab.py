"""LAB: historical strategy research with mandatory out-of-sample split."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from ..models import Bar
from .base import AgentReport, AgentError


@dataclass(frozen=True)
class LabResult:
    strategy: str
    train_trades: int
    test_trades: int
    net_pnl_usd: float
    win_rate: float
    expectancy_usd: float
    max_drawdown_usd: float
    data_source: str = "provided_bars"

    def to_row(self) -> dict:
        return {
            "strategy": self.strategy,
            "train_trades": self.train_trades,
            "test_trades": self.test_trades,
            "net_pnl_usd": round(self.net_pnl_usd, 2),
            "win_rate": round(self.win_rate, 4),
            "expectancy_usd": round(self.expectancy_usd, 3),
            "max_drawdown_usd": round(self.max_drawdown_usd, 2),
            "data_source": self.data_source,
        }


class StrategyLab:
    def __init__(self, fee_bps: float = 2.0, slippage_bps: float = 1.0, train_fraction: float = 0.7) -> None:
        self.fee_bps = fee_bps
        self.slippage_bps = slippage_bps
        self.train_fraction = train_fraction

    def backtest_breakout(
        self,
        bars: Sequence[Bar],
        lookback: int = 20,
        stop_fraction: float = 0.01,
        target_fraction: float = 0.02,
        qty: float = 10.0,
    ) -> LabResult:
        if len(bars) < lookback * 2 + 2:
            raise AgentError("not enough bars for the requested lookback")
        ordered = sorted(bars, key=lambda b: b.timestamp)
        split = int(len(ordered) * self.train_fraction)
        train = self._run(ordered[:split], lookback, stop_fraction, target_fraction, qty)
        test = self._run(ordered[split:], lookback, stop_fraction, target_fraction, qty)
        combined = train["pnl"] + test["pnl"]
        trades = train["trades"] + test["trades"]
        wins = train["wins"] + test["wins"]
        win_rate = wins / trades if trades else 0.0
        return LabResult(
            strategy="breakout",
            train_trades=train["trades"],
            test_trades=test["trades"],
            net_pnl_usd=combined,
            win_rate=win_rate,
            expectancy_usd=(combined / trades) if trades else 0.0,
            max_drawdown_usd=max(train["max_dd"], test["max_dd"]),
        )

    def report(self, result: LabResult) -> AgentReport:
        if result.test_trades == 0:
            raise AgentError("out-of-sample sample size is zero; results are not reportable")
        return AgentReport(
            agent="lab",
            summary=f"{result.strategy}: {result.train_trades} train / {result.test_trades} OOS trades",
            payload=result.to_row(),
        )

    def _run(self, bars: Sequence[Bar], lookback: int, stop_f: float, target_f: float, qty: float) -> dict:
        equity = 0.0
        peak = 0.0
        max_dd = 0.0
        trades = wins = 0
        for i in range(lookback, len(bars)):
            window = bars[i - lookback:i]
            signal = bars[i]
            prior_high = max(b.high for b in window)
            if signal.close <= prior_high:
                continue
            entry = signal.close * (1 + self.slippage_bps / 10_000.0)
            stop = entry * (1 - stop_f)
            target = entry * (1 + target_f)
            exit_price = None
            for fwd in bars[i + 1:]:
                if fwd.low <= stop:
                    exit_price = stop
                    break
                if fwd.high >= target:
                    exit_price = target
                    break
            if exit_price is None:
                continue
            gross = (exit_price - entry) * qty
            costs = (entry + exit_price) * qty * self.fee_bps / 10_000.0
            net = gross - costs
            equity += net
            trades += 1
            if net > 0:
                wins += 1
            peak = max(peak, equity)
            max_dd = max(max_dd, peak - equity)
        return {"pnl": equity, "trades": trades, "wins": wins, "max_dd": max_dd}
