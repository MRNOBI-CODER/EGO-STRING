from __future__ import annotations

import logging
from pyrogram import Client as PyroClient, filters
from pyrogram.enums import ParseMode
from pyrogram.errors import (
    ApiIdInvalid,
    PasswordHashInvalid,
    PhoneCodeExpired,
    PhoneCodeInvalid,
    PhoneNumberInvalid,
    SessionPasswordNeeded,
)
from pyrogram.types import CallbackQuery, Message
from telethon import TelegramClient
from telethon.errors import (
    ApiIdInvalidError,
    PasswordHashInvalidError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    PhoneNumberInvalidError,
    SessionPasswordNeededError,
)
from telethon.sessions import StringSession

from ego_string.config import settings
from ego_string.core.logger_helper import get_active_web_url, send_log
from ego_string.core.converter import (
    convert_session_string,
    decode_session_string,
    encode_pyrogram_v1_session,
)
from ego_string.core.security import mask_phone, safe_delete, schedule_auto_delete
from ego_string.handlers.start import _edit_or_send, check_access_gates
from ego_string.ui.botapi_style import edit_styled_message, send_styled_message
from ego_string.ui.fonts import stylize
from ego_string.ui.keyboards import (
    api_choice_keyboard,
    cancel_keyboard,
    generate_menu_keyboard,
    generation_error_keyboard,
    otp_keypad_keyboard,
    parse_cb,
    session_actions_keyboard,
)
from ego_string.ui.texts import (
    generate_menu_text,
    generation_error_text,
    otp_prompt_text,
    session_header_line,
    session_header_plain,
    session_warning_block,
)

logger = logging.getLogger(__name__)

ENGINE_LABELS = {
    "pyro_user": "Pyrogram v2 / Pyrofork",
    "pyro_v1": "Pyrogram v1 Legacy",
    "tele_user": "Telethon User",
    "pyro_bot": "Pyrogram Bot",
    "tele_bot": "Telethon Bot",
}



async def _send_gen_error(
    bot: PyroClient,
    chat_id: int,
    user_id: int,
    store,
    error_detail: str,
    status_msg=None,
) -> None:
    """Send EGO-styled Generation Error Card with clickable owner signature & Web Mini App button."""
    web_url = await get_active_web_url(store)
    text = generation_error_text(error_detail)
    kb = generation_error_keyboard(user_id, web_url)
    if status_msg is not None:
        try:
            await edit_styled_message(
                bot,
                status_msg,
                text,
                reply_markup=kb,
                disable_web_page_preview=True,
            )
            return
        except Exception:
            pass
    await send_styled_message(
        bot,
        chat_id,
        text,
        reply_markup=kb,
        disable_web_page_preview=True,
    )


async def _log_anonymized_event(bot: PyroClient, store, user_id: int, label: str) -> None:
    await send_log(
        bot,
        store,
        (
            f"📌 <b>{stylize('Session Generated')}</b>\n"
            f"• <b>User ID:</b> <code>{user_id}</code>\n"
            f"• <b>Engine:</b> <code>{label}</code>\n"
            f"• <b>Network:</b> {settings.hidden_dev_link}"
        ),
    )


