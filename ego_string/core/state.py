from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class UserFlow:
    user_id: int
    kind: str  # "generate" | "qr" | "convert" | "check" | "revoke" | "sessions"
    engine: str = ""  # "pyro_user" | "pyro_v1" | "tele_user" | "pyro_bot" | "tele_bot"
    step: str = ""
    api_id: int = 0
    api_hash: str = ""
    phone: str = ""
    otp_digits: str = ""
    phone_code_hash: str = ""
    client: Any = None
    started_at: float = field(default_factory=time.monotonic)
    updated_at: float = field(default_factory=time.monotonic)
    task: Optional[asyncio.Task] = None

    def touch(self) -> None:
        self.updated_at = time.monotonic()


@dataclass
class EphemeralExport:
    user_id: int
    target_label: str
    converted_string: str
    expires_at: float


class FlowManager:
    """Manages per-user active flows + short-lived RAM-only cross-export cache."""

    def __init__(self, timeout_seconds: int = 300):
        self.timeout_seconds = timeout_seconds
        self._flows: Dict[int, UserFlow] = {}
        self._exports: Dict[str, EphemeralExport] = {}

    def get(self, user_id: int) -> Optional[UserFlow]:
        flow = self._flows.get(user_id)
        if flow and (time.monotonic() - flow.updated_at) > self.timeout_seconds:
            asyncio.create_task(self.clear(user_id))
            return None
        return flow

    def active_count(self) -> int:
        return len(self._flows)

    async def start(self, user_id: int, kind: str, engine: str = "", step: str = "") -> UserFlow:
        await self.clear(user_id)
        flow = UserFlow(user_id=user_id, kind=kind, engine=engine, step=step)
        self._flows[user_id] = flow
        return flow

    async def clear(self, user_id: int) -> bool:
        flow = self._flows.pop(user_id, None)
        if not flow:
            return False
        if flow.task and not flow.task.done():
            flow.task.cancel()
        if flow.client is not None:
            try:
                await flow.client.disconnect()
            except Exception:
                pass
        return True

    def stash_cross_export(self, user_id: int, target_label: str, converted_string: str, ttl: int = 120) -> str:
        """Temporarily keep a converted twin in RAM for 1-tap dual export; auto-expires."""
        token = secrets.token_urlsafe(8)
        self._exports[token] = EphemeralExport(
            user_id=user_id,
            target_label=target_label,
            converted_string=converted_string,
            expires_at=time.monotonic() + ttl,
        )
        return token

    def pop_cross_export(self, user_id: int, token: str) -> Optional[EphemeralExport]:
        item = self._exports.pop(token, None)
        if not item:
            return None
        if item.user_id != user_id or time.monotonic() > item.expires_at:
            return None
        return item

    async def cleanup_stale(self) -> int:
        now = time.monotonic()
        stale_ids = [
            uid for uid, fl in list(self._flows.items())
            if (now - fl.updated_at) > self.timeout_seconds
        ]
        for uid in stale_ids:
            await self.clear(uid)

        expired_tokens = [tok for tok, ex in list(self._exports.items()) if now > ex.expires_at]
        for tok in expired_tokens:
            self._exports.pop(tok, None)
        return len(stale_ids)
