"""SCOUT: read-only market scanner. Never trades, never invents quotes."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable, Mapping, Optional

from ..models import Bar, Quote, Setup, SetupStatus, ensure_utc, utcnow
from .base import AgentReport


class MarketScanner:
    def __init__(self, max_quote_age_seconds: float = 60.0, breakout_lookback: int = 20) -> None:
        self.max_quote_age_seconds = max_quote_age_seconds
        self.breakout_lookback = breakout_lookback

    def scan(
        self,
        symbols: Iterable[str],
        quotes: Mapping[str, Quote],
        bars: Mapping[str, Mapping[str, list[Bar]]],
        now: Optional[datetime] = None,
    ) -> AgentReport:
        now = ensure_utc(now or utcnow())
        setups: list[Setup] = []
        for symbol in symbols:
            quote = quotes.get(symbol)
            if quote is None:
                setups.append(
                    Setup(symbol, "none", SetupStatus.BLOCKED, None, "none", now, ("missing_quote",))
                )
                continue
            if quote.age_seconds(now) > self.max_quote_age_seconds:
                setups.append(
                    Setup(
                        symbol,
                        "none",
                        SetupStatus.BLOCKED,
                        None,
                        quote.source,
                        quote.timestamp,
                        ("stale_market_data",),
                    )
                )
                continue

            bars_1m = list(bars.get(symbol, {}).get("1m", []))
            bars_5m = list(bars.get(symbol, {}).get("5m", []))
            if len(bars_1m) < self.breakout_lookback + 1:
                setups.append(
                    Setup(
                        symbol,
                        "none",
                        SetupStatus.BLOCKED,
                        quote.mid,
                        quote.source,
                        quote.timestamp,
                        ("insufficient_candles",),
                    )
                )
                continue

            prior_high = max(b.close for b in bars_1m[-(self.breakout_lookback + 1):-1])
            last = bars_1m[-1]
            vwap = self._vwap(bars_5m) if bars_5m else None

            if last.close > prior_high:
                strategy, status, confidence = "breakout", SetupStatus.CANDIDATE, "medium"
                invalidation = prior_high
            elif vwap is not None and last.close > vwap and last.close < prior_high:
                strategy, status, confidence = "pullback", SetupStatus.WATCH, "low"
                invalidation = min(b.low for b in bars_1m[-5:])
            else:
                strategy, status, confidence = "none", SetupStatus.WATCH, "low"
                invalidation = None

            setups.append(
                Setup(
                    symbol=symbol,
                    strategy=strategy,
                    status=status,
                    observed_price=quote.mid,
                    source=quote.source,
                    timestamp=quote.timestamp,
                    reasons=(),
                    invalidation=invalidation,
                    confidence=confidence,
                )
            )

        blocked = [s for s in setups if s.status is SetupStatus.BLOCKED]
        return AgentReport(
            agent="scout",
            summary=f"scanned {len(setups)} symbols, {len(blocked)} blocked",
            payload={"setups": [s.to_row() for s in setups]},
            blocked_reason="data_quality_failure" if blocked else None,
            created_at=now,
        )

    @staticmethod
    def _vwap(bars_5m: list[Bar]) -> Optional[float]:
        total_value = 0.0
        total_volume = 0.0
        for bar in bars_5m:
            typical = (bar.high + bar.low + bar.close) / 3.0
            total_value += typical * bar.volume
            total_volume += bar.volume
        if total_volume <= 0:
            return None
        return total_value / total_volume
