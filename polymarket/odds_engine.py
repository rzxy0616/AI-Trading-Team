"""Independent evidence aggregator for binary prediction markets.

This module deliberately refuses to invent a probability from the market quote.
A forecast is emitted only when at least two distinct, fresh external evidence
sources provide probability estimates for the same outcome.
Evidence JSON format: {"TOKEN_ID":[{"source":"provider-a","probability":0.62,
"confidence":0.8,"observed_at":"2026-12-13T00:00:00+00:00"}]}
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

MAX_AGE_SECONDS = 1800
MIN_SOURCES = 2


def _parse_time(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (AttributeError, TypeError, ValueError):
        return None


def analyze_independent_probability(
    evidence: list[dict[str, Any]], market_price: float,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Combine fresh, distinct external probability estimates in log-odds space."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    accepted: list[tuple[str, float, float]] = []
    rejected = 0
    seen: set[str] = set()
    for item in evidence:
        source = str(item.get("source") or "").strip().lower()
        probability = item.get("probability")
        confidence = item.get("confidence", 1.0)
        observed_at = _parse_time(item.get("observed_at"))
        try:
            p, weight = float(probability), float(confidence)
        except (TypeError, ValueError):
            rejected += 1
            continue
        if (not source or source in seen or observed_at is None or
                not 0.01 <= p <= 0.99 or not 0.1 <= weight <= 1.0 or
                (now - observed_at).total_seconds() < 0 or
                (now - observed_at).total_seconds() > MAX_AGE_SECONDS):
            rejected += 1
            continue
        seen.add(source)
        accepted.append((source, p, weight))

    if len(accepted) < MIN_SOURCES:
        return {
            "status": "INSUFFICIENT_INDEPENDENT_EVIDENCE",
            "independent_probability": None,
            "market_probability": round(float(market_price), 4),
            "edge": None,
            "sources_used": len(accepted),
            "sources_required": MIN_SOURCES,
            "rejected_observations": rejected,
            "method": "weighted_log_odds_external_sources",
        }

    weighted_log_odds = 0.0
    total_weight = 0.0
    for _, p, weight in accepted:
        weighted_log_odds += weight * math.log(p / (1.0 - p))
        total_weight += weight
    score = weighted_log_odds / total_weight
    independent_p = 1.0 / (1.0 + math.exp(-score))
    market_p = float(market_price)
    return {
        "status": "READY",
        "independent_probability": round(independent_p, 4),
        "market_probability": round(market_p, 4),
        "edge": round(independent_p - market_p, 4),
        "sources_used": len(accepted),
        "sources_required": MIN_SOURCES,
        "rejected_observations": rejected,
        "method": "weighted_log_odds_external_sources",
    }
