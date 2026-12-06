from __future__ import annotations

"""Research-only multi-agent market analysis. No order execution."""

from collections import defaultdict
from dataclasses import asdict
from typing import Any

from polymarket.paper_team import Market


def analyze_markets(markets: list[Market], history: dict[str, list[float]] | None = None) -> list[dict[str, Any]]:
    """Create explainable agent assessments from public market observations.

    Without independent outcome data, this module deliberately does not claim
    to estimate true/fair probabilities or produce trade instructions.
    """
    history = history or {}
    reports = []
    for market in markets:
        prices = history.get(market.token_id, [])
        series = [float(p) for p in prices[-5:] if 0 < float(p) < 1]
        if not series or series[-1] != market.price:
            series.append(market.price)

        # Agent 1: data quality
        data_quality = "PASS" if market.market_id and market.token_id and 0.01 <= market.price <= 0.99 else "REJECT"

        # Agent 2: liquidity
        liquidity_score = min(100.0, market.liquidity / 1000.0)
        liquidity_state = "PASS" if market.liquidity >= 1000 else "LOW"

        # Agent 3: activity
        volume_state = "PASS" if market.volume_24h >= 1000 else "LOW"

        # Agent 4: short history / momentum (descriptive, not predictive)
        change = ((series[-1] - series[0]) / series[0]) if len(series) >= 2 and series[0] else None
        momentum_state = "INSUFFICIENT_HISTORY" if change is None else (
            "UP" if change >= 0.015 else "DOWN" if change <= -0.015 else "FLAT"
        )

        # Agent 5: uncertainty / concentration warning
        extreme_price = market.price <= 0.05 or market.price >= 0.95
        uncertainty_flag = "EXTREME_PRICE_REQUIRES_EXTRA_REVIEW" if extreme_price else "NORMAL_RANGE"

        # Agent 6: risk manager — only determines whether a market is eligible
        # for further research. It never creates a position or order.
        eligible = (
            data_quality == "PASS"
            and liquidity_state == "PASS"
            and volume_state == "PASS"
            and not extreme_price
            and len(series) >= 3
        )
        reports.append({
            "market_id": market.market_id,
            "token_id": market.token_id,
            "question": market.question,
            "outcome": market.outcome,
            "market_implied_probability": round(market.price, 4),
            "agents": {
                "data_quality": data_quality,
                "liquidity": {"state": liquidity_state, "score": round(liquidity_score, 2)},
                "market_activity": volume_state,
                "price_momentum": {"state": momentum_state, "observations": len(series),
                                   "observed_change": None if change is None else round(change, 4)},
                "uncertainty": uncertainty_flag,
                "risk_manager": {"research_eligible": eligible, "order_authorized": False},
            },
            "decision": "RESEARCH_CANDIDATE" if eligible else "WATCH_ONLY",
            "execution": "DISABLED",
        })
    return reports
