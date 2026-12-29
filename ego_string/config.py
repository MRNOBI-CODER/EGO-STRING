from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional

from dotenv import load_dotenv

load_dotenv()


def _parse_int(value: Optional[str], default: int = 0) -> int:
    if not value:
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


def _parse_int_list(value: Optional[str]) -> List[int]:
    if not value:
        return []
    result: List[int] = []
    for part in value.replace(",", " ").split():
        try:
            result.append(int(part.strip()))
        except ValueError:
            continue
    return result


def _parse_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def parse_must_join_targets(raw: Optional[str]) -> List[str]:
    """Parse one or more Force-Subscribe channels from comma/space-separated input.

    Accepts `@EGOxNETWORKs`, `EGOxNETWORKs`, `https://t.me/EGOxNETWORKs`, or `-1001234567890`.
    """
    if not raw:
        return []
    cleaned = raw.strip()
    if cleaned.lower() in {"off", "none", "disable", "false", "0"}:
        return []
    targets: List[str] = []
    for token in cleaned.replace(",", " ").split():
        item = token.strip()
        if not item:
            continue
        for prefix in ("https://t.me/", "http://t.me/", "t.me/"):
            if item.lower().startswith(prefix):
                item = item[len(prefix) :].strip("/")
                break
        item = item.lstrip("@")
        if item and item not in targets:
            targets.append(item)
    return targets


@dataclass
class Settings:
    # Core Telegram credentials
    api_id: int = field(default_factory=lambda: _parse_int(os.getenv("API_ID"), 0))
    api_hash: str = field(default_factory=lambda: os.getenv("API_HASH", "").strip())
    bot_token: str = field(default_factory=lambda: os.getenv("BOT_TOKEN", "").strip())

    # Ownership & RBAC
    owner_id: int = field(default_factory=lambda: _parse_int(os.getenv("OWNER_ID"), 0))
    sudo_users: List[int] = field(default_factory=lambda: _parse_int_list(os.getenv("SUDO_USERS")))

    # Optional anonymized telemetry log group/channel (NEVER logs session strings or secrets)
    log_chat_id: int = field(default_factory=lambda: _parse_int(os.getenv("LOG_CHAT_ID"), 0))
    logger_media_url: str = field(default_factory=lambda: os.getenv("LOGGER_MEDIA_URL", "").strip())

    # Database (optional: falls back to local JSON automatically)
    mongo_uri: str = field(default_factory=lambda: os.getenv("MONGO_URI", "").strip())
    mongo_db_name: str = field(default_factory=lambda: os.getenv("MONGO_DB_NAME", "ego_string_db").strip())

    # Force-Subscribe (defaults to EGOxNETWORKs; supports comma-separated multi-channel or 'off')
    must_join: str = field(default_factory=lambda: os.getenv("MUST_JOIN", "EGOxNETWORKs").strip())

    # Branding, Owner Signature & Media
    bot_name: str = field(default_factory=lambda: os.getenv("BOT_NAME", "EGO STRING").strip())
    brand_name: str = field(default_factory=lambda: os.getenv("BRAND_NAME", "EGO NETWORKS").strip())
    owner_display_name: str = field(
        default_factory=lambda: os.getenv("OWNER_DISPLAY_NAME", "ᅠ𝐄ɢᴏɪsᴛɪᴄ <𝟑> !!").strip()
    )
    developer_label: str = field(default_factory=lambda: os.getenv("DEVELOPER_LABEL", "EGO NETWORKS").strip())
    developer_url: str = field(default_factory=lambda: os.getenv("DEVELOPER_URL", "https://t.me/EGOxCORE").strip())
    network_url: str = field(default_factory=lambda: os.getenv("NETWORK_URL", "https://t.me/EGOxNETWORKs").strip())

    start_media_url: str = field(default_factory=lambda: os.getenv("START_MEDIA_URL", "").strip())
    ping_media_url: str = field(default_factory=lambda: os.getenv("PING_MEDIA_URL", "").strip())

    owner_btn_text: str = field(default_factory=lambda: os.getenv("OWNER_BTN_TEXT", "Developer").strip())
    owner_btn_url: str = field(default_factory=lambda: os.getenv("OWNER_BTN_URL", "https://t.me/EGOxCORE").strip())
    updates_url: str = field(default_factory=lambda: os.getenv("UPDATES_URL", "https://t.me/EGOxNETWORKs").strip())
    support_url: str = field(default_factory=lambda: os.getenv("SUPPORT_URL", "https://t.me/EGOxNETWORKs").strip())
    source_url: str = field(default_factory=lambda: os.getenv("SOURCE_URL", "https://github.com/MRNOBI-CODER/EGO-STRING").strip())

    # Built-in Telegram Web Mini App URL (deployed from this same repo on Render/Koyeb/Railway/Heroku)
    web_app_url: str = field(default_factory=lambda: os.getenv("WEB_APP_URL", "").strip())
    github_username: str = field(default_factory=lambda: os.getenv("GITHUB_USERNAME", "MRNOBI-CODER").strip())
    developer_photo_url: str = field(
        default_factory=lambda: os.getenv(
            "DEVELOPER_PHOTO_URL", "https://PurviBox.vercel.app/1797962833496.jpg"
        ).strip()
    )

    # Security, Limits & Timeouts
    flow_timeout_seconds: int = field(default_factory=lambda: _parse_int(os.getenv("FLOW_TIMEOUT_SECONDS"), 300))
    rate_limit_seconds: int = field(default_factory=lambda: _parse_int(os.getenv("RATE_LIMIT_SECONDS"), 20))
    auto_delete_session_seconds: int = field(default_factory=lambda: _parse_int(os.getenv("AUTO_DELETE_SESSION_SECONDS"), 120))
    allow_custom_api: bool = field(default_factory=lambda: _parse_bool(os.getenv("ALLOW_CUSTOM_API"), True))

    # Health & Web Mini App server (Render / Koyeb / Railway / Heroku Web Service)
    enable_health_server: bool = field(default_factory=lambda: _parse_bool(os.getenv("ENABLE_HEALTH_SERVER"), True))
    port: int = field(default_factory=lambda: _parse_int(os.getenv("PORT"), 8080))

    @property
    def admin_ids(self) -> set[int]:
        ids = set(self.sudo_users)
        if self.owner_id:
            ids.add(self.owner_id)
        return ids

    @property
    def hidden_dev_link(self) -> str:
        """Masked HTML hyperlink pointing to EGO NETWORKS."""
        from ego_string.ui.fonts import stylize
        return f'<a href="{self.network_url}">{stylize(self.developer_label)}</a>'

    @property
    def owner_signature_link(self) -> str:
        """HTML-escaped Owner signature link (`ᅠ𝐄ɢᴏɪsᴛɪᴄ <𝟑> !!` -> https://t.me/EGOxCORE)."""
        import html
        return f'<a href="{self.developer_url}">{html.escape(self.owner_display_name)}</a>'

    def validate(self) -> None:
        missing = []
        if not self.api_id:
            missing.append("API_ID")
        if not self.api_hash:
            missing.append("API_HASH")
        if not self.bot_token:
            missing.append("BOT_TOKEN")
        if missing:
            raise RuntimeError(
                f"Missing required environment variables: {', '.join(missing)}. "
                "Copy sample.env to .env and fill them in."
            )


settings = Settings()
