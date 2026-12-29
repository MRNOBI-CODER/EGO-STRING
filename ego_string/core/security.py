from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from pyrogram.types import Message


def mask_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    if len(digits) <= 5:
        return "***"
    return f"{digits[:4]}****{digits[-2:]}"


def mask_secret(secret: str, visible: int = 4) -> str:
    if len(secret) <= visible * 2:
        return "*" * max(4, len(secret))
    return f"{secret[:visible]}...{secret[-visible:]}"


async def safe_delete(message: Optional["Message"]) -> None:
    if message is None:
        return
    try:
        await message.delete()
    except Exception:
        pass


async def schedule_auto_delete(message: Optional["Message"], delay_seconds: int) -> None:
    if message is None or delay_seconds <= 0:
        return

    async def _worker() -> None:
        try:
            await asyncio.sleep(delay_seconds)
            await message.delete()
        except Exception:
            pass

    asyncio.create_task(_worker())
