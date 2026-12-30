from __future__ import annotations

import asyncio
import logging

from pyrogram import Client, idle
from pyrogram.types import BotCommand

from ego_string import __brand__, __edition__, __version__
from ego_string.config import settings
from ego_string.core.logger_helper import send_log
from ego_string.core.ratelimit import CooldownLimiter
from ego_string.core.state import FlowManager
from ego_string.db.store import DataStore
from ego_string.handlers import register_all_handlers

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logging.getLogger("pyrogram").setLevel(logging.WARNING)
logging.getLogger("telethon").setLevel(logging.WARNING)
logger = logging.getLogger("ego_string")


async def _periodic_cleanup(flows: FlowManager) -> None:
    while True:
        await asyncio.sleep(60)
        removed = await flows.cleanup_stale()
        if removed:
            logger.info("Cleaned %s stale user flow(s).", removed)


async def _register_bot_commands(app: Client) -> None:
    try:
        await app.set_bot_commands(
            [
                BotCommand("start", "Open EGO STRING dashboard"),
                BotCommand("generate", "Generate Pyrogram / Telethon session"),
                BotCommand("qr", "Passwordless QR Code login"),
                BotCommand("bundle", "Export All 3 formats offline"),
                BotCommand("convert", "Offline Pyrogram <-> Telethon converter"),
                BotCommand("decode", "Offline X-Ray (DC, IP, Key ID)"),
                BotCommand("encrypt", "Lock string session with passphrase"),
                BotCommand("decrypt", "Unlock encrypted vault string"),
                BotCommand("check", "Check if a string session is alive"),
                BotCommand("sessions", "List active logged-in devices"),
                BotCommand("killothers", "Log out all other active devices"),
                BotCommand("revoke", "Remotely log out a string session"),
                BotCommand("about", "About EGO STRING & EGO NETWORKS"),
                BotCommand("ping", "Check bot latency & uptime"),
                BotCommand("cancel", "Cancel current process"),
            ]
        )
    except Exception as exc:
        logger.warning("Could not set bot commands: %s", exc)


async def run() -> None:
    settings.validate()

    store = DataStore(mongo_uri=settings.mongo_uri, db_name=settings.mongo_db_name)
    await store.connect()

    flows = FlowManager(timeout_seconds=settings.flow_timeout_seconds)
    limiter = CooldownLimiter(cooldown_seconds=settings.rate_limit_seconds)

    app = Client(
        name="ego_string_bot",
        api_id=settings.api_id,
        api_hash=settings.api_hash,
        bot_token=settings.bot_token,
        in_memory=True,
    )
    register_all_handlers(app, store, flows, limiter)

    health_task = None
    if settings.enable_health_server:
        from ego_string.web.health import start_health_server
        health_task = await start_health_server(flows, store, settings.port, bot=app)

    cleanup_task = asyncio.create_task(_periodic_cleanup(flows))

    await app.start()
    await _register_bot_commands(app)
    me = await app.get_me()
    logger.info(
        "%s v%s (%s | %s) started as @%s (db=%s)",
        settings.bot_name,
        __version__,
        __edition__,
        __brand__,
        me.username,
        store.mode,
    )
    await send_log(
        app,
        store,
        (
            f"🚀 <b>{settings.bot_name} Started</b>\n\n"
            f"• <b>Bot:</b> @{me.username}\n"
            f"• <b>Version:</b> <code>v{__version__} ({__edition__})</code>\n"
            f"• <b>Status:</b> <code>Online • Ready</code>\n"
            f"• <b>Network:</b> {settings.hidden_dev_link}"
        ),
    )

    try:
        await idle()
    finally:
        cleanup_task.cancel()
        if health_task:
            health_task.cancel()
        await app.stop()
        await store.close()
        logger.info("Shutdown complete.")


if __name__ == "__main__":
    asyncio.run(run())
