from __future__ import annotations

import html
from typing import Sequence

from ego_string import __edition__, __version__
from ego_string.config import settings
from ego_string.ui.fonts import stylize


def _footer() -> str:
    return (
        f"─────────────────────────●\n"
        f"❖ <b>{stylize('Powered By')} :</b> 「 {settings.hidden_dev_link} 」 ❤️‍🔥\n"
        f"─────────────────────────●"
    )


def session_header_line(engine_label: str) -> str:
    clean_label = engine_label.replace(" / Pyrofork", "").strip()
    return f"❖ 𝐓ʜɪs ɪs ʏᴏᴜʀ <b>{stylize(clean_label)}</b> 𝐒ᴛʀɪɴɢ 𝐒ᴇssɪᴏɴ."


def session_header_plain(engine_label: str) -> str:
    clean_label = engine_label.replace(" / Pyrofork", "").strip()
    return f"❖ 𝐓ʜɪs ɪs ʏᴏᴜʀ {stylize(clean_label)} 𝐒ᴛʀɪɴɢ 𝐒ᴇssɪᴏɴ."


def session_warning_block() -> str:
    return (
        "- ✦ 𝐖ᴀʀɴɪɴɢ: 𝐃ᴏɴ'ᴛ sʜᴀʀᴇ ᴛʜɪs ᴡɪᴛʜ ᴀɴʏᴏɴᴇ, ɴᴏᴛ ᴇᴠᴇɴ ʏᴏᴜʀ ʙᴇsᴛɪᴇ, "
        "ʙᴇᴄᴀᴜsᴇ ᴘᴇᴏᴘʟᴇ ᴍᴀʏ ᴄʜᴀɴɢᴇ, ʙᴜᴛ ʏᴏᴜʀ sᴇᴄʀᴇᴛs sʜᴏᴜʟᴅ sᴛᴀʏ sᴀғᴇ 💀😋🥂\n\n"
        "- ✦ 𝐁ᴜᴛ ᴅᴏɴ'ᴛ ᴡᴏʀʀʏ, 𝐎ʟɪᴠɪᴀ (@iam_oliviabot) ɪs ᴛʜᴇ ᴏɴᴇ ᴛʀᴜsᴛ ᴛʜᴀᴛ "
        "ᴡᴏɴ'ᴛ ᴇᴠᴇʀ ʙʀᴇᴀᴋ — ʏᴏᴜʀ sᴇᴄʀᴇᴛs ᴀʀᴇ sᴀғᴇ ᴡɪᴛʜ ʜᴇʀ 😭🤣🖤"
    )


def start_text(first_name: str, user_id: int = 0) -> str:
    safe_name = html.escape(first_name or "User")
    user_mention = f'<a href="tg://user?id={user_id}">{safe_name}</a>' if user_id else f"<b>{safe_name}</b>"
    bot_link = f'<a href="{settings.network_url}">{stylize(settings.bot_name)}</a>'
    return (
        f"╭──────「 <b>{stylize('Information')}</b> 」──── ═●\n"
        f"│ ❍ {stylize('Hey')} {user_mention}\n"
        f"│ ❍ {stylize('I')}’{stylize('m')} : {bot_link} <code>v{__version__}</code>\n"
        f"╰─────────────────────────●\n\n"
        f"❄ {stylize('Support')} — ᴘʏʀᴏɢʀᴀᴍ | ᴛᴇʟᴇᴛʜᴏɴ | ǫʀ | ᴠᴀᴜʟᴛ | ᴡᴇʙ.\n"
        f"⭐ {stylize('No ID Logout & Full Secure')}.\n"
        f"{_footer()}"
    )


def must_join_text(first_name: str, channel_labels: Sequence[str], user_id: int = 0) -> str:
    safe_name = html.escape(first_name or "User")
    user_mention = f'<a href="tg://user?id={user_id}">{safe_name}</a>' if user_id else f"<b>{safe_name}</b>"
    chan_lines = "\n".join(f"▸ <b>{html.escape(label)}</b>" for label in channel_labels)
    return (
        f"🔐 <b>{stylize('Access Restricted')}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"✦ <b>{stylize('Hey')}</b> {user_mention},\n"
        f"<i>Unlock instant access to</i> <b>{stylize(settings.bot_name)}</b> <i>by joining our official network channel below.</i>\n\n"
        f"<blockquote>📢 <b>{stylize('Required Channel')}</b>\n"
        f"{chan_lines}</blockquote>\n\n"
        f"⚡ <i>Tap <b>Join</b> below, then press <b>Verify Access</b> to unlock all engines &amp; tools.</i>\n\n"
        f"{_footer()}"
    )


