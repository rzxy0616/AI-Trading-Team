"""Instrument specifications.

XAUUSD specs must come from the broker; there is no built-in guess.
"""

from __future__ import annotations

from typing import Mapping, Optional

from .models import ContractSpec


def equity_spec(symbol: str, tick_size: float = 0.01, point_value: float = 1.0) -> ContractSpec:
    return ContractSpec(
        symbol=symbol,
        instrument_type="equity",
        tick_size=tick_size,
        point_value=point_value,
        min_qty=1.0,
        qty_step=1.0,
    )


class ContractRegistry:
    def __init__(self, specs: Optional[Mapping[str, ContractSpec]] = None) -> None:
        self._specs: dict[str, ContractSpec] = dict(specs or {})

    def register(self, spec: ContractSpec) -> None:
        if spec.instrument_type not in {"equity", "cfd"}:
            raise ValueError("unsupported instrument type")
        self._specs[spec.symbol] = spec

    def get(self, symbol: str) -> Optional[ContractSpec]:
        return self._specs.get(symbol)

    def known(self) -> tuple[str, ...]:
        return tuple(sorted(self._specs))
