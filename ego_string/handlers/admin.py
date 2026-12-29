from __future__ import annotations

import asyncio
import html
from pyrogram import Client as PyroClient, filters
from pyrogram.enums import ParseMode
from pyrogram.errors import FloodWait, InputUserDeactivated, PeerIdInvalid, UserIsBlocked
from pyrogram.types import CallbackQuery, Message

from ego_string import __version__
from ego_string.config import settings
from ego_string.core.logger_helper import get_active_logger_id, get_active_logger_pic, get_active_web_url
from ego_string.ui.botapi_style import edit_styled_message, send_styled_message
from ego_string.ui.fonts import stylize
from ego_string.ui.keyboards import admin_keyboard, cancel_keyboard, parse_cb

OWNER_FLOW_KINDS = {
    "owner_set_logger_id",
    "owner_set_logger_pic",
    "owner_set_start_pic",
    "owner_set_ping_pic",
    "owner_set_web_url",
    "owner_set_fsub",
}


def _is_admin(user_id: int) -> bool:
    return user_id in settings.admin_ids


def _extract_media_ref(msg: Message) -> str:
    """Extract media reference from a replied message, current message media, or URL text."""
    for target in (msg.reply_to_message, msg):
        if not target:
            continue
        if target.video:
            return f"video:{target.video.file_id}"
        if target.animation:
            return f"animation:{target.animation.file_id}"
        if target.photo:
            return f"photo:{target.photo.file_id}"
    if msg.command and len(msg.command) >= 2:
        return msg.command[1].strip()
    if msg.text and not msg.text.startswith("/"):
        return msg.text.strip()
    return ""


async def _render_stats_text(store, flows) -> str:
    users = await store.user_count()
    banned = await store.banned_count()
    stats = await store.get_stats()
    maint = await store.get_config("maintenance", False)
    dyn_join = await store.get_config("must_join", None)
    active_join = (dyn_join if dyn_join is not None else settings.must_join) or "OFF"
    auto_del = await store.get_config("auto_delete_seconds", settings.auto_delete_session_seconds)

    logger_id = await get_active_logger_id(store)
    logger_pic = await get_active_logger_pic(store)
    start_pic = await store.get_config("start_media", "") or settings.start_media_url
    ping_pic = await store.get_config("ping_media", "") or settings.ping_media_url
    web_url = await get_active_web_url(store)

    total_gen = (
        stats.get("pyro_user", 0)
        + stats.get("pyro_v1", 0)
        + stats.get("tele_user", 0)
        + stats.get("pyro_bot", 0)
        + stats.get("tele_bot", 0)
    )
    return (
        f"╭──────「 <b>{stylize(f'{settings.bot_name} v{__version__} — Owner Panel')}</b> 」──── ═●\n"
        f"│ • <b>Users:</b> <code>{users}</code> | <b>Banned:</b> <code>{banned}</code> | <b>Flows:</b> <code>{flows.active_count()}</code>\n"
        f"│ • <b>DB:</b> <code>{store.mode}</code> | <b>Maintenance:</b> <code>{'ON' if maint else 'OFF'}</code>\n"
        f"│ • <b>Force-Join:</b> <code>{html.escape(str(active_join))}</code> | <b>Auto-Del:</b> <code>{auto_del}s</code>\n"
        f"│ • <b>Logger ID:</b> <code>{logger_id or 'OFF'}</code> | <b>Logger Pic:</b> <code>{'SET' if logger_pic else 'OFF'}</code>\n"
        f"│ • <b>Start Pic:</b> <code>{'SET' if start_pic else 'OFF'}</code> | <b>Ping Pic:</b> <code>{'SET' if ping_pic else 'OFF'}</code>\n"
        f"│ • <b>Web Mini App:</b> <code>{html.escape(web_url) if web_url else 'Not Set'}</code>\n"
        f"╰─────────────────────────●\n\n"
        f"<b>{stylize('Anonymized Metrics:')}</b>\n"
        f"• Generated: <code>{total_gen}</code> | QR Logins: <code>{stats.get('qr_login', 0)}</code>\n"
        f"• Pyro v2: <code>{stats.get('pyro_user', 0)}</code> | v1: <code>{stats.get('pyro_v1', 0)}</code> | Telethon: <code>{stats.get('tele_user', 0)}</code>\n"
        f"• Bots: <code>{stats.get('pyro_bot', 0) + stats.get('tele_bot', 0)}</code> | Converts: <code>{stats.get('conversions', 0)}</code> | Bundles: <code>{stats.get('bundles', 0)}</code>\n"
        f"• Decodes: <code>{stats.get('decodes', 0)}</code> | Vault: <code>{stats.get('vault_ops', 0)}</code> | Checks: <code>{stats.get('checks', 0)}</code>\n"
        f"• Devices: <code>{stats.get('sessions_viewed', 0)}</code> | KillOthers: <code>{stats.get('killothers', 0)}</code> | Revokes: <code>{stats.get('revokes', 0)}</code>\n\n"
        f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
    )


