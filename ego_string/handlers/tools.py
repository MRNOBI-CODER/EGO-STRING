from __future__ import annotations

import html

from pyrogram import Client as PyroClient, filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, Message

from ego_string.config import settings
from ego_string.core.converter import convert_session_string, decode_session_string, export_all_formats
from ego_string.core.inspector import (
    inspect_session_string,
    list_active_devices,
    revoke_session_string,
    terminate_other_sessions,
)
from ego_string.core.security import safe_delete, schedule_auto_delete
from ego_string.core.vault import decrypt_session_vault, encrypt_session_vault
from ego_string.handlers.start import _edit_or_send, check_access_gates
from ego_string.ui.botapi_style import edit_styled_message, send_styled_message
from ego_string.ui.fonts import stylize
from ego_string.ui.keyboards import cancel_keyboard, parse_cb, session_actions_keyboard

ALL_TOOLS = (
    "convert",
    "bundle",
    "decode",
    "encrypt",
    "decrypt",
    "check",
    "sessions",
    "killothers",
    "revoke",
)


async def _get_auto_delete_secs(store) -> int:
    val = await store.get_config("auto_delete_seconds", None)
    if isinstance(val, int) and val >= 0:
        return val
    return settings.auto_delete_session_seconds


def _tool_prompt(tool_name: str) -> str:
    prompts = {
        "convert": (
            f"🔄 <b>{stylize('Offline Session Converter')}</b>\n\n"
            f"Send any <b>Pyrogram v1/v2</b> or <b>Telethon</b> string session and I'll convert it instantly — zero network login needed.\n"
            f"🛡️ Your input message will be deleted immediately."
        ),
        "bundle": (
            f"📦 <b>{stylize('3-in-1 Multi-Format Bundle')}</b>\n\n"
            f"Paste ANY <b>Pyrogram</b> or <b>Telethon</b> string session to export <b>Pyrogram v2 + Telethon + Pyrogram v1</b> simultaneously offline.\n"
            f"🛡️ Your input message will be deleted immediately."
        ),
        "decode": (
            f"🩺 <b>{stylize('Offline Session X-Ray Decoder')}</b>\n\n"
            f"Paste any string session to inspect its format, Data Center, region, server IP, API ID, User ID, and Auth Key Fingerprint — <b>100% offline</b>.\n"
            f"🛡️ Your input message will be deleted immediately."
        ),
        "encrypt": (
            f"🔐 <b>{stylize('Session Vault — Lock String')}</b>\n\n"
            f"<b>Step 1/2:</b> Paste the string session you want to encrypt with a personal passphrase.\n"
            f"🛡️ Uses PBKDF2-HMAC-SHA256 + Encrypt-then-MAC (100% offline). Your message is deleted immediately."
        ),
        "decrypt": (
            f"🔓 <b>{stylize('Session Vault — Unlock String')}</b>\n\n"
            f"<b>Step 1/2:</b> Paste your <code>EGO-LOCKED-v1:...</code> vault string.\n"
            f"🛡️ Your input message will be deleted immediately."
        ),
        "check": (
            f"🔍 <b>{stylize('Live Session Inspector')}</b>\n\n"
            f"Paste a <b>Pyrogram v2</b> or <b>Telethon</b> string session to check if it is still active.\n"
            f"🛡️ Your input message will be deleted immediately."
        ),
        "sessions": (
            f"📱 <b>{stylize('Active Devices Viewer')}</b>\n\n"
            f"Paste your string session to list all active logged-in devices on that account.\n"
            f"🛡️ Your input message will be deleted immediately."
        ),
        "killothers": (
            f"🛡️ <b>{stylize('Terminate All Other Devices')}</b>\n\n"
            f"Paste your active string session to <b>remotely log out every other device</b> on that account (keeps this session alive).\n"
            f"⚠️ Telegram requires the session to be at least 24 hours old.\n"
            f"🛡️ Your input message will be deleted immediately."
        ),
        "revoke": (
            f"💣 <b>{stylize('Remote Session Revoker')}</b>\n\n"
            f"Paste an old or leaked string session to <b>permanently log it out</b> from Telegram.\n"
            f"🛡️ Your input message will be deleted immediately."
        ),
    }
    return prompts[tool_name]


