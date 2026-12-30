from __future__ import annotations

import html
import logging
import platform
import time
from typing import Optional
from urllib.parse import urlparse

from pyrogram import Client, filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.errors import ChatAdminRequired, ChannelPrivate, UserNotParticipant
from pyrogram.types import CallbackQuery, Message

from ego_string.config import parse_must_join_targets, settings
from ego_string.core.logger_helper import get_active_web_url, send_log
from ego_string.ui.botapi_style import edit_styled_message, has_styled_buttons, send_styled_message
from ego_string.ui.fonts import stylize
from ego_string.ui.keyboards import (
    back_home_keyboard,
    generate_menu_keyboard,
    guides_keyboard,
    must_join_keyboard,
    parse_cb,
    qr_menu_keyboard,
    start_keyboard,
)
from ego_string.ui.texts import (
    about_text,
    generate_menu_text,
    help_text,
    must_join_text,
    ping_text,
    qr_menu_text,
    start_text,
)

logger = logging.getLogger(__name__)
START_UPTIME = time.monotonic()


def _format_uptime(seconds: float) -> str:
    secs = int(seconds)
    days, rem = divmod(secs, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if mins:
        parts.append(f"{mins}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


async def send_with_optional_media(
    client: Client,
    chat_id: int,
    text: str,
    reply_markup,
    media_url: str = "",
):
    raw = (media_url or "").strip()
    if has_styled_buttons(reply_markup):
        return await send_styled_message(
            client,
            chat_id,
            text=text,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
            media_url=raw,
        )
    if raw:
        try:
            if raw.startswith("video:"):
                return await client.send_video(
                    chat_id, video=raw[6:], caption=text, reply_markup=reply_markup, parse_mode=ParseMode.HTML
                )
            if raw.startswith("animation:"):
                return await client.send_animation(
                    chat_id, animation=raw[10:], caption=text, reply_markup=reply_markup, parse_mode=ParseMode.HTML
                )
            if raw.startswith("photo:"):
                return await client.send_photo(
                    chat_id, photo=raw[6:], caption=text, reply_markup=reply_markup, parse_mode=ParseMode.HTML
                )

            path = urlparse(raw).path.lower()
            if path.endswith((".mp4", ".mov", ".webm")):
                return await client.send_video(
                    chat_id, video=raw, caption=text, reply_markup=reply_markup, parse_mode=ParseMode.HTML
                )
            if path.endswith(".gif"):
                return await client.send_animation(
                    chat_id, animation=raw, caption=text, reply_markup=reply_markup, parse_mode=ParseMode.HTML
                )
            return await client.send_photo(
                chat_id, photo=raw, caption=text, reply_markup=reply_markup, parse_mode=ParseMode.HTML
            )
        except Exception as exc:
            logger.warning("Media send failed for %r: %s", raw[:60], exc)
    return await client.send_message(
        chat_id,
        text=text,
        reply_markup=reply_markup,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def get_active_must_join_targets(store) -> list[str]:
    dyn_join = await store.get_config("must_join", None)
    raw = dyn_join if dyn_join is not None else settings.must_join
    return parse_must_join_targets(raw)


async def check_access_gates(
    client: Client,
    store,
    user_id: int,
    first_name: str = "User",
) -> Optional[tuple[str, object | None]]:
    ban_reason = await store.is_banned(user_id)
    if ban_reason and user_id not in settings.admin_ids:
        return (
            f"🚫 <b>{stylize('Access Restricted')}</b>\n\nReason: <code>{html.escape(ban_reason)}</code>",
            None,
        )

    if await store.get_config("maintenance", False) and user_id not in settings.admin_ids:
        return (
            f"🛠️ <b>{stylize('Maintenance Mode Active')}</b>\n\n"
            f"{settings.bot_name} by {settings.hidden_dev_link} is upgrading. Please try again shortly.",
            None,
        )

    targets = await get_active_must_join_targets(store)
    if targets and user_id not in settings.admin_ids:
        unjoined_buttons: list[tuple[str, str]] = []
        unjoined_labels: list[str] = []

        for raw_target in targets:
            chat_ref: int | str = int(raw_target) if raw_target.lstrip("-").isdigit() else raw_target
            try:
                member = await client.get_chat_member(chat_ref, user_id)
                if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.BANNED}:
                    raise UserNotParticipant
            except UserNotParticipant:
                if isinstance(chat_ref, str):
                    invite_url = f"https://t.me/{chat_ref}"
                    label = settings.brand_name if chat_ref.lower() == "egoxnetworks" else f"@{chat_ref}"
                    display = f"@{chat_ref}"
                else:
                    invite_url = settings.updates_url
                    label = settings.brand_name
                    display = settings.brand_name
                    try:
                        chat = await client.get_chat(chat_ref)
                        if getattr(chat, "title", None):
                            label = chat.title[:22]
                            display = chat.title
                        if getattr(chat, "username", None):
                            invite_url = f"https://t.me/{chat.username}"
                            display = f"@{chat.username}"
                        elif getattr(chat, "invite_link", None):
                            invite_url = chat.invite_link
                    except Exception:
                        pass
                unjoined_buttons.append((label, invite_url))
                unjoined_labels.append(display)
            except (ChatAdminRequired, ChannelPrivate) as exc:
                logger.warning(
                    "Force-Join check skipped for %r — make sure the bot is an ADMIN in that channel (%s)",
                    raw_target,
                    exc,
                )
            except Exception as exc:
                logger.warning("Force-Join check error for %r: %s", raw_target, exc)

        if unjoined_buttons:
            return (
                must_join_text(first_name, unjoined_labels, user_id=user_id),
                must_join_keyboard(user_id, unjoined_buttons),
            )

    return None


async def _log_new_user(client: Client, store, user) -> None:
    uname = f"@{user.username}" if user.username else "None"
    await send_log(
        client,
        store,
        (
            f"🆕 <b>{stylize('New User Started Bot')}</b>\n\n"
            f"• <b>Name:</b> <a href=\"tg://user?id={user.id}\">{html.escape(user.first_name or 'User')}</a>\n"
            f"• <b>Username:</b> <code>{uname}</code>\n"
            f"• <b>User ID:</b> <code>{user.id}</code>\n"
            f"• <b>Network:</b> {settings.hidden_dev_link}"
        ),
    )


def register_start_handlers(app: Client, store, flows) -> None:
    @app.on_message(filters.private & filters.command("start"))
    async def cmd_start(client: Client, message: Message):
        user = message.from_user
        if not user:
            return
        is_new = await store.register_user(user.id, user.first_name or "", user.username or "")
        await flows.clear(user.id)
        if is_new:
            await _log_new_user(client, store, user)

        gate = await check_access_gates(client, store, user.id, user.first_name or "User")
        if gate:
            text, kb = gate
            await send_styled_message(client, message.chat.id, text, reply_markup=kb, disable_web_page_preview=True)
            return

        media = await store.get_config("start_media", "") or settings.start_media_url
        await send_with_optional_media(
            client,
            message.chat.id,
            start_text(user.first_name or "User", user.id),
            start_keyboard(user.id, await get_active_web_url(store)),
            media_url=media,
        )

    @app.on_message(filters.private & filters.command("help"))
    async def cmd_help(client: Client, message: Message):
        user = message.from_user
        if not user:
            return
        gate = await check_access_gates(client, store, user.id, user.first_name or "User")
        if gate:
            text, kb = gate
            await send_styled_message(client, message.chat.id, text, reply_markup=kb, disable_web_page_preview=True)
            return
        await send_styled_message(
            client,
            message.chat.id,
            help_text(),
            reply_markup=guides_keyboard(user.id),
            disable_web_page_preview=True,
        )

    @app.on_message(filters.private & filters.command("about"))
    async def cmd_about(client: Client, message: Message):
        user = message.from_user
        if not user:
            return
        gate = await check_access_gates(client, store, user.id, user.first_name or "User")
        if gate:
            text, kb = gate
            await send_styled_message(client, message.chat.id, text, reply_markup=kb, disable_web_page_preview=True)
            return
        await message.reply_text(
            about_text(platform.python_version(), store.mode),
            reply_markup=back_home_keyboard(user.id),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )

    @app.on_message(filters.private & filters.command("cancel"))
    async def cmd_cancel(client: Client, message: Message):
        user = message.from_user
        if not user:
            return
        cleared = await flows.clear(user.id)
        if cleared:
            await message.reply_text(
                f"✅ <b>{stylize('Process Cancelled')}</b>\n\nAll temporary sessions have been disconnected cleanly.",
                reply_markup=back_home_keyboard(user.id),
                parse_mode=ParseMode.HTML,
            )
        else:
            await message.reply_text("ℹ️ No active session generation flow to cancel.")

    @app.on_message(filters.command("ping"))
    async def cmd_ping(client: Client, message: Message):
        user = message.from_user
        if user and message.chat and str(getattr(message.chat.type, "value", message.chat.type)).lower() == "private":
            gate = await check_access_gates(client, store, user.id, user.first_name or "User")
            if gate:
                gtext, gkb = gate
                await send_styled_message(client, message.chat.id, gtext, reply_markup=gkb, disable_web_page_preview=True)
                return
        t0 = time.perf_counter()
        sent = await message.reply_text("⚡ Pinging...")
        ms = (time.perf_counter() - t0) * 1000
        uptime = _format_uptime(time.monotonic() - START_UPTIME)
        text = ping_text(ms, uptime)
        ping_media = await store.get_config("ping_media", "") or settings.ping_media_url
        if ping_media:
            await sent.delete()
            await send_with_optional_media(client, message.chat.id, text, None, media_url=ping_media)
        else:
            await sent.edit_text(text, parse_mode=ParseMode.HTML, disable_web_page_preview=True)

    @app.on_callback_query(filters.regex(r"^u:\d+:(menu|msg|flow):"))
    async def cb_navigation(client: Client, query: CallbackQuery):
        parsed = parse_cb(query.data or "")
        if not parsed:
            return
        owner_id, action, arg = parsed
        if query.from_user.id != owner_id:
            await query.answer("This button belongs to another user.", show_alert=True)
            return

        if action == "msg" and arg == "delete":
            await query.answer("Deleted!")
            try:
                await query.message.delete()
            except Exception:
                pass
            return

        if action == "flow" and arg == "cancel":
            await flows.clear(owner_id)
            await query.answer("Cancelled.")
            await _edit_or_send(
                client,
                query,
                f"✅ <b>{stylize('Process Cancelled')}</b>\n\nTemporary client disconnected safely.",
                back_home_keyboard(owner_id),
            )
            return

        fname = query.from_user.first_name or "User"
        gate = await check_access_gates(client, store, owner_id, fname)
        if gate:
            text, kb = gate
            if arg == "verify":
                await query.answer(
                    "⚠️ You haven't joined the required channel(s) yet! Join first, then tap Verify.",
                    show_alert=True,
                )
            else:
                await query.answer("Join required channel first!", show_alert=True)
            await _edit_or_send(client, query, text, kb)
            return

        if arg == "verify":
            await query.answer(f"✅ Verified! Welcome to {settings.bot_name}!")
            await flows.clear(owner_id)
            await _edit_or_send(
                client,
                query,
                start_text(fname, owner_id),
                start_keyboard(owner_id, await get_active_web_url(store)),
            )
            return

        await query.answer()
        if arg == "home":
            await flows.clear(owner_id)
            await _edit_or_send(
                client,
                query,
                start_text(fname, owner_id),
                start_keyboard(owner_id, await get_active_web_url(store)),
            )
        elif arg == "gen":
            web_url = await get_active_web_url(store)
            await _edit_or_send(client, query, generate_menu_text(), generate_menu_keyboard(owner_id, web_url))
        elif arg == "qr":
            await _edit_or_send(client, query, qr_menu_text(), qr_menu_keyboard(owner_id))
        elif arg == "help":
            await _edit_or_send(client, query, help_text(), guides_keyboard(owner_id))


async def _edit_or_send(client: Client, query: CallbackQuery, text: str, reply_markup) -> None:
    await edit_styled_message(
        client,
        query.message,
        text,
        reply_markup=reply_markup,
        disable_web_page_preview=True,
    )