async def process_owner_input(client: PyroClient, message: Message, flow, store, flows) -> None:
    """Process interactive input from Owner Panel buttons."""
    uid = flow.user_id
    kind = flow.kind
    raw_text = (message.text or "").strip()

    try:
        if kind == "owner_set_logger_id":
            if raw_text.lower() in {"off", "none", "disable", "0"}:
                await store.set_config("logger_id", 0)
                await message.reply_text("✅ Logger ID disabled live.")
            elif raw_text.lstrip("-").isdigit():
                cid = int(raw_text)
                await store.set_config("logger_id", cid)
                await message.reply_text(
                    f"✅ Logger ID updated to <code>{cid}</code> (live — no restart needed).",
                    parse_mode=ParseMode.HTML,
                )
            else:
                await message.reply_text(
                    "❌ Invalid Logger ID. Send a numeric group/channel ID like <code>-1003725737804</code> or <code>off</code>.",
                    parse_mode=ParseMode.HTML,
                )
                return

        elif kind in {"owner_set_logger_pic", "owner_set_start_pic", "owner_set_ping_pic"}:
            key_map = {
                "owner_set_logger_pic": ("logger_pic", "Logger media"),
                "owner_set_start_pic": ("start_media", "Start media"),
                "owner_set_ping_pic": ("ping_media", "Ping media"),
            }
            cfg_key, label = key_map[kind]
            if raw_text.lower() in {"off", "none", "reset", "clear"}:
                await store.set_config(cfg_key, "")
                await message.reply_text(f"✅ {label} cleared.")
            else:
                ref = _extract_media_ref(message)
                if not ref:
                    await message.reply_text("❌ Send any Photo, Video, GIF, or direct URL (or send `off` to remove).")
                    return
                await store.set_config(cfg_key, ref)
                await message.reply_text(f"✅ {label} updated live!")

        elif kind == "owner_set_web_url":
            if raw_text.lower() in {"off", "none", "reset", "clear"}:
                await store.set_config("web_app_url", "")
                await message.reply_text("✅ Web Mini App URL cleared.")
            elif raw_text.startswith("https://"):
                await store.set_config("web_app_url", raw_text)
                await message.reply_text(
                    f"✅ Web Mini App URL set to:\n<code>{html.escape(raw_text)}</code>\n\n"
                    f"The <b>Generate By Web</b> button is now live!",
                    parse_mode=ParseMode.HTML,
                )
            else:
                await message.reply_text("❌ URL must start with <code>https://</code> (or send <code>off</code>).", parse_mode=ParseMode.HTML)
                return

        elif kind == "owner_set_fsub":
            if raw_text.lower() in {"off", "none", "disable", "0"}:
                await store.set_config("must_join", "")
                await message.reply_text("✅ Force-Subscribe disabled live.")
            else:
                await store.set_config("must_join", raw_text)
                await message.reply_text(
                    f"✅ Force-Subscribe set to <code>{html.escape(raw_text)}</code> (live).",
                    parse_mode=ParseMode.HTML,
                )
    finally:
        await flows.clear(uid)