def register_tool_handlers(app: PyroClient, store, flows) -> None:
    @app.on_message(filters.private & filters.command(list(ALL_TOOLS)))
    async def cmd_tools(client: PyroClient, message: Message):
        user = message.from_user
        if not user:
            return
        gate = await check_access_gates(client, store, user.id, user.first_name or "User")
        if gate:
            text, kb = gate
            await send_styled_message(client, message.chat.id, text, reply_markup=kb, disable_web_page_preview=True)
            return
        tool_name = message.command[0].lower()
        await flows.start(user.id, kind=tool_name, step="await_session")
        await send_styled_message(
            client,
            message.chat.id,
            _tool_prompt(tool_name),
            reply_markup=cancel_keyboard(user.id),
        )

    @app.on_callback_query(
        filters.regex(r"^u:\d+:tool:(convert|bundle|decode|encrypt|decrypt|check|sessions|killothers|revoke)$")
    )
    async def cb_tool(client: PyroClient, query: CallbackQuery):
        parsed = parse_cb(query.data or "")
        if not parsed:
            return
        owner_id, _, tool_name = parsed
        if query.from_user.id != owner_id:
            await query.answer("This button belongs to another user.", show_alert=True)
            return

        gate = await check_access_gates(client, store, owner_id, query.from_user.first_name or "User")
        if gate:
            text, kb = gate
            await query.answer("Join required channel first!", show_alert=True)
            await _edit_or_send(client, query, text, kb)
            return

        await query.answer()
        await flows.start(owner_id, kind=tool_name, step="await_session")
        await _edit_or_send(client, query, _tool_prompt(tool_name), cancel_keyboard(owner_id))