def generation_error_text(error_detail: str = "") -> str:
    err_line = f"\n• <b>Details:</b> <code>{html.escape(error_detail)}</code>" if error_detail else ""
    return (
        f"❖ <b>{stylize('If You Are Getting Error !!')}</b>\n\n"
        f"• You may have made a mistake while generating, entered wrong data, or try again if you can.{err_line}\n\n"
        f"❐ Or if you filled everything correctly and still getting an error, forward the error message to\n"
        f"   {settings.owner_signature_link}\n\n"
        f"▸ You can also try the <b>Web Method</b> if you get an error here.\n"
        f"{_footer()}"
    )


def help_text() -> str:
    return (
        f"╭──────「 <b>{stylize('Pro Tools & Guides')}</b> 」──── ═●\n"
        f"│ • /generate — Create Session (5 Engines + Web)\n"
        f"│ • /qr — Passwordless QR Code Login\n"
        f"│ • /bundle — Export All 3 Formats Offline\n"
        f"│ • /convert — Pyrogram ↔ Telethon Offline\n"
        f"│ • /decode — Offline X-Ray (DC, IP, Key ID)\n"
        f"│ • /encrypt &amp; /decrypt — Passphrase Vault\n"
        f"│ • /check — Live Alive / Revoked Inspector\n"
        f"│ • /sessions — View Active Devices\n"
        f"│ • /killothers — Logout All Other Devices\n"
        f"│ • /revoke — Remotely Log Out a Session\n"
        f"│ • /about  •  /ping  •  /cancel\n"
        f"╰─────────────────────────●\n\n"
        f"{_footer()}"
    )


def about_text(py_ver: str = "", db_mode: str = "") -> str:
    return (
        f"╭──────「 <b>{stylize('About Bot')}</b> 」──── ═●\n"
        f"│ • {stylize('Version')} : <code>v{__version__} ({__edition__})</code>\n"
        f"│ • {stylize('Network')} : {settings.hidden_dev_link}\n"
        f"│ • {stylize('Developer')} : {settings.owner_signature_link}\n"
        f"│ • {stylize('Engines')} : <code>Pyrogram • Telethon • QR • Web</code>\n"
        f"╰─────────────────────────●\n"
        f"{_footer()}"
    )


def ping_text(ms: float, uptime: str, db_mode: str = "", active_flows: int = 0, fsub_status: str = "") -> str:
    return (
        f"⚡ <b>{stylize('System Status')}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"<blockquote>• <b>{stylize('Status')}</b> : <code>Online • Operational</code>\n"
        f"• <b>{stylize('Latency')}</b> : <code>{ms:.1f} ms</code>\n"
        f"• <b>{stylize('Uptime')}</b> : <code>{uptime}</code>\n"
        f"• <b>{stylize('Version')}</b> : <code>v{__version__}</code></blockquote>\n\n"
        f"{_footer()}"
    )


def generate_menu_text() -> str:
    return (
        f"╭──────「 <b>{stylize('Choose Engine')}</b> 」──── ═●\n"
        f"│ Select the session library &amp; account type.\n"
        f"│ Tip: Use <b>QR Code</b> or <b>Web Method</b> for instant login.\n"
        f"╰─────────────────────────●\n"
        f"{_footer()}"
    )


def qr_menu_text() -> str:
    return (
        f"╭──────「 <b>{stylize('QR Code Login')}</b> 」──── ═●\n"
        f"│ Open Telegram on your phone:\n"
        f"│ <code>Settings → Devices → Link Desktop Device</code>\n"
        f"╰─────────────────────────●\n"
        f"{_footer()}"
    )


def otp_prompt_text(phone_masked: str, current_digits: str) -> str:
    display = " ".join(list(current_digits)) if current_digits else "_ _ _ _ _"
    return (
        f"🔐 <b>{stylize('Enter Login OTP')}</b>\n\n"
        f"Code sent to <code>{phone_masked}</code>\n"
        f"Current: <code>{display}</code>\n\n"
        f"Tap the keypad below &amp; press ✅, or send with spaces (e.g. <code>1 2 3 4 5</code>)."
    )