def register_admin_handlers(app: PyroClient, store, flows) -> None:
    @app.on_message(filters.command(["owner", "admin", "stats"]))
    async def cmd_admin(client: PyroClient, message: Message):
        user = message.from_user
        if not user or not _is_admin(user.id):
            return
        maint = await store.get_config("maintenance", False)
        await send_styled_message(
            client,
            message.chat.id,
            await _render_stats_text(store, flows),
            reply_markup=admin_keyboard(user.id, maint),
            disable_web_page_preview=True,
        )

    @app.on_callback_query(
        filters.regex(
            r"^u:\d+:admin:(stats|toggle_maint|set_logger_id|set_logger_pic|set_start_pic|set_ping_pic|set_web_url|set_fsub|reset_pics)$"
        )
    )
    async def cb_admin(client: PyroClient, query: CallbackQuery):
        parsed = parse_cb(query.data or "")
        if not parsed:
            return
        owner_id, _, action = parsed
        if query.from_user.id != owner_id or not _is_admin(owner_id):
            await query.answer("Owner / Admin only.", show_alert=True)
            return

        prompts = {
            "set_logger_id": (
                "owner_set_logger_id",
                f"📌 <b>{stylize('Set Logger Chat ID')}</b>\n\n"
                f"Send your Logger Group/Channel ID (e.g. <code>-1003725737804</code>), or send <code>off</code> to disable.",
            ),
            "set_logger_pic": (
                "owner_set_logger_pic",
                f"🖼️ <b>{stylize('Set Logger Media')}</b>\n\n"
                f"Send any <b>Photo, Video, GIF</b>, or direct image/video URL to attach to Logger messages (or send <code>off</code> to remove).",
            ),
            "set_start_pic": (
                "owner_set_start_pic",
                f"🖼️ <b>{stylize('Set Start Media')}</b>\n\n"
                f"Send any <b>Photo, Video, GIF</b>, or direct URL for /start (or send <code>off</code> to remove).",
            ),
            "set_ping_pic": (
                "owner_set_ping_pic",
                f"🏓 <b>{stylize('Set Ping Media')}</b>\n\n"
                f"Send any <b>Photo, Video, GIF</b>, or direct URL for /ping (or send <code>off</code> to remove).",
            ),
            "set_web_url": (
                "owner_set_web_url",
                f"🌐 <b>{stylize('Set Web Mini App URL')}</b>\n\n"
                f"Send your deployed <code>https://...</code> Web Generator URL (Render/Koyeb/Railway/Heroku) to activate the <b>Generate By Web</b> button (or send <code>off</code>).",
            ),
            "set_fsub": (
                "owner_set_fsub",
                f"📢 <b>{stylize('Set Force-Subscribe Channel')}</b>\n\n"
                f"Send channel username(s) or IDs (e.g. <code>@EGOxNETWORKs</code> or <code>@Chan1,@Chan2</code>), or send <code>off</code>.",
            ),
        }

        if action in prompts:
            flow_kind, prompt_text = prompts[action]
            await query.answer()
            await flows.start(owner_id, kind=flow_kind, step="await_owner_input")
            await send_styled_message(
                client,
                query.message.chat.id,
                prompt_text,
                reply_markup=cancel_keyboard(owner_id),
            )
            return

        if action == "reset_pics":
            await store.set_config("start_media", "")
            await store.set_config("ping_media", "")
            await store.set_config("logger_pic", "")
            await query.answer("✅ Start, Ping & Logger pics cleared!", show_alert=True)
        elif action == "toggle_maint":
            cur = await store.get_config("maintenance", False)
            await store.set_config("maintenance", not cur)
            await query.answer(f"Maintenance {'ENABLED' if not cur else 'DISABLED'}.")
        else:
            await query.answer("Stats refreshed.")

        maint = await store.get_config("maintenance", False)
        await edit_styled_message(
            client,
            query.message,
            await _render_stats_text(store, flows),
            reply_markup=admin_keyboard(owner_id, maint),
            disable_web_page_preview=True,
        )

    @app.on_message(filters.command(["setloggerid", "setlog"]))
    async def cmd_setloggerid(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        args = message.command[1:]
        if not args:
            await message.reply_text("Usage: <code>/setloggerid -1003725737804</code> or <code>/setloggerid off</code>", parse_mode=ParseMode.HTML)
            return
        val = args[0].strip()
        if val.lower() in {"off", "none", "disable", "0"}:
            await store.set_config("logger_id", 0)
            await message.reply_text("✅ Logger ID disabled.")
            return
        if not val.lstrip("-").isdigit():
            await message.reply_text("❌ Logger ID must be numeric (e.g. <code>-1003725737804</code>).", parse_mode=ParseMode.HTML)
            return
        await store.set_config("logger_id", int(val))
        await message.reply_text(f"✅ Logger ID set to <code>{val}</code> (live).", parse_mode=ParseMode.HTML)

    @app.on_message(filters.command("resetloggerid"))
    async def cmd_resetloggerid(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        await store.set_config("logger_id", 0)
        await message.reply_text("✅ Logger ID disabled.")

    @app.on_message(filters.command("setloggerpic"))
    async def cmd_setloggerpic(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        ref = _extract_media_ref(message)
        if not ref:
            await message.reply_text(
                "Reply to any Photo/Video/GIF with /setloggerpic OR send:\n<code>/setloggerpic &lt;direct url&gt;</code>",
                parse_mode=ParseMode.HTML,
            )
            return
        await store.set_config("logger_pic", ref)
        await message.reply_text("✅ Logger media updated live!")

    @app.on_message(filters.command("resetloggerpic"))
    async def cmd_resetloggerpic(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        await store.set_config("logger_pic", "")
        await message.reply_text("✅ Logger media cleared.")

    @app.on_message(filters.command("setweburl"))
    async def cmd_setweburl(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        args = message.command[1:]
        if not args:
            await message.reply_text("Usage: <code>/setweburl https://your-app.onrender.com</code> or <code>/setweburl off</code>", parse_mode=ParseMode.HTML)
            return
        val = args[0].strip()
        if val.lower() in {"off", "none", "reset"}:
            await store.set_config("web_app_url", "")
            await message.reply_text("✅ Web Mini App URL cleared.")
            return
        if not val.startswith("https://"):
            await message.reply_text("❌ Web URL must start with <code>https://</code>.", parse_mode=ParseMode.HTML)
            return
        await store.set_config("web_app_url", val)
        await message.reply_text(f"✅ Web Mini App URL updated to <code>{html.escape(val)}</code>.", parse_mode=ParseMode.HTML)

    @app.on_message(filters.command(["setmustjoin", "fsub"]))
    async def cmd_setmustjoin(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        args = message.command[1:]
        if not args:
            await message.reply_text(
                "Usage:\n<code>/fsub @EGOxNETWORKs</code> or <code>/fsub -100123456</code>\n"
                "Disable: <code>/fsub off</code>",
                parse_mode=ParseMode.HTML,
            )
            return
        val = " ".join(args).strip()
        if val.lower() in {"off", "none", "disable", "0"}:
            await store.set_config("must_join", "")
            await message.reply_text("✅ Force-Subscribe disabled live.")
            return
        await store.set_config("must_join", val)
        await message.reply_text(
            f"✅ Force-Subscribe set to <code>{html.escape(val)}</code> (live — no restart needed).",
            parse_mode=ParseMode.HTML,
        )

    @app.on_message(filters.command("setautodelete"))
    async def cmd_setautodelete(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        args = message.command[1:]
        if not args or not args[0].isdigit():
            await message.reply_text(
                "Usage: <code>/setautodelete &lt;seconds&gt;</code> (0 to disable, e.g. <code>/setautodelete 120</code>)",
                parse_mode=ParseMode.HTML,
            )
            return
        secs = int(args[0])
        await store.set_config("auto_delete_seconds", secs)
        await message.reply_text(
            f"✅ Auto-delete timer set to <code>{secs}s</code> (live).",
            parse_mode=ParseMode.HTML,
        )

    @app.on_message(filters.command("ban"))
    async def cmd_ban(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        args = message.command[1:]
        if not args or not args[0].isdigit():
            await message.reply_text("Usage: <code>/ban &lt;user_id&gt; [reason]</code>", parse_mode=ParseMode.HTML)
            return
        target_id = int(args[0])
        if target_id in settings.admin_ids:
            await message.reply_text("❌ Cannot ban an admin.")
            return
        reason = " ".join(args[1:]) or "Banned by admin"
        await store.ban_user(target_id, reason)
        await flows.clear(target_id)
        await message.reply_text(f"🚫 Banned <code>{target_id}</code> ({reason}).", parse_mode=ParseMode.HTML)

    @app.on_message(filters.command("unban"))
    async def cmd_unban(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        args = message.command[1:]
        if not args or not args[0].isdigit():
            await message.reply_text("Usage: <code>/unban &lt;user_id&gt;</code>", parse_mode=ParseMode.HTML)
            return
        ok = await store.unban_user(int(args[0]))
        await message.reply_text(
            f"✅ Unbanned <code>{args[0]}</code>." if ok else "ℹ️ User was not banned.",
            parse_mode=ParseMode.HTML,
        )

    @app.on_message(filters.command("setstartpic"))
    async def cmd_setstartpic(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        ref = _extract_media_ref(message)
        if not ref:
            await message.reply_text(
                "Reply to any Photo/Video/GIF with /setstartpic OR send:\n<code>/setstartpic &lt;direct url&gt;</code>",
                parse_mode=ParseMode.HTML,
            )
            return
        await store.set_config("start_media", ref)
        await message.reply_text("✅ Start media updated! Test with /start")

    @app.on_message(filters.command("resetstartpic"))
    async def cmd_resetstartpic(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        await store.set_config("start_media", "")
        await message.reply_text("✅ Start media reset to default.")

    @app.on_message(filters.command("setpingpic"))
    async def cmd_setpingpic(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        ref = _extract_media_ref(message)
        if not ref:
            await message.reply_text(
                "Reply to any Photo/Video/GIF with /setpingpic OR send:\n<code>/setpingpic &lt;direct url&gt;</code>",
                parse_mode=ParseMode.HTML,
            )
            return
        await store.set_config("ping_media", ref)
        await message.reply_text("✅ Ping media updated! Test with /ping")

    @app.on_message(filters.command("resetpingpic"))
    async def cmd_resetpingpic(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        await store.set_config("ping_media", "")
        await message.reply_text("✅ Ping media reset to default.")

    @app.on_message(filters.command("broadcast"))
    async def cmd_broadcast(client: PyroClient, message: Message):
        if not message.from_user or not _is_admin(message.from_user.id):
            return
        if not message.reply_to_message:
            await message.reply_text("Reply to any message with /broadcast to send it to all users.")
            return

        users = await store.get_all_user_ids()
        status = await message.reply_text(
            f"📢 Broadcasting to <code>{len(users)}</code> users...",
            parse_mode=ParseMode.HTML,
        )
        sent = 0
        failed = 0
        cleaned = 0

        for uid in users:
            try:
                await message.reply_to_message.copy(uid)
                sent += 1
                await asyncio.sleep(0.05)
            except FloodWait as fw:
                await asyncio.sleep(fw.value + 1)
                try:
                    await message.reply_to_message.copy(uid)
                    sent += 1
                except Exception:
                    failed += 1
            except (UserIsBlocked, InputUserDeactivated, PeerIdInvalid):
                await store.remove_user(uid)
                cleaned += 1
                failed += 1
            except Exception:
                failed += 1

        await status.edit_text(
            (
                f"✅ <b>{stylize('Broadcast Complete')}</b>\n\n"
                f"• Delivered: <code>{sent}</code>\n"
                f"• Failed: <code>{failed}</code> (Cleaned dead users: <code>{cleaned}</code>)"
            ),
            parse_mode=ParseMode.HTML,
        )