async def process_tool_input(client: PyroClient, message: Message, flow, store, flows) -> None:
    raw = (message.text or "").strip()
    await safe_delete(message)
    auto_del = await _get_auto_delete_secs(store)

    if flow.kind == "convert":
        try:
            target_label, converted, decoded = convert_session_string(raw, default_api_id=settings.api_id or 6)
            await store.increment_stat("conversions")
            out_msg = await send_styled_message(client, 
                message.chat.id,
                (
                    f"✅ <b>{stylize('Conversion Complete!')}</b>\n\n"
                    f"• <b>Source:</b> <code>{decoded.format_name}</code> (DC {decoded.dc_id} — {decoded.dc_region})\n"
                    f"• <b>Output:</b> <code>{target_label}</code>\n"
                    f"• <b>Key ID:</b> <code>{decoded.key_fingerprint}</code>\n\n"
                    f"<b>{stylize('Converted String (Tap to Reveal):')}</b>\n"
                    f"<spoiler><code>{converted}</code></spoiler>\n\n"
                    f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
                ),
                reply_markup=session_actions_keyboard(flow.user_id),
                disable_web_page_preview=True,
            )
            await schedule_auto_delete(out_msg, auto_del)
        except Exception as exc:
            await client.send_message(
                message.chat.id,
                f"❌ <b>Conversion failed:</b> <code>{html.escape(str(exc))}</code>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            await flows.clear(flow.user_id)
        return

    if flow.kind == "bundle":
        try:
            bundle, decoded = export_all_formats(raw, default_api_id=settings.api_id or 6)
            await store.increment_stat("bundles")
            out_msg = await send_styled_message(client, 
                message.chat.id,
                (
                    f"📦 <b>{stylize('3-in-1 Session Bundle Ready!')}</b>\n\n"
                    f"• <b>Detected:</b> <code>{decoded.format_name}</code> | <b>DC {decoded.dc_id}</b> ({decoded.dc_region})\n"
                    f"• <b>Key Fingerprint:</b> <code>{decoded.key_fingerprint}</code>\n\n"
                    f"🔥 <b>Pyrogram v2 / Pyrofork:</b>\n<spoiler><code>{bundle['Pyrogram v2 / Pyrofork']}</code></spoiler>\n\n"
                    f"⚡ <b>Telethon:</b>\n<spoiler><code>{bundle['Telethon']}</code></spoiler>\n\n"
                    f"📦 <b>Pyrogram v1 Legacy:</b>\n<spoiler><code>{bundle['Pyrogram v1 Legacy']}</code></spoiler>\n\n"
                    f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
                ),
                reply_markup=session_actions_keyboard(flow.user_id),
                disable_web_page_preview=True,
            )
            await schedule_auto_delete(out_msg, auto_del)
        except Exception as exc:
            await client.send_message(
                message.chat.id,
                f"❌ <b>Bundle export failed:</b> <code>{html.escape(str(exc))}</code>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            await flows.clear(flow.user_id)
        return

    if flow.kind == "decode":
        try:
            decoded = decode_session_string(raw)
            await store.increment_stat("decodes")
            await client.send_message(
                message.chat.id,
                (
                    f"🩺 <b>{stylize('Offline Session X-Ray')}</b>\n\n"
                    f"• <b>Format:</b> <code>{decoded.format_name}</code>\n"
                    f"• <b>Data Center:</b> <code>DC {decoded.dc_id}</code> ({decoded.dc_region})\n"
                    f"• <b>Server:</b> <code>{decoded.server_ip or 'N/A'}:{decoded.port}</code>\n"
                    f"• <b>Embedded API ID:</b> <code>{decoded.api_id or 'Not embedded'}</code>\n"
                    f"• <b>Embedded User ID:</b> <code>{decoded.user_id or 'Not embedded'}</code>\n"
                    f"• <b>Bot Flag:</b> <code>{'Yes' if decoded.is_bot else 'No'}</code> | "
                    f"<b>Test Mode:</b> <code>{'Yes' if decoded.test_mode else 'No'}</code>\n"
                    f"• <b>Auth Key Fingerprint:</b> <code>{decoded.key_fingerprint}</code>\n"
                    f"• <b>Auth Key Length:</b> <code>{len(decoded.auth_key)} bytes (2048-bit)</code>\n\n"
                    f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
                ),
                reply_markup=session_actions_keyboard(flow.user_id),
                disable_web_page_preview=True,
            )
        except Exception as exc:
            await client.send_message(
                message.chat.id,
                f"❌ <b>Invalid session string:</b> <code>{html.escape(str(exc))}</code>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            await flows.clear(flow.user_id)
        return

    if flow.kind in {"encrypt", "decrypt"}:
        if flow.step == "await_session":
            if flow.kind == "encrypt":
                try:
                    decode_session_string(raw)
                except Exception as exc:
                    await client.send_message(
                        message.chat.id,
                        f"❌ <b>Not a valid Telegram string session:</b> <code>{html.escape(str(exc))}</code>",
                        parse_mode=ParseMode.HTML,
                    )
                    await flows.clear(flow.user_id)
                    return
                flow.data["vault_input"] = raw
                flow.step = "await_passphrase"
                await client.send_message(
                    message.chat.id,
                    (
                        f"🔑 <b>{stylize('Step 2/2 — Enter Passphrase')}</b>\n\n"
                        f"Send a strong passphrase (at least 4 characters) to lock this session.\n"
                        f"🛡️ Your passphrase message will be deleted immediately and is never stored."
                    ),
                    reply_markup=cancel_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                )
            else:
                flow.data["vault_input"] = raw
                flow.step = "await_passphrase"
                await client.send_message(
                    message.chat.id,
                    (
                        f"🔑 <b>{stylize('Step 2/2 — Enter Passphrase')}</b>\n\n"
                        f"Send the passphrase used to lock this vault string.\n"
                        f"🛡️ Your passphrase message will be deleted immediately."
                    ),
                    reply_markup=cancel_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                )
            return

        if flow.step == "await_passphrase":
            vault_input = flow.data.get("vault_input", "")
            try:
                if flow.kind == "encrypt":
                    locked = encrypt_session_vault(vault_input, raw)
                    await store.increment_stat("vault_ops")
                    out_msg = await send_styled_message(client, 
                        message.chat.id,
                        (
                            f"🔐 <b>{stylize('Session Locked Successfully!')}</b>\n\n"
                            f"Store this encrypted vault string anywhere safely — nobody can use it without your passphrase.\n\n"
                            f"<b>{stylize('Encrypted Vault String:')}</b>\n"
                            f"<code>{locked}</code>\n\n"
                            f"Use /decrypt anytime to unlock.\n"
                            f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
                        ),
                        reply_markup=session_actions_keyboard(flow.user_id),
                        disable_web_page_preview=True,
                    )
                    await schedule_auto_delete(out_msg, auto_del)
                else:
                    unlocked = decrypt_session_vault(vault_input, raw)
                    await store.increment_stat("vault_ops")
                    out_msg = await send_styled_message(client, 
                        message.chat.id,
                        (
                            f"🔓 <b>{stylize('Session Unlocked!')}</b>\n\n"
                            f"<b>{stylize('Original String Session (Tap to Reveal):')}</b>\n"
                            f"<spoiler><code>{unlocked}</code></spoiler>\n\n"
                            f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
                        ),
                        reply_markup=session_actions_keyboard(flow.user_id),
                        disable_web_page_preview=True,
                    )
                    await schedule_auto_delete(out_msg, auto_del)
            except Exception as exc:
                await client.send_message(
                    message.chat.id,
                    f"❌ <b>Vault error:</b> <code>{html.escape(str(exc))}</code>",
                    parse_mode=ParseMode.HTML,
                )
            finally:
                await flows.clear(flow.user_id)
            return

    if flow.kind == "check":
        status = await client.send_message(message.chat.id, "🔍 Checking session status...")
        try:
            res = await inspect_session_string(raw, settings.api_id, settings.api_hash)
            await store.increment_stat("checks")
            if res.alive:
                await status.edit_text(
                    (
                        f"🟢 <b>{stylize('Session Is Alive')}</b>\n\n"
                        f"• <b>Format:</b> <code>{res.format_name}</code>\n"
                        f"• <b>DC:</b> <code>DC {res.dc_id}</code> ({res.dc_region})\n"
                        f"• <b>Key ID:</b> <code>{res.key_fingerprint}</code>\n"
                        f"• <b>Account:</b> <code>{html.escape(res.full_name)}</code>\n"
                        f"• <b>Username:</b> <code>{res.username}</code>\n"
                        f"• <b>User ID:</b> <code>{res.user_id}</code>\n"
                        f"• <b>Phone:</b> <code>{res.phone_masked}</code>\n"
                        f"• <b>Premium:</b> <code>{'Yes' if res.is_premium else 'No'}</code>\n\n"
                        f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
                    ),
                    reply_markup=session_actions_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                )
            else:
                await status.edit_text(
                    (
                        f"🔴 <b>{stylize('Session Is Dead / Revoked')}</b>\n\n"
                        f"• <b>Format:</b> <code>{res.format_name}</code> (DC {res.dc_id})\n"
                        f"• <b>Key ID:</b> <code>{res.key_fingerprint}</code>\n"
                        f"• <b>Reason:</b> <code>{html.escape(res.error)}</code>"
                    ),
                    reply_markup=session_actions_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                )
        except Exception as exc:
            await status.edit_text(
                f"❌ <b>Invalid session string:</b> <code>{html.escape(str(exc))}</code>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            await flows.clear(flow.user_id)
        return

    if flow.kind == "sessions":
        status = await client.send_message(message.chat.id, "📱 Fetching active devices...")
        try:
            devices = await list_active_devices(raw, settings.api_id, settings.api_hash)
            await store.increment_stat("sessions_viewed")
            lines = [f"📱 <b>{stylize(f'Active Logged-In Devices ({len(devices)})')}</b>\n"]
            for idx, dev in enumerate(devices, start=1):
                tag = " <b>(This Session)</b>" if dev.current else ""
                official = " ✅" if dev.official_app else ""
                lines.append(
                    f"{idx}. <b>{html.escape(dev.device_model)}</b>{tag}{official}\n"
                    f"   <code>{html.escape(dev.app_name)}</code> | <code>{html.escape(dev.platform)}</code> | {html.escape(dev.country)} | <i>{dev.last_active}</i>"
                )
            lines.append(f"\n💡 Use /killothers to log out all other devices.")
            lines.append(f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}")
            await status.edit_text(
                "\n".join(lines),
                reply_markup=session_actions_keyboard(flow.user_id),
                disable_web_page_preview=True,
            )
        except Exception as exc:
            await status.edit_text(
                f"❌ <b>Could not fetch devices:</b> <code>{html.escape(str(exc))}</code>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            await flows.clear(flow.user_id)
        return

    if flow.kind == "killothers":
        status = await client.send_message(message.chat.id, "🛡️ Terminating all other active devices...")
        try:
            ok, msg_note = await terminate_other_sessions(raw, settings.api_id, settings.api_hash)
            if ok:
                await store.increment_stat("killothers")
                await status.edit_text(
                    (
                        f"✅ <b>{stylize('Other Devices Terminated!')}</b>\n\n"
                        f"• <b>Status:</b> <code>{html.escape(msg_note)}</code>\n"
                        f"• Only the current session remains logged in.\n\n"
                        f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
                    ),
                    reply_markup=session_actions_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                )
            else:
                await status.edit_text(
                    f"⚠️ <b>Result:</b> <code>{html.escape(msg_note)}</code>",
                    reply_markup=session_actions_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                )
        except Exception as exc:
            await status.edit_text(
                f"❌ <b>Operation failed:</b> <code>{html.escape(str(exc))}</code>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            await flows.clear(flow.user_id)
        return

    if flow.kind == "revoke":
        status = await client.send_message(message.chat.id, "💣 Revoking session...")
        try:
            ok, msg_note = await revoke_session_string(raw, settings.api_id, settings.api_hash)
            if ok:
                await store.increment_stat("revokes")
                await status.edit_text(
                    (
                        f"✅ <b>{stylize('Session Revoked Permanently!')}</b>\n\n"
                        f"• <b>Status:</b> <code>{html.escape(msg_note)}</code>\n"
                        f"• This string session can no longer access the account.\n\n"
                        f"⚡ <b>{stylize('Powered By')}:</b> {settings.hidden_dev_link}"
                    ),
                    reply_markup=session_actions_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                )
            else:
                await status.edit_text(
                    f"⚠️ <b>Revoke Result:</b> <code>{html.escape(msg_note)}</code>",
                    reply_markup=session_actions_keyboard(flow.user_id),
                    parse_mode=ParseMode.HTML,
                )
        except Exception as exc:
            await status.edit_text(
                f"❌ <b>Revoke failed:</b> <code>{html.escape(str(exc))}</code>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            await flows.clear(flow.user_id)
