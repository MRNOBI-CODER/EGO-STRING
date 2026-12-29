"""Dynamic Logger helper supporting Owner-configured Logger Chat ID and Logger Media (Photo/Video/GIF)."""

from __future__ import annotations

import logging
from urllib.parse import urlparse

from pyrogram import Client
from pyrogram.enums import ParseMode

from ego_string.config import settings

logger = logging.getLogger(__name__)


async def get_active_logger_id(store) -> int:
    if store is not None:
        val = await store.get_config("logger_id", None)
        if val is not None:
            try:
                return int(val)
            except (TypeError, ValueError):
                return 0
    return settings.log_chat_id


async def get_active_logger_pic(store) -> str:
    if store is not None:
        val = await store.get_config("logger_pic", None)
        if val is not None:
            return str(val).strip()
    return settings.logger_media_url


async def get_active_web_url(store) -> str:
    if store is not None:
        val = await store.get_config("web_app_url", None)
        if val is not None:
            return str(val).strip()
    return settings.web_app_url


async def send_log(client: Client, store, text: str) -> None:
    """Send an anonymized telemetry event to the active Logger Chat (with optional Logger Pic/Video/GIF)."""
    chat_id = await get_active_logger_id(store)
    if not chat_id:
        return

    media = await get_active_logger_pic(store)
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
            logger.warning("Logger media send failed, falling back to text: %s", exc)

    try:
        await client.send_message(
            chat_id,
            text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.debug("Logger message failed for chat_id=%s: %s", chat_id, exc)
