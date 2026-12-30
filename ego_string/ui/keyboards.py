from __future__ import annotations

from typing import Optional, Sequence

from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from ego_string.config import settings
from ego_string.ui.botapi_style import NATIVE_STYLE_SUPPORTED, VALID_STYLES
from ego_string.ui.fonts import stylize


from urllib.parse import urlparse


def _is_valid_https_url(url: str) -> bool:
    raw = (url or "").strip()
    if not raw.startswith("https://") or any(ch in raw for ch in (" ", "<", ">", "\n", "\r", '"', "'")):
        return False
    try:
        parsed = urlparse(raw)
        return parsed.scheme == "https" and bool(parsed.netloc) and "." in parsed.netloc
    except Exception:
        return False


def styled_btn(
    text: str,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    web_app_url: Optional[str] = None,
    style: Optional[str] = None,
) -> InlineKeyboardButton:
    """Create an InlineKeyboardButton with Telegram Bot API 9.4 color style and optional WebApp Mini App."""
    kwargs: dict = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    elif web_app_url:
        kwargs["web_app"] = WebAppInfo(url=web_app_url)
    elif url is not None:
        kwargs["url"] = url
    if style in VALID_STYLES and NATIVE_STYLE_SUPPORTED:
        kwargs["style"] = style
    btn = InlineKeyboardButton(**kwargs)
    if style in VALID_STYLES:
        setattr(btn, "_ego_style", style)
    if web_app_url:
        setattr(btn, "_ego_webapp_url", web_app_url)
    return btn


def cb(owner_id: int, action: str, arg: str = "-") -> str:
    """Ownership-locked callback data format: u:<owner_id>:<action>:<arg>."""
    return f"u:{owner_id}:{action}:{arg}"


def parse_cb(data: str) -> tuple[int, str, str] | None:
    parts = data.split(":", 3)
    if len(parts) != 4 or parts[0] != "u":
        return None
    try:
        return int(parts[1]), parts[2], parts[3]
    except ValueError:
        return None


def start_keyboard(user_id: int, web_url: str = "") -> InlineKeyboardMarkup:
    rows = [
        [
            styled_btn(
                f"⌜ {stylize('Generate Session')} ⌟",
                callback_data=cb(user_id, "menu", "gen"),
                style="primary",
            )
        ],
    ]
    if _is_valid_https_url(web_url):
        rows.append(
            [
                styled_btn(
                    f"⌜ 🌐 {stylize('Open Web Studio')} ⌟",
                    web_app_url=web_url,
                    style="success",
                )
            ]
        )
    rows.extend(
        [
            [
                styled_btn(
                    f"⌜ {stylize('Owner')} ⌟",
                    url=settings.developer_url,
                ),
                styled_btn(
                    f"⌜ {stylize('Support')} ⌟",
                    url=settings.updates_url,
                ),
            ],
            [
                styled_btn(
                    f"⌜ {stylize('Pro Tools & Vault')} ⌟",
                    callback_data=cb(user_id, "menu", "help"),
                    style="primary",
                )
            ],
        ]
    )
    return InlineKeyboardMarkup(rows)


def generate_menu_keyboard(user_id: int, web_url: str = "") -> InlineKeyboardMarkup:
    rows = [
        [
            styled_btn(
                f"🔥 {stylize('Pyrogram v2 / Pyrofork')}",
                callback_data=cb(user_id, "gen", "pyro_user"),
                style="primary",
            ),
        ],
        [
            styled_btn(
                f"⚡ {stylize('Telethon User')}",
                callback_data=cb(user_id, "gen", "tele_user"),
            ),
            styled_btn(
                f"📦 {stylize('Pyrogram v1 Legacy')}",
                callback_data=cb(user_id, "gen", "pyro_v1"),
            ),
        ],
        [
            styled_btn(
                f"🤖 {stylize('Pyrogram Bot')}",
                callback_data=cb(user_id, "gen", "pyro_bot"),
            ),
            styled_btn(
                f"🤖 {stylize('Telethon Bot')}",
                callback_data=cb(user_id, "gen", "tele_bot"),
            ),
        ],
        [
            styled_btn(
                f"📷 {stylize('Scan QR Code (No OTP)')}",
                callback_data=cb(user_id, "menu", "qr"),
                style="success",
            ),
        ],
    ]
    if _is_valid_https_url(web_url):
        rows.append(
            [
                styled_btn(
                    f"⌜ 🌐 {stylize('Generate By Web')} ⌟",
                    web_app_url=web_url,
                    style="primary",
                )
            ]
        )
    rows.append(
        [
            styled_btn(
                f"⬅️ {stylize('Back')}",
                callback_data=cb(user_id, "menu", "home"),
            )
        ]
    )
    return InlineKeyboardMarkup(rows)