async def deliver_session(
    bot: PyroClient,
    chat_id: int,
    user_id: int,
    engine: str,
    session_string: str,
    user_client=None,
    store=None,
    flows=None,
    api_id: int = 0,
) -> None:
    label = ENGINE_LABELS.get(engine, engine)
    saved_ok = False

    header_html = session_header_line(label)
    header_plain = session_header_plain(label)
    warning_block = session_warning_block()

    if user_client is not None and engine in {"pyro_user", "pyro_v1", "tele_user"}:
        saved_text = (
            f"{header_html}\n\n"
            f"<code>{session_string}</code>\n\n"
            f"{warning_block}\n\n"
            f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
        )
        try:
            await user_client.send_message("me", saved_text, parse_mode=ParseMode.HTML)
            saved_ok = True
        except Exception:
            try:
                await user_client.send_message(
                    "me",
                    f"{header_plain}\n\n`{session_string}`\n\n{warning_block}",
                )
                saved_ok = True
            except Exception as exc:
                logger.debug("Could not send to Saved Messages: %s", exc)

    if store is not None:
        await store.increment_stat(engine)
    await _log_anonymized_event(bot, store, user_id, label)

    cross_token = ""
    cross_label = ""
    if flows is not None and engine in {"pyro_user", "pyro_v1", "tele_user"}:
        try:
            t_label, twin_str, _ = convert_session_string(
                session_string, default_api_id=api_id or settings.api_id or 6
            )
            cross_token = flows.stash_cross_export(
                user_id, t_label, twin_str, ttl=max(120, settings.auto_delete_session_seconds)
            )
            cross_label = t_label
        except Exception:
            pass

    saved_note = (
        "✅ Backed up to your <b>Saved Messages</b>."
        if saved_ok
        else "ℹ️ Copy and store this string safely."
    )
    auto_del_note = (
        f"\n⏳ <i>This message will self-destruct in {settings.auto_delete_session_seconds}s for your security.</i>"
        if settings.auto_delete_session_seconds > 0
        else ""
    )

    msg = await bot.send_message(
        chat_id,
        (
            f"{header_html}\n\n"
            f"• {saved_note}\n\n"
            f"<b>{stylize('Tap to Reveal String:')}</b>\n"
            f"<spoiler><code>{session_string}</code></spoiler>"
            f"{auto_del_note}\n\n"
            f"{warning_block}\n\n"
            f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
        ),
        reply_markup=session_actions_keyboard(user_id, cross_token=cross_token, cross_label=cross_label),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )
    await schedule_auto_delete(msg, settings.auto_delete_session_seconds)


