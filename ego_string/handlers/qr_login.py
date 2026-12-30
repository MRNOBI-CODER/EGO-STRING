from __future__ import annotations

import asyncio
import logging

from pyrogram import Client as PyroClient, filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, Message
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession

from ego_string.config import settings
from ego_string.core.converter import convert_session_string
from ego_string.core.qr_gen import render_qr_png
from ego_string.handlers.generate import deliver_session
from ego_string.handlers.start import check_access_gates
from ego_string.ui.botapi_style import send_styled_message
from ego_string.ui.fonts import stylize
from ego_string.ui.keyboards import cancel_keyboard, generation_error_keyboard, parse_cb, qr_menu_keyboard
from ego_string.core.logger_helper import get_active_web_url
from ego_string.ui.texts import generation_error_text, qr_menu_text

logger = logging.getLogger(__name__)


def register_qr_handlers(app: PyroClient, store, flows, limiter) -> None:
    @app.on_message(filters.private & filters.command("qr"))
    async def cmd_qr(client: PyroClient, message: Message):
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
            qr_menu_text(),
            reply_markup=qr_menu_keyboard(user.id),
            disable_web_page_preview=True,
        )

    @app.on_callback_query(filters.regex(r"^u:\d+:qr:(pyro_user|tele_user)$"))
    async def cb_qr_start(client: PyroClient, query: CallbackQuery):
        parsed = parse_cb(query.data or "")
        if not parsed:
            return
        owner_id, _, target_engine = parsed
        if query.from_user.id != owner_id:
            await query.answer("This button belongs to another user.", show_alert=True)
            return

        gate = await check_access_gates(client, store, owner_id, query.from_user.first_name or "User")
        if gate:
            text, kb = gate
            await query.answer("Join required channel first!", show_alert=True)
            await send_styled_message(client, query.message.chat.id, text, reply_markup=kb, disable_web_page_preview=True)
            return

        wait = limiter.remaining(owner_id)
        if wait and owner_id not in settings.admin_ids:
            await query.answer(f"Please wait {wait}s before starting QR login.", show_alert=True)
            return

        limiter.mark(owner_id)
        await query.answer("Generating QR code...")
        flow = await flows.start(owner_id, kind="qr", engine=target_engine, step="qr_wait")
        flow.api_id = settings.api_id
        flow.api_hash = settings.api_hash

        flow.task = asyncio.create_task(
            _run_qr_flow(client, query.message.chat.id, flow, target_engine, store, flows)
        )


async def _run_qr_flow(bot: PyroClient, chat_id: int, flow, target_engine: str, store, flows) -> None:
    cli = TelegramClient(StringSession(), flow.api_id, flow.api_hash)
    flow.client = cli
    qr_msg = None
    try:
        for _conn_try in range(1, 3):
            try:
                await cli.connect()
                break
            except Exception as _exc:
                if _conn_try == 2:
                    raise
                logger.warning("QR DC connect retry (%s/2): %s", _conn_try, _exc)
                await asyncio.sleep(1.5)
        qr_login = await cli.qr_login()
        target_label = "Pyrogram v2 / Pyrofork" if target_engine == "pyro_user" else "Telethon"

        logged_in = False
        for attempt in range(1, 3):
            qr_png = render_qr_png(qr_login.url, brand=settings.brand_name)
            caption = (
                f"📷 <b>{stylize(f'Scan This QR Code ({attempt}/2)')}</b>\n\n"
                f"• <b>Target Format:</b> <code>{target_label}</code>\n"
                f"• Open Telegram → <b>Settings → Devices → Link Desktop Device</b>\n"
                f"• ⏳ Auto-refreshes after 60s.\n\n"
                f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
            )
            if qr_msg:
                try:
                    await qr_msg.delete()
                except Exception:
                    pass
            qr_msg = await bot.send_photo(
                chat_id,
                photo=qr_png,
                caption=caption,
                reply_markup=cancel_keyboard(flow.user_id),
                parse_mode=ParseMode.HTML,
            )
            try:
                await qr_login.wait(timeout=60)
                logged_in = True
                break
            except asyncio.TimeoutError:
                if attempt < 2:
                    await qr_login.recreate()
            except SessionPasswordNeededError:
                flow.step = "await_2fa"
                flow.engine = "tele_user"
                await bot.send_message(
                    chat_id,
                    f"🔐 <b>{stylize('QR Scanned! 2FA Required')}</b>\n\nSend your Telegram Cloud Password to finish.",
                    reply_markup=cancel_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                )
                return

        if not logged_in:
            if qr_msg:
                await qr_msg.edit_caption(
                    f"⌛ <b>{stylize('QR Code Expired')}</b>\n\nRun /qr to generate a fresh QR code.",
                    parse_mode=ParseMode.HTML,
                )
            await flows.clear(flow.user_id)
            return

        tele_session = cli.session.save()
        if target_engine == "pyro_user":
            _, final_session, _ = convert_session_string(tele_session, default_api_id=flow.api_id)
        else:
            final_session = tele_session

        if qr_msg:
            try:
                await qr_msg.delete()
            except Exception:
                pass

        await store.increment_stat("qr_login")
        await deliver_session(
            bot, chat_id, flow.user_id, target_engine, final_session,
            user_client=cli, store=store, flows=flows, api_id=flow.api_id,
        )
        await flows.clear(flow.user_id)
    except asyncio.CancelledError:
        if qr_msg:
            try:
                await qr_msg.delete()
            except Exception:
                pass
    except Exception as exc:
        logger.exception("QR flow error: %s", exc)
        await bot.send_message(chat_id, f"❌ QR Login failed: <code>{exc}</code>", parse_mode=ParseMode.HTML)
        await flows.clear(flow.user_id)