def generation_error_keyboard(user_id: int, web_url: str = "") -> InlineKeyboardMarkup:
    rows = []
    if _is_valid_https_url(web_url):
        rows.append(
            [
                styled_btn(
                    f"⌜ 🌐 {stylize('Generate By Web')} ⌟",
                    web_app_url=web_url,
                    style="primary",
                )
            ]
        )
    rows.append(
        [
            styled_btn(
                f"⌜ 🔄 {stylize('Try Again')} ⌟",
                callback_data=cb(user_id, "menu", "gen"),
                style="success",
            ),
            styled_btn(
                f"⌜ ✖️ {stylize('Close')} ⌟",
                callback_data=cb(user_id, "msg", "delete"),
                style="danger",
            ),
        ]
    )
    return InlineKeyboardMarkup(rows)


def qr_menu_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                styled_btn(
                    f"🔥 {stylize('QR To Pyrogram v2')}",
                    callback_data=cb(user_id, "qr", "pyro_user"),
                    style="primary",
                ),
            ],
            [
                styled_btn(
                    f"⚡ {stylize('QR To Telethon')}",
                    callback_data=cb(user_id, "qr", "tele_user"),
                    style="primary",
                ),
            ],
            [
                styled_btn(
                    f"⬅️ {stylize('Back')}",
                    callback_data=cb(user_id, "menu", "home"),
                )
            ],
        ]
    )


def api_choice_keyboard(user_id: int, engine: str) -> InlineKeyboardMarkup:
    rows = [
        [
            styled_btn(
                f"🚀 {stylize('Use Default API (Fast)')}",
                callback_data=cb(user_id, "api_default", engine),
                style="primary",
            )
        ]
    ]
    if settings.allow_custom_api:
        rows.append(
            [
                styled_btn(
                    f"🔑 {stylize('Use Custom API ID / Hash')}",
                    callback_data=cb(user_id, "api_custom", engine),
                )
            ]
        )
    rows.append(
        [
            styled_btn(
                f"❌ {stylize('Cancel')}",
                callback_data=cb(user_id, "flow", "cancel"),
                style="danger",
            )
        ]
    )
    return InlineKeyboardMarkup(rows)


def otp_keypad_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                styled_btn("1", callback_data=cb(user_id, "otp", "1")),
                styled_btn("2", callback_data=cb(user_id, "otp", "2")),
                styled_btn("3", callback_data=cb(user_id, "otp", "3")),
            ],
            [
                styled_btn("4", callback_data=cb(user_id, "otp", "4")),
                styled_btn("5", callback_data=cb(user_id, "otp", "5")),
                styled_btn("6", callback_data=cb(user_id, "otp", "6")),
            ],
            [
                styled_btn("7", callback_data=cb(user_id, "otp", "7")),
                styled_btn("8", callback_data=cb(user_id, "otp", "8")),
                styled_btn("9", callback_data=cb(user_id, "otp", "9")),
            ],
            [
                styled_btn("⌫", callback_data=cb(user_id, "otp", "back")),
                styled_btn("0", callback_data=cb(user_id, "otp", "0")),
                styled_btn("✅", callback_data=cb(user_id, "otp", "submit"), style="success"),
            ],
            [
                styled_btn(
                    f"🔄 {stylize('Clear')}",
                    callback_data=cb(user_id, "otp", "clear"),
                    style="danger",
                ),
                styled_btn(
                    f"❌ {stylize('Cancel')}",
                    callback_data=cb(user_id, "flow", "cancel"),
                    style="danger",
                ),
            ],
        ]
    )


def session_actions_keyboard(user_id: int, cross_token: str = "", cross_label: str = "") -> InlineKeyboardMarkup:
    rows = []
    if cross_token and cross_label:
        rows.append(
            [
                styled_btn(
                    f"🔄 {stylize(f'Also Export {cross_label}')}",
                    callback_data=cb(user_id, "xexport", cross_token),
                    style="primary",
                )
            ]
        )
    rows.append(
        [
            styled_btn(
                f"🗑️ {stylize('Delete This Message Now')}",
                callback_data=cb(user_id, "msg", "delete"),
                style="danger",
            )
        ]
    )
    rows.append(
        [
            styled_btn(
                f"🏠 {stylize('Main Menu')}",
                callback_data=cb(user_id, "menu", "home"),
            )
        ]
    )
    return InlineKeyboardMarkup(rows)


