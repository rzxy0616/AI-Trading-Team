"""JOURNAL: append-only, hash-chained audit log.

Records can be appended but never edited or deleted. `verify()` recomputes the
chain so a tampered line is detectable.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .models import ensure_utc, utcnow


GENESIS = "0" * 64


def _digest(prev: str, entry: dict) -> str:
    blob = prev + json.dumps(entry, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


@dataclass
class Journal:
    path: Optional[Path] = None
    _entries: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.path is not None and Path(self.path).exists():
            self._load()

    def _load(self) -> None:
        lines = Path(self.path).read_text(encoding="utf-8").splitlines()
        self._entries = [json.loads(line) for line in lines if line.strip()]

    def _last_hash(self) -> str:
        return self._entries[-1]["hash"] if self._entries else GENESIS

    def record(self, kind: str, payload: dict[str, Any], now: Optional[datetime] = None) -> dict:
        at = ensure_utc(now or utcnow()).isoformat()
        body = {"seq": len(self._entries) + 1, "at": at, "kind": kind, "payload": payload}
        entry = {**body, "hash": _digest(self._last_hash(), body)}
        self._entries.append(entry)
        if self.path is not None:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            with Path(self.path).open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, sort_keys=True, default=str) + "\n")
        return entry

    def entries(self) -> list[dict]:
        return list(self._entries)

    def verify(self) -> bool:
        prev = GENESIS
        for entry in self._entries:
            body = {k: entry[k] for k in ("seq", "at", "kind", "payload")}
            if entry["hash"] != _digest(prev, body):
                return False
            prev = entry["hash"]
        return True

    # Mentioning an explicit mutation API would only invite misuse; there is none.
    def __len__(self) -> int:
        return len(self._entries)
