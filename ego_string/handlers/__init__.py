from __future__ import annotations

from pyrogram import Client

from ego_string.handlers.admin import register_admin_handlers
from ego_string.handlers.generate import register_generate_handlers
from ego_string.handlers.qr_login import register_qr_handlers
from ego_string.handlers.start import register_start_handlers
from ego_string.handlers.tools import register_tool_handlers


def register_all_handlers(app: Client, store, flows, limiter) -> None:
    register_start_handlers(app, store, flows)
    register_admin_handlers(app, store, flows)
    register_qr_handlers(app, store, flows, limiter)
    register_tool_handlers(app, store, flows)
    register_generate_handlers(app, store, flows, limiter)
