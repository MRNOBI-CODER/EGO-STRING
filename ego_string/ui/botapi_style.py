"""Telegram Bot API 9.4 Colored Inline Buttons Bridge (Zero Extra Dependencies).

Renders real Blue ("primary"), Green ("success"), and Red ("danger") buttons
via Telegram Bot API 9.4 HTTP endpoints while staying 100% compatible with
Pyrofork/Pyrogram handlers, callbacks, media file_ids, and auto-delete timers.
Falls back seamlessly to native Pyrogram if any HTTP call fails.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import urllib.error
import urllib.request
from typing import Any, Optional
from urllib.parse import urlparse

from ego_string.config import settings

logger = logging.getLogger(__name__)

VALID_STYLES = {"primary", "success", "danger"}


def _native_supports_style() -> bool:
    try:
        from pyrogram.types import InlineKeyboardButton

        sig = inspect.signature(InlineKeyboardButton.__init__)
        return "style" in sig.parameters
    except Exception:
        return False


NATIVE_STYLE_SUPPORTED = _native_supports_style()


def serialize_markup(reply_markup: Any) -> Optional[dict[str, Any]]:
    """Convert an InlineKeyboardMarkup (with optional `_ego_style`) into Bot API 9.4 JSON."""
    if reply_markup is None:
        return None
    rows = getattr(reply_markup, "inline_keyboard", None)
    if not rows:
        return None

    out_rows = []
    for row in rows:
        out_row = []
        for btn in row:
            item: dict[str, Any] = {"text": btn.text}
            if getattr(btn, "callback_data", None):
                cb_val = btn.callback_data
                item["callback_data"] = cb_val.decode("utf-8") if isinstance(cb_val, bytes) else str(cb_val)
            elif getattr(btn, "_ego_webapp_url", None):
                item["web_app"] = {"url": str(getattr(btn, "_ego_webapp_url"))}
            elif getattr(btn, "web_app", None) and getattr(btn.web_app, "url", None):
                item["web_app"] = {"url": str(btn.web_app.url)}
            elif getattr(btn, "url", None):
                item["url"] = str(btn.url)
            style = getattr(btn, "_ego_style", None) or getattr(btn, "style", None)
            if style:
                s_val = getattr(style, "value", style)
                if isinstance(s_val, str) and s_val in VALID_STYLES:
                    item["style"] = s_val
            out_row.append(item)
        out_rows.append(out_row)
    return {"inline_keyboard": out_rows}


def has_styled_buttons(reply_markup: Any) -> bool:
    if reply_markup is None:
        return False
    rows = getattr(reply_markup, "inline_keyboard", None) or []
    for row in rows:
        for btn in row:
            style = getattr(btn, "_ego_style", None) or getattr(btn, "style", None)
            if style:
                return True
    return False


def _botapi_post_sync(method: str, payload: dict[str, Any], timeout: float = 12.0) -> dict[str, Any]:
    token = settings.bot_token
    if not token:
        raise RuntimeError("BOT_TOKEN is not configured.")
    url = f"https://api.telegram.org/bot{token}/{method}"
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not data.get("ok"):
        raise RuntimeError(data.get("description") or f"Bot API {method} failed")
    return data.get("result") or {}


async def botapi_call(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    return await asyncio.to_thread(_botapi_post_sync, method, payload)


class StyledMessageProxy:
    """Lightweight message handle returned by Bot API 9.4 sends so `.delete()` and `.edit_text()` work."""

    def __init__(self, chat_id: int, message_id: int, is_media: bool = False) -> None:
        self.chat_id = chat_id
        self.id = message_id
        self.message_id = message_id
        self.is_media = is_media

    async def delete(self) -> bool:
        try:
            await botapi_call("deleteMessage", {"chat_id": self.chat_id, "message_id": self.message_id})
            return True
        except Exception:
            return False

    async def edit_text(
        self,
        text: str,
        reply_markup: Any = None,
        parse_mode: Any = None,
        disable_web_page_preview: bool = True,
    ) -> "StyledMessageProxy":
        payload: dict[str, Any] = {
            "chat_id": self.chat_id,
            "message_id": self.message_id,
            "text": text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": bool(disable_web_page_preview)},
        }
        mk = serialize_markup(reply_markup)
        if mk:
            payload["reply_markup"] = mk
        await botapi_call("editMessageText", payload)
        return self



def _strip_webapp_buttons(reply_markup: Any) -> Any:
    """Remove web_app buttons if Telegram rejects an invalid WEB_APP_URL so core menus never fail."""
    rows = getattr(reply_markup, "inline_keyboard", None)
    if not rows:
        return reply_markup
    from pyrogram.types import InlineKeyboardMarkup
    new_rows = []
    for row in rows:
        kept = [b for b in row if not getattr(b, "_ego_webapp_url", None) and not getattr(b, "web_app", None)]
        if kept:
            new_rows.append(kept)
    return InlineKeyboardMarkup(new_rows) if new_rows else None


async def send_styled_message(
    client: Any,
    chat_id: int,
    text: str,
    reply_markup: Any = None,
    disable_web_page_preview: bool = True,
    media_url: str = "",
    parse_mode: Any = None,
) -> Any:
    """Send a text or media message with Bot API 9.4 colored inline buttons (with Pyrogram fallback)."""
    mk = serialize_markup(reply_markup)
    raw_media = (media_url or "").strip()

    if mk and has_styled_buttons(reply_markup):
        try:
            if raw_media:
                method = "sendPhoto"
                media_key = "photo"
                media_val = raw_media
                if raw_media.startswith("video:"):
                    method, media_key, media_val = "sendVideo", "video", raw_media[6:]
                elif raw_media.startswith("animation:"):
                    method, media_key, media_val = "sendAnimation", "animation", raw_media[10:]
                elif raw_media.startswith("photo:"):
                    method, media_key, media_val = "sendPhoto", "photo", raw_media[6:]
                else:
                    path = urlparse(raw_media).path.lower()
                    if path.endswith((".mp4", ".mov", ".webm")):
                        method, media_key = "sendVideo", "video"
                    elif path.endswith(".gif"):
                        method, media_key = "sendAnimation", "animation"

                res = await botapi_call(
                    method,
                    {
                        "chat_id": chat_id,
                        media_key: media_val,
                        "caption": text,
                        "parse_mode": "HTML",
                        "reply_markup": mk,
                    },
                )
                return StyledMessageProxy(chat_id, int(res.get("message_id", 0)), is_media=True)

            res = await botapi_call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "link_preview_options": {"is_disabled": bool(disable_web_page_preview)},
                    "reply_markup": mk,
                },
            )
            return StyledMessageProxy(chat_id, int(res.get("message_id", 0)), is_media=False)
        except Exception as exc:
            logger.warning("Bot API 9.4 styled send fallback triggered: %s", exc)

    # Graceful Pyrogram fallback
    from pyrogram.enums import ParseMode

    try:
        return await client.send_message(
            chat_id,
            text=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=disable_web_page_preview,
        )
    except Exception:
        clean_kb = _strip_webapp_buttons(reply_markup)
        return await client.send_message(
            chat_id,
            text=text,
            reply_markup=clean_kb,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=disable_web_page_preview,
        )


async def edit_styled_message(
    client: Any,
    msg: Any,
    text: str,
    reply_markup: Any = None,
    disable_web_page_preview: bool = True,
    parse_mode: Any = None,
) -> Any:
    """Edit an existing text or media caption message with Bot API 9.4 colored inline buttons."""
    chat_id = msg.chat.id
    message_id = msg.id
    is_media = bool(getattr(msg, "photo", None) or getattr(msg, "video", None) or getattr(msg, "animation", None))
    mk = serialize_markup(reply_markup)

    if mk and has_styled_buttons(reply_markup):
        try:
            if is_media:
                await botapi_call(
                    "editMessageCaption",
                    {
                        "chat_id": chat_id,
                        "message_id": message_id,
                        "caption": text,
                        "parse_mode": "HTML",
                        "reply_markup": mk,
                    },
                )
            else:
                await botapi_call(
                    "editMessageText",
                    {
                        "chat_id": chat_id,
                        "message_id": message_id,
                        "text": text,
                        "parse_mode": "HTML",
                        "link_preview_options": {"is_disabled": bool(disable_web_page_preview)},
                        "reply_markup": mk,
                    },
                )
            return StyledMessageProxy(chat_id, message_id, is_media=is_media)
        except Exception as exc:
            err_low = str(exc).lower()
            if "message is not modified" in err_low:
                return StyledMessageProxy(chat_id, message_id, is_media=is_media)
            logger.warning("Bot API 9.4 styled edit fallback triggered: %s", exc)

    # Graceful Pyrogram fallback
    from pyrogram.enums import ParseMode

    try:
        if is_media:
            return await msg.edit_caption(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        return await msg.edit_text(
            text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=disable_web_page_preview,
        )
    except Exception:
        return await send_styled_message(
            client,
            chat_id,
            text,
            reply_markup=reply_markup,
            disable_web_page_preview=disable_web_page_preview,
        )
