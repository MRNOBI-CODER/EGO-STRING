from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import List

from pyrogram import Client as PyroClient
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.functions.account import GetAuthorizationsRequest
from telethon.tl.functions.auth import ResetAuthorizationsRequest

from ego_string.core.converter import DecodedSession, convert_session_string, decode_session_string
from ego_string.core.security import mask_phone


@dataclass
class InspectionResult:
    alive: bool
    format_name: str
    dc_id: int
    dc_region: str = ""
    key_fingerprint: str = ""
    user_id: int = 0
    full_name: str = ""
    username: str = ""
    phone_masked: str = ""
    is_bot: bool = False
    is_premium: bool = False
    error: str = ""


@dataclass
class DeviceEntry:
    device_model: str
    platform: str
    app_name: str
    country: str
    current: bool
    ip: str = ""
    official_app: bool = False
    last_active: str = ""


async def _connect_with_retry(client: TelegramClient, attempts: int = 2) -> None:
    last_exc: Exception | None = None
    for idx in range(attempts):
        try:
            await client.connect()
            return
        except Exception as exc:
            last_exc = exc
            if idx + 1 < attempts:
                await asyncio.sleep(1.2)
    if last_exc:
        raise last_exc


async def inspect_session_string(session: str, api_id: int, api_hash: str) -> InspectionResult:
    decoded: DecodedSession = decode_session_string(session)

    if decoded.format_name == "telethon":
        client = TelegramClient(StringSession(session.strip()), api_id, api_hash)
        try:
            await _connect_with_retry(client)
            if not await client.is_user_authorized():
                return InspectionResult(
                    alive=False,
                    format_name="Telethon",
                    dc_id=decoded.dc_id,
                    dc_region=decoded.dc_region,
                    key_fingerprint=decoded.key_fingerprint,
                    error="Session is revoked or unauthorized.",
                )
            me = await client.get_me()
            name = " ".join(x for x in [me.first_name or "", me.last_name or ""] if x).strip()
            return InspectionResult(
                alive=True,
                format_name="Telethon",
                dc_id=decoded.dc_id,
                dc_region=decoded.dc_region,
                key_fingerprint=decoded.key_fingerprint,
                user_id=me.id,
                full_name=name,
                username=f"@{me.username}" if me.username else "None",
                phone_masked=mask_phone(me.phone or "") if getattr(me, "phone", None) else "Hidden",
                is_bot=bool(getattr(me, "bot", False)),
                is_premium=bool(getattr(me, "premium", False)),
            )
        except Exception as exc:
            return InspectionResult(
                alive=False,
                format_name="Telethon",
                dc_id=decoded.dc_id,
                dc_region=decoded.dc_region,
                key_fingerprint=decoded.key_fingerprint,
                error=str(exc),
            )
        finally:
            try:
                await client.disconnect()
            except Exception:
                pass

    client = PyroClient(
        name=":memory:",
        api_id=decoded.api_id or api_id,
        api_hash=api_hash,
        session_string=session.strip(),
        in_memory=True,
        no_updates=True,
    )
    try:
        await client.connect()
        me = await client.get_me()
        name = " ".join(x for x in [me.first_name or "", me.last_name or ""] if x).strip()
        return InspectionResult(
            alive=True,
            format_name="Pyrogram v2 / Pyrofork",
            dc_id=decoded.dc_id,
            dc_region=decoded.dc_region,
            key_fingerprint=decoded.key_fingerprint,
            user_id=me.id,
            full_name=name,
            username=f"@{me.username}" if me.username else "None",
            phone_masked=mask_phone(me.phone_number or "") if getattr(me, "phone_number", None) else "Hidden",
            is_bot=bool(getattr(me, "is_bot", False)),
            is_premium=bool(getattr(me, "is_premium", False)),
        )
    except Exception as exc:
        return InspectionResult(
            alive=False,
            format_name=decoded.format_name,
            dc_id=decoded.dc_id,
            dc_region=decoded.dc_region,
            key_fingerprint=decoded.key_fingerprint,
            error=str(exc),
        )
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass


async def revoke_session_string(session: str, api_id: int, api_hash: str) -> tuple[bool, str]:
    """Remotely terminate (log out) a Pyrogram or Telethon string session."""
    decoded = decode_session_string(session)
    tele_str = session.strip()
    if decoded.format_name != "telethon":
        _, tele_str, _ = convert_session_string(tele_str, default_api_id=api_id or 6)

    client = TelegramClient(StringSession(tele_str), api_id, api_hash)
    try:
        await _connect_with_retry(client)
        if not await client.is_user_authorized():
            return False, "Session is already dead or unauthorized."
        ok = await client.log_out()
        return bool(ok), "Session terminated cleanly." if ok else "Telegram declined logout."
    except Exception as exc:
        return False, str(exc)
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass


async def list_active_devices(session: str, api_id: int, api_hash: str) -> List[DeviceEntry]:
    """Fetch active Telegram authorizations (devices) using any Pyrogram or Telethon string."""
    decoded = decode_session_string(session)
    tele_str = session.strip()
    if decoded.format_name != "telethon":
        _, tele_str, _ = convert_session_string(tele_str, default_api_id=api_id or 6)

    client = TelegramClient(StringSession(tele_str), api_id, api_hash)
    try:
        await _connect_with_retry(client)
        if not await client.is_user_authorized():
            raise RuntimeError("Session is revoked or unauthorized.")
        res = await client(GetAuthorizationsRequest())
        devices: List[DeviceEntry] = []
        for auth in res.authorizations[:15]:
            dt = getattr(auth, "date_active", None)
            last_str = dt.strftime("%Y-%m-%d %H:%M UTC") if dt else "Unknown"
            devices.append(
                DeviceEntry(
                    device_model=auth.device_model or "Unknown Device",
                    platform=auth.platform or "Unknown OS",
                    app_name=auth.app_name or "Telegram",
                    country=auth.country or "Unknown",
                    current=bool(auth.current),
                    ip=getattr(auth, "ip", "") or "",
                    official_app=bool(getattr(auth, "official_app", False)),
                    last_active=last_str,
                )
            )
        return devices
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass


async def terminate_other_sessions(session: str, api_id: int, api_hash: str) -> tuple[bool, str]:
    """Remotely terminate ALL OTHER active Telegram sessions except the provided one."""
    decoded = decode_session_string(session)
    tele_str = session.strip()
    if decoded.format_name != "telethon":
        _, tele_str, _ = convert_session_string(tele_str, default_api_id=api_id or 6)

    client = TelegramClient(StringSession(tele_str), api_id, api_hash)
    try:
        await _connect_with_retry(client)
        if not await client.is_user_authorized():
            return False, "Session is already dead or unauthorized."
        ok = await client(ResetAuthorizationsRequest())
        if ok:
            return True, "All other active devices have been logged out."
        return False, "Telegram declined terminating other sessions (new sessions must be 24h+ old)."
    except Exception as exc:
        return False, str(exc)
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass
