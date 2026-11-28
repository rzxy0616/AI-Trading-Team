"""CI gate: refuse to build if any paper-only safety invariant was loosened."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ai_trading_team.config import load_config  # noqa: E402


def main() -> int:
    cfg = load_config()
    checks = {
        "account.mode is paper_only": cfg.paper_only,
        "per-trade cap <= 15 USD": cfg.max_loss_per_trade_usd <= 15,
        "daily cap <= 90 USD": cfg.max_daily_loss_usd <= 90,
        "consecutive-loss halt <= 3": cfg.max_consecutive_losses <= 3,
        "quote freshness limit is set": cfg.max_quote_age_seconds > 0,
    }
    failed = [name for name, ok in checks.items() if not ok]
    for name, ok in checks.items():
        print(f"{'OK  ' if ok else 'FAIL'} {name}")
    if failed:
        print("\nunsafe configuration detected: " + "; ".join(failed))
        return 1
    print("safety invariants OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
