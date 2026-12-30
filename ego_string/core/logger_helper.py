"""Dynamic Logger helper supporting Owner-configured Logger Chat ID, Logger Media, and Bot API HTTP fallback."""

from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlparse

import httpx
from pyrogram import Client
from pyrogram.enums import ParseMode

from ego_string.config import settings

logger = logging.getLogger(__name__)


async def get_active_logger_id(store) -> int:
    if store is not None:
        val = await store.get_config("logger_id", None)
        if val is not None and str(val).strip():
            try:
                parsed = int(val)
                if parsed != 0:
                    return parsed
            except (TypeError, ValueError):
                pass
    return settings.log_chat_id


async def get_active_logger_pic(store) -> str:
    if store is not None:
        val = await store.get_config("logger_pic", None)
        if val is not None and str(val).strip():
            return str(val).strip()
    return settings.logger_media_url


def _normalize_web_url(raw: str) -> str:
    u = (raw or "").strip().rstrip("/")
    if not u:
        return ""
    if u.startswith("http://"):
        u = "https://" + u[len("http://"):]
    elif "://" not in u and "." in u and " " not in u:
        u = "https://" + u
    return u


async def get_active_web_url(store) -> str:
    import os

    if store is not None:
        val = await store.get_config("web_app_url", None)
        if val is not None and str(val).strip():
            return _normalize_web_url(str(val))
    if settings.web_app_url:
        return _normalize_web_url(settings.web_app_url)
    for env_key in ("HEROKU_APP_DEFAULT_DOMAIN_NAME", "RENDER_EXTERNAL_URL", "RAILWAY_PUBLIC_DOMAIN", "KOYEB_PUBLIC_DOMAIN"):
        cand = os.getenv(env_key, "").strip()
        if cand:
            return _normalize_web_url(cand)
    heroku_name = os.getenv("HEROKU_APP_NAME", "").strip()
    if heroku_name:
        return f"https://{heroku_name}.herokuapp.com"
    return ""


async def _botapi_send_log(chat_id: int, text: str, media: str = "") -> bool:
    """Direct Bot API HTTP fallback — works on cold boot without Pyrogram peer cache."""
    token = (settings.bot_token or "").strip()
    if not token:
        return False
    base = f"https://api.telegram.org/bot{token}"
    try:
        async with httpx.AsyncClient(timeout=12.0) as http:
            if media:
                method = "sendPhoto"
                field = "photo"
                clean_media = media
                if media.startswith("video:"):
                    method, field, clean_media = "sendVideo", "video", media[6:]
                elif media.startswith("animation:"):
                    method, field, clean_media = "sendAnimation", "animation", media[10:]
                elif media.startswith("photo:"):
                    method, field, clean_media = "sendPhoto", "photo", media[6:]
                else:
                    path = urlparse(media).path.lower()
                    if path.endswith((".mp4", ".mov", ".webm")):
                        method, field = "sendVideo", "video"
                    elif path.endswith(".gif"):
                        method, field = "sendAnimation", "animation"
                r = await http.post(
                    f"{base}/{method}",
                    json={
                        "chat_id": chat_id,
                        field: clean_media,
                        "caption": text,
                        "parse_mode": "HTML",
                    },
                )
                if r.status_code == 200 and r.json().get("ok"):
                    return True
            r = await http.post(
                f"{base}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            if r.status_code == 200 and r.json().get("ok"):
                return True
            logger.warning("Bot API logger fallback returned %s: %s", r.status_code, r.text[:180])
    except Exception as exc:
        logger.warning("Bot API logger fallback failed for chat_id=%s: %s", chat_id, exc)
    return False


async def send_log(client: Optional[Client], store, text: str) -> None:
    """Send an anonymized telemetry event to the active Logger Chat (with Bot API fallback)."""
    chat_id = await get_active_logger_id(store)
    if not chat_id:
        return

    media = await get_active_logger_pic(store)

    if client is not None:
        if media:
            try:
                if media.startswith("video:"):
                    await client.send_video(chat_id, video=media[6:], caption=text, parse_mode=ParseMode.HTML)
                    return
                if media.startswith("animation:"):
                    await client.send_animation(chat_id, animation=media[10:], caption=text, parse_mode=ParseMode.HTML)
                    return
                if media.startswith("photo:"):
                    await client.send_photo(chat_id, photo=media[6:], caption=text, parse_mode=ParseMode.HTML)
                    return
                path = urlparse(media).path.lower()
                if path.endswith((".mp4", ".mov", ".webm")):
                    await client.send_video(chat_id, video=media, caption=text, parse_mode=ParseMode.HTML)
                    return
                if path.endswith(".gif"):
                    await client.send_animation(chat_id, animation=media, caption=text, parse_mode=ParseMode.HTML)
                    return
                await client.send_photo(chat_id, photo=media, caption=text, parse_mode=ParseMode.HTML)
                return
            except Exception as exc:
                logger.warning("Pyrogram logger media failed (%s), trying fallback", exc)

        try:
            await client.send_message(
                chat_id,
                text,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
            return
        except Exception as exc:
            logger.warning("Pyrogram logger send_message failed for %s (%s), using Bot API fallback", chat_id, exc)

    await _botapi_send_log(chat_id, text, media=media)