def register_generate_handlers(app: PyroClient, store, flows, limiter) -> None:
    @app.on_message(filters.private & filters.command("generate"))
    async def cmd_generate(client: PyroClient, message: Message):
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
            generate_menu_text(),
            reply_markup=generate_menu_keyboard(user.id, await get_active_web_url(store)),
            disable_web_page_preview=True,
        )

    @app.on_callback_query(filters.regex(r"^u:\d+:(gen|api_default|api_custom|otp|xexport):"))
    async def cb_generate(client: PyroClient, query: CallbackQuery):
        parsed = parse_cb(query.data or "")
        if not parsed:
            return
        owner_id, action, arg = parsed
        if query.from_user.id != owner_id:
            await query.answer("This button belongs to another user.", show_alert=True)
            return

        gate = await check_access_gates(client, store, owner_id, query.from_user.first_name or "User")
        if gate:
            gtext, gkb = gate
            await query.answer("Join required channel first!", show_alert=True)
            await _edit_or_send(client, query, gtext, gkb)
            return

        if action == "xexport":
            item = flows.pop_cross_export(owner_id, arg)
            if not item:
                await query.answer("Export expired. Use /convert anytime.", show_alert=True)
                return
            await query.answer("Exported twin format!")
            await store.increment_stat("conversions")
            twin_msg = await client.send_message(
                query.message.chat.id,
                (
                    f"🔄 <b>{stylize('Instant Dual-Format Export')}</b>\n\n"
                    f"• <b>Format:</b> <code>{item.target_label}</code>\n\n"
                    f"<spoiler><code>{item.converted_string}</code></spoiler>\n\n"
                    f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
                ),
                reply_markup=session_actions_keyboard(owner_id),
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
            await schedule_auto_delete(twin_msg, settings.auto_delete_session_seconds)
            return

        if action == "gen":
            wait = limiter.remaining(owner_id)
            if wait and owner_id not in settings.admin_ids:
                await query.answer(f"Please wait {wait}s before starting again.", show_alert=True)
                return
            await query.answer()
            label = ENGINE_LABELS.get(arg, arg)
            await _edit_or_send(
                client,
                query,
                (
                    f"🔑 <b>{stylize(label)}</b>\n\n"
                    f"Choose whether to use the bot's built-in Telegram API credentials or your own from my.telegram.org."
                ),
                api_choice_keyboard(owner_id, arg),
            )
            return

        if action == "api_default":
            limiter.mark(owner_id)
            flow = await flows.start(owner_id, kind="generate", engine=arg)
            flow.api_id = settings.api_id
            flow.api_hash = settings.api_hash
            await query.answer()
            if arg in {"pyro_bot", "tele_bot"}:
                flow.step = "await_bot_token"
                await _edit_or_send(
                    client,
                    query,
                    f"🤖 <b>{stylize('Send Bot Token')}</b>\n\nPaste your bot token from @BotFather (auto-deleted immediately).",
                    cancel_keyboard(owner_id),
                )
            else:
                flow.step = "await_phone"
                await _edit_or_send(
                    client,
                    query,
                    (
                        f"📱 <b>{stylize('Send Phone Number')}</b>\n\n"
                        f"Include your country code (e.g. <code>+919876543210</code>).\n"
                        f"🛡️ Your message will be deleted immediately after reading."
                    ),
                    cancel_keyboard(owner_id),
                )
            return

        if action == "api_custom":
            limiter.mark(owner_id)
            flow = await flows.start(owner_id, kind="generate", engine=arg, step="await_api_id")
            await query.answer()
            await _edit_or_send(
                client,
                query,
                f"🔑 <b>{stylize('Send Custom API ID')}</b>\n\nEnter your numeric <code>API_ID</code> from my.telegram.org.",
                cancel_keyboard(owner_id),
            )
            return

        if action == "otp":
            flow = flows.get(owner_id)
            if not flow or flow.step != "await_otp":
                await query.answer("No active OTP step.", show_alert=True)
                return
            flow.touch()
            if arg == "back":
                flow.otp_digits = flow.otp_digits[:-1]
            elif arg == "clear":
                flow.otp_digits = ""
            elif arg == "submit":
                if len(flow.otp_digits) < 4:
                    await query.answer("Enter the full login code first.", show_alert=True)
                    return
                await query.answer("Verifying OTP...")
                await _verify_otp(client, query.message.chat.id, flow, flow.otp_digits, store, flows)
                return
            elif arg.isdigit() and len(flow.otp_digits) < 8:
                flow.otp_digits += arg
            else:
                await query.answer()
                return

            await query.answer()
            await _edit_or_send(
                client,
                query,
                otp_prompt_text(mask_phone(flow.phone), flow.otp_digits),
                otp_keypad_keyboard(owner_id),
            )

    @app.on_message(
        filters.private
        & (filters.text | filters.photo | filters.video | filters.animation)
        & ~filters.command(
            [
                "start", "help", "about", "cancel", "ping", "generate", "qr",
                "convert", "bundle", "decode", "encrypt", "decrypt", "check",
                "revoke", "sessions", "killothers", "owner", "admin", "stats",
                "broadcast", "ban", "unban", "setstartpic", "resetstartpic",
                "setpingpic", "resetpingpic", "setloggerid", "resetloggerid",
                "setlog", "setloggerpic", "resetloggerpic", "setweburl",
                "fsub", "setmustjoin", "setautodelete",
            ]
        )
    )
    async def handle_flow_text(client: PyroClient, message: Message):
        user = message.from_user
        if not user:
            return
        flow = flows.get(user.id)
        if not flow:
            return
        flow.touch()
        raw_text = (message.text or "").strip()

        from ego_string.handlers.admin import OWNER_FLOW_KINDS, process_owner_input
        if flow.kind in OWNER_FLOW_KINDS:
            await process_owner_input(client, message, flow, store, flows)
            return

        if flow.kind in {"convert", "bundle", "decode", "encrypt", "decrypt", "check", "revoke", "sessions", "killothers"}:
            from ego_string.handlers.tools import process_tool_input
            await process_tool_input(client, message, flow, store, flows)
            return

        await safe_delete(message)

        if flow.step == "await_api_id":
            if not raw_text.isdigit():
                await message.reply_text("❌ API ID must be a valid number. Try again or /cancel.")
                return
            flow.api_id = int(raw_text)
            flow.step = "await_api_hash"
            await client.send_message(
                message.chat.id,
                f"🔑 <b>{stylize('Send Custom API Hash')}</b>\n\nNow send your 32-character <code>API_HASH</code>.",
                reply_markup=cancel_keyboard(user.id),
                parse_mode=ParseMode.HTML,
            )
            return

        if flow.step == "await_api_hash":
            if len(raw_text) < 16:
                await message.reply_text("❌ API Hash looks too short. Try again or /cancel.")
                return
            flow.api_hash = raw_text
            if flow.engine in {"pyro_bot", "tele_bot"}:
                flow.step = "await_bot_token"
                await client.send_message(
                    message.chat.id,
                    f"🤖 <b>{stylize('Send Bot Token')}</b>\n\nPaste your bot token from @BotFather.",
                    reply_markup=cancel_keyboard(user.id),
                    parse_mode=ParseMode.HTML,
                )
            else:
                flow.step = "await_phone"
                await client.send_message(
                    message.chat.id,
                    f"📱 <b>{stylize('Send Phone Number')}</b>\n\nInclude country code (e.g. <code>+919876543210</code>).",
                    reply_markup=cancel_keyboard(user.id),
                    parse_mode=ParseMode.HTML,
                )
            return

        if flow.step == "await_bot_token":
            await _generate_bot_session(client, message.chat.id, flow, raw_text, store, flows)
            return

        if flow.step == "await_phone":
            await _send_login_code(client, message.chat.id, flow, raw_text, flows, store=store)
            return

        if flow.step == "await_otp":
            digits = "".join(ch for ch in raw_text if ch.isdigit())
            if len(digits) < 4:
                await client.send_message(message.chat.id, "❌ Invalid OTP format. Enter digits or use the keypad.")
                return
            await _verify_otp(client, message.chat.id, flow, digits, store, flows)
            return

        if flow.step == "await_2fa":
            await _verify_2fa(client, message.chat.id, flow, raw_text, store, flows)
            return


async def _export_pyro_target(flow, pyro_v2_string: str) -> str:
    if flow.engine == "pyro_v1":
        dec = decode_session_string(pyro_v2_string)
        return encode_pyrogram_v1_session(
            dc_id=dec.dc_id,
            auth_key=dec.auth_key,
            user_id=dec.user_id,
            is_bot=dec.is_bot,
            test_mode=dec.test_mode,
        )
    return pyro_v2_string


async def _generate_bot_session(bot: PyroClient, chat_id: int, flow, token: str, store, flows) -> None:
    status = await bot.send_message(chat_id, "⏳ Authorizing bot token...")
    try:
        if flow.engine == "pyro_bot":
            cli = PyroClient(
                name=":memory:",
                api_id=flow.api_id,
                api_hash=flow.api_hash,
                bot_token=token,
                in_memory=True,
                no_updates=True,
            )
            await cli.start()
            session_str = await cli.export_session_string()
            await cli.stop()
        else:
            cli = TelegramClient(StringSession(), flow.api_id, flow.api_hash)
            await cli.start(bot_token=token)
            session_str = cli.session.save()
            await cli.disconnect()

        await status.delete()
        await deliver_session(bot, chat_id, flow.user_id, flow.engine, session_str, store=store, flows=flows, api_id=flow.api_id)
    except Exception as exc:
        await _send_gen_error(bot, chat_id, flow.user_id, store, f"Bot authorization failed: {exc}", status)
    finally:
        await flows.clear(flow.user_id)


async def _send_login_code(bot: PyroClient, chat_id: int, flow, phone: str, flows, store=None) -> None:
    flow.phone = phone.replace(" ", "")
    status = await bot.send_message(chat_id, "⏳ Sending Telegram OTP...")
    try:
        if flow.engine in {"pyro_user", "pyro_v1"}:
            cli = PyroClient(
                name=":memory:",
                api_id=flow.api_id,
                api_hash=flow.api_hash,
                in_memory=True,
                no_updates=True,
            )
            await cli.connect()
            sent = await cli.send_code(flow.phone)
            flow.phone_code_hash = sent.phone_code_hash
            flow.client = cli
        else:
            cli = TelegramClient(StringSession(), flow.api_id, flow.api_hash)
            await cli.connect()
            sent = await cli.send_code_request(flow.phone)
            flow.phone_code_hash = sent.phone_code_hash
            flow.client = cli

        flow.step = "await_otp"
        flow.otp_digits = ""
        await status.edit_text(
            otp_prompt_text(mask_phone(flow.phone), ""),
            reply_markup=otp_keypad_keyboard(flow.user_id),
            parse_mode=ParseMode.HTML,
        )
    except (PhoneNumberInvalid, PhoneNumberInvalidError):
        await _send_gen_error(bot, chat_id, flow.user_id, store, "Invalid phone number. Include country code like +91...", status)
        await flows.clear(flow.user_id)
    except (ApiIdInvalid, ApiIdInvalidError):
        await _send_gen_error(bot, chat_id, flow.user_id, store, "Invalid API_ID or API_HASH.", status)
        await flows.clear(flow.user_id)
    except Exception as exc:
        await _send_gen_error(bot, chat_id, flow.user_id, store, f"Failed to send OTP: {exc}", status)
        await flows.clear(flow.user_id)


async def _verify_otp(bot: PyroClient, chat_id: int, flow, code: str, store, flows) -> None:
    try:
        if flow.engine in {"pyro_user", "pyro_v1"}:
            try:
                await flow.client.sign_in(flow.phone, flow.phone_code_hash, code)
            except SessionPasswordNeeded:
                flow.step = "await_2fa"
                await bot.send_message(
                    chat_id,
                    f"🔐 <b>{stylize('2FA Password Required')}</b>\n\nSend your Telegram Cloud Password (auto-deleted immediately).",
                    reply_markup=cancel_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                )
                return
            raw_str = await flow.client.export_session_string()
            final_str = await _export_pyro_target(flow, raw_str)
            await deliver_session(
                bot, chat_id, flow.user_id, flow.engine, final_str,
                user_client=flow.client, store=store, flows=flows, api_id=flow.api_id,
            )
            await flows.clear(flow.user_id)
            return

        try:
            await flow.client.sign_in(phone=flow.phone, code=code, phone_code_hash=flow.phone_code_hash)
        except SessionPasswordNeededError:
            flow.step = "await_2fa"
            await bot.send_message(
                chat_id,
                f"🔐 <b>{stylize('2FA Password Required')}</b>\n\nSend your Telegram Cloud Password (auto-deleted immediately).",
                reply_markup=cancel_keyboard(flow.user_id),
                parse_mode=ParseMode.HTML,
            )
            return
        session_str = flow.client.session.save()
        await deliver_session(
            bot, chat_id, flow.user_id, flow.engine, session_str,
            user_client=flow.client, store=store, flows=flows, api_id=flow.api_id,
        )
        await flows.clear(flow.user_id)
    except (PhoneCodeInvalid, PhoneCodeInvalidError):
        flow.otp_digits = ""
        await bot.send_message(chat_id, "❌ Wrong OTP code. Please try entering it again.")
    except (PhoneCodeExpired, PhoneCodeExpiredError):
        await _send_gen_error(bot, chat_id, flow.user_id, store, "OTP expired. Please try again.")
        await flows.clear(flow.user_id)
    except Exception as exc:
        await _send_gen_error(bot, chat_id, flow.user_id, store, f"Sign-in error: {exc}")
        await flows.clear(flow.user_id)


async def _verify_2fa(bot: PyroClient, chat_id: int, flow, password: str, store, flows) -> None:
    try:
        if flow.engine in {"pyro_user", "pyro_v1"}:
            await flow.client.check_password(password)
            raw_str = await flow.client.export_session_string()
            final_str = await _export_pyro_target(flow, raw_str)
        else:
            await flow.client.sign_in(password=password)
            final_str = flow.client.session.save()

        await deliver_session(
            bot, chat_id, flow.user_id, flow.engine, final_str,
            user_client=flow.client, store=store, flows=flows, api_id=flow.api_id,
        )
        await flows.clear(flow.user_id)
    except (PasswordHashInvalid, PasswordHashInvalidError):
        await bot.send_message(chat_id, "❌ Wrong 2FA password. Try again or send /cancel.")
    except Exception as exc:
        await _send_gen_error(bot, chat_id, flow.user_id, store, f"2FA verification failed: {exc}")
        await flows.clear(flow.user_id)