def guides_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                styled_btn(f"⌜ 📷 {stylize('QR Login')} ⌟", callback_data=cb(user_id, "menu", "qr"), style="primary"),
                styled_btn(f"⌜ 📦 {stylize('3-in-1 Bundle')} ⌟", callback_data=cb(user_id, "tool", "bundle"), style="primary"),
            ],
            [
                styled_btn(f"⌜ 🔄 {stylize('Converter')} ⌟", callback_data=cb(user_id, "tool", "convert")),
                styled_btn(f"⌜ 🩺 {stylize('X-Ray Decode')} ⌟", callback_data=cb(user_id, "tool", "decode")),
            ],
            [
                styled_btn(f"⌜ 🔐 {stylize('Vault Lock')} ⌟", callback_data=cb(user_id, "tool", "encrypt"), style="primary"),
                styled_btn(f"⌜ 🔓 {stylize('Vault Unlock')} ⌟", callback_data=cb(user_id, "tool", "decrypt"), style="success"),
            ],
            [
                styled_btn(f"⌜ 🔍 {stylize('Live Check')} ⌟", callback_data=cb(user_id, "tool", "check"), style="success"),
                styled_btn(f"⌜ 📱 {stylize('Devices')} ⌟", callback_data=cb(user_id, "tool", "sessions")),
            ],
            [
                styled_btn(f"⌜ 🛡️ {stylize('Kill Others')} ⌟", callback_data=cb(user_id, "tool", "killothers"), style="danger"),
                styled_btn(f"⌜ 💣 {stylize('Revoke')} ⌟", callback_data=cb(user_id, "tool", "revoke"), style="danger"),
            ],
            [
                styled_btn(f"⌜ ⬅️ {stylize('Back')} ⌟", callback_data=cb(user_id, "menu", "home")),
            ],
        ]
    )


def back_home_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                styled_btn(
                    f"⌜ ⬅️ {stylize('Back To Menu')} ⌟",
                    callback_data=cb(user_id, "menu", "home"),
                )
            ]
        ]
    )


def cancel_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                styled_btn(
                    f"❌ {stylize('Cancel Process')}",
                    callback_data=cb(user_id, "flow", "cancel"),
                    style="danger",
                )
            ]
        ]
    )


def must_join_keyboard(user_id: int, channels: Sequence[tuple[str, str]]) -> InlineKeyboardMarkup:
    """Corner-bracket Blue Join button(s) + Green Instant Verify button for Force-Subscribe."""
    rows = []
    for label, invite_url in channels:
        rows.append(
            [
                styled_btn(
                    f"✦ {stylize(f'Join {label}')} ↗",
                    url=invite_url,
                    style="primary",
                )
            ]
        )
    rows.append(
        [
            styled_btn(
                f"✦ {stylize('Verify Access')} ✓",
                callback_data=cb(user_id, "menu", "verify"),
                style="success",
            )
        ]
    )
    return InlineKeyboardMarkup(rows)


def admin_keyboard(user_id: int, maintenance: bool) -> InlineKeyboardMarkup:
    maint_label = "Disable Maintenance" if maintenance else "Enable Maintenance"
    maint_style = "success" if maintenance else "danger"
    return InlineKeyboardMarkup(
        [
            [
                styled_btn(
                    f"📌 {stylize('Set Logger ID')}",
                    callback_data=cb(user_id, "admin", "set_logger_id"),
                    style="primary",
                ),
                styled_btn(
                    f"🖼️ {stylize('Set Logger Pic')}",
                    callback_data=cb(user_id, "admin", "set_logger_pic"),
                    style="primary",
                ),
            ],
            [
                styled_btn(
                    f"🖼️ {stylize('Set Start Pic')}",
                    callback_data=cb(user_id, "admin", "set_start_pic"),
                    style="primary",
                ),
                styled_btn(
                    f"🏓 {stylize('Set Ping Pic')}",
                    callback_data=cb(user_id, "admin", "set_ping_pic"),
                    style="primary",
                ),
            ],
            [
                styled_btn(
                    f"🌐 {stylize('Set Web URL')}",
                    callback_data=cb(user_id, "admin", "set_web_url"),
                    style="primary",
                ),
                styled_btn(
                    f"📢 {stylize('Set Force-Sub')}",
                    callback_data=cb(user_id, "admin", "set_fsub"),
                    style="primary",
                ),
            ],
            [
                styled_btn(
                    f"🗑️ {stylize('Reset Pics')}",
                    callback_data=cb(user_id, "admin", "reset_pics"),
                    style="danger",
                ),
                styled_btn(
                    f"📊 {stylize('Refresh Stats')}",
                    callback_data=cb(user_id, "admin", "stats"),
                    style="success",
                ),
            ],
            [
                styled_btn(
                    f"🛠️ {stylize(maint_label)}",
                    callback_data=cb(user_id, "admin", "toggle_maint"),
                    style=maint_style,
                ),
                styled_btn(
                    f"✖️ {stylize('Close')}",
                    callback_data=cb(user_id, "msg", "delete"),
                    style="danger",
                ),
            ],
        ]
    )
