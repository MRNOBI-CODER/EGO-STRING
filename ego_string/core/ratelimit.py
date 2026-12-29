from __future__ import annotations

import time
from typing import Dict


class CooldownLimiter:
    """Lightweight per-user cooldown limiter to prevent flood waits and abuse."""

    def __init__(self, cooldown_seconds: int = 20):
        self.cooldown_seconds = max(0, cooldown_seconds)
        self._last_hit: Dict[int, float] = {}

    def remaining(self, user_id: int) -> int:
        if self.cooldown_seconds == 0:
            return 0
        now = time.monotonic()
        last = self._last_hit.get(user_id, 0.0)
        elapsed = now - last
        if elapsed < self.cooldown_seconds:
            return max(1, int(self.cooldown_seconds - elapsed + 0.99))
        return 0

    def mark(self, user_id: int) -> None:
        self._last_hit[user_id] = time.monotonic()
