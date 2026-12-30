from __future__ import annotations

import asyncio
import logging
import secrets
import time
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel
import uvicorn

from ego_string import __brand__, __edition__, __version__
from ego_string.config import settings
from ego_string.core.logger_helper import send_log
from ego_string.ui.texts import session_header_plain, session_warning_block
from ego_string.core.converter import convert_session_string

logger = logging.getLogger(__name__)
BOOT_TIME = time.time()
STATIC_DIR = Path(__file__).parent / "static"
STATIC_INDEX = STATIC_DIR / "index.html"


class SendCodePayload(BaseModel):
    library: str = "pyrogram"  # "pyrogram" or "telethon"
    api_id: int
    api_hash: str
    phone: str


class VerifyCodePayload(BaseModel):
    token: str
    code: str = ""
    password: str = ""


class BotSessionPayload(BaseModel):
    library: str = "pyrogram"  # "pyrogram" or "telethon"
    api_id: int
    api_hash: str
    bot_token: str


class _WebFlowStore:
    """Short-lived in-memory Web Mini App auth sessions (auto-purged after 5 minutes)."""

    def __init__(self, ttl: int = 300) -> None:
        self.ttl = ttl
        self._items: Dict[str, Dict[str, Any]] = {}

    async def cleanup(self) -> None:
        now = time.time()
        expired = [k for k, v in self._items.items() if now - v["created"] > self.ttl]
        for k in expired:
            item = self._items.pop(k, None)
            if item and item.get("client"):
                try:
                    await item["client"].disconnect()
                except Exception:
                    pass

    def put(self, data: Dict[str, Any]) -> str:
        tok = secrets.token_urlsafe(18)
        data["created"] = time.time()
        self._items[tok] = data
        return tok

    def get(self, token: str) -> Dict[str, Any] | None:
        return self._items.get(token)

    async def pop_and_disconnect(self, token: str) -> None:
        item = self._items.pop(token, None)
        if item and item.get("client"):
            try:
                await item["client"].disconnect()
            except Exception:
                pass


def create_health_app(flow_manager, store, bot=None) -> FastAPI:
    app = FastAPI(title="EGO-STRING Web & Health", version=__version__)
    web_flows = _WebFlowStore(ttl=300)

    @app.get("/", response_class=HTMLResponse)
    async def index():
        if STATIC_INDEX.exists():
            return HTMLResponse(STATIC_INDEX.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>EGO-STRING Web Generator</h1>")


    @app.get("/static/{filename}")
    async def static_asset(filename: str):
        safe_name = Path(filename).name
        target = STATIC_DIR / safe_name
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="Asset not found")
        return FileResponse(target)

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "service": "EGO-STRING",
            "brand": __brand__,
            "edition": __edition__,
            "version": __version__,
            "uptime_seconds": int(time.time() - BOOT_TIME),
        }

    @app.get("/api/config")
    async def api_config():
        return JSONResponse(
            {
                "bot_name": settings.bot_name,
                "brand_name": settings.brand_name,
                "owner_name": settings.owner_display_name,
                "developer_url": settings.developer_url,
                "network_url": settings.network_url,
                "github_username": settings.github_username,
                "developer_photo": settings.developer_photo_url,
                "version": __version__,
            }
        )

    @app.post("/api/send_code")
    async def api_send_code(body: SendCodePayload):
        await web_flows.cleanup()
        from telethon import TelegramClient
        from telethon.sessions import StringSession

        phone = body.phone.strip().replace(" ", "")
        if not phone.startswith("+") or len(phone) < 8:
            raise HTTPException(status_code=400, detail="Enter a valid phone number with country code (e.g. +919876543210).")

        cli = TelegramClient(StringSession(), int(body.api_id), body.api_hash.strip())
        try:
            await cli.connect()
            sent = await cli.send_code_request(phone)
            token = web_flows.put(
                {
                    "client": cli,
                    "phone": phone,
                    "phone_code_hash": sent.phone_code_hash,
                    "api_id": int(body.api_id),
                    "library": body.library.lower().strip(),
                    "need_2fa": False,
                }
            )
            return {"ok": True, "token": token, "message": "OTP sent to your Telegram account."}
        except Exception as exc:
            try:
                await cli.disconnect()
            except Exception:
                pass
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/verify_code")
    async def api_verify_code(body: VerifyCodePayload):
        await web_flows.cleanup()
        from telethon.errors import SessionPasswordNeededError

        item = web_flows.get(body.token)
        if not item:
            raise HTTPException(status_code=400, detail="Session expired. Please tap Send Code again.")

        cli = item["client"]
        try:
            if not item.get("need_2fa"):
                code = body.code.replace(" ", "").replace("-", "").strip()
                if not code:
                    raise HTTPException(status_code=400, detail="Please enter the OTP code.")
                try:
                    await cli.sign_in(phone=item["phone"], code=code, phone_code_hash=item["phone_code_hash"])
                except SessionPasswordNeededError:
                    item["need_2fa"] = True
                    return {"ok": True, "need_2fa": True, "message": "2FA Password required."}
            else:
                if not body.password:
                    raise HTTPException(status_code=400, detail="Please enter your 2FA password.")
                await cli.sign_in(password=body.password)

            tele_str = cli.session.save()
            lib = item["library"]
            if lib == "pyrogram":
                _, final_str, _ = convert_session_string(tele_str, default_api_id=item["api_id"])
                label = "Pyrogram v2 / Pyrofork"
            else:
                final_str = tele_str
                label = "Telethon"

            try:
                await cli.send_message(
                    "me",
                    f"{session_header_plain(label)}\n\n"
                    f"`{final_str}`\n\n"
                    f"{session_warning_block()}",
                )
            except Exception:
                pass

            await web_flows.pop_and_disconnect(body.token)
            if store is not None:
                await store.increment_stat("pyro_user" if lib == "pyrogram" else "tele_user")
            await send_log(
                bot,
                store,
                (
                    f"⚡ <b>Web Studio Session Generated</b>\n\n"
                    f"• <b>Engine:</b> <code>{label}</code>\n"
                    f"• <b>Method:</b> <code>Web Mini App</code>\n"
                    f"• <b>Network:</b> {settings.hidden_dev_link}"
                ),
            )
            return {"ok": True, "need_2fa": False, "library": label, "session_string": final_str}
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/bot_session")
    async def api_bot_session(body: BotSessionPayload):
        from telethon import TelegramClient
        from telethon.sessions import StringSession

        cli = TelegramClient(StringSession(), int(body.api_id), body.api_hash.strip())
        try:
            await cli.connect()
            await cli.sign_in(bot_token=body.bot_token.strip())
            tele_str = cli.session.save()
            lib = body.library.lower().strip()
            if lib == "pyrogram":
                _, final_str, _ = convert_session_string(tele_str, default_api_id=int(body.api_id))
                label = "Pyrogram Bot"
            else:
                final_str = tele_str
                label = "Telethon Bot"
            if store is not None:
                await store.increment_stat("pyro_bot" if lib == "pyrogram" else "tele_bot")
            await send_log(
                bot,
                store,
                (
                    f"🤖 <b>Web Studio Bot Session Generated</b>\n\n"
                    f"• <b>Engine:</b> <code>{label}</code>\n"
                    f"• <b>Method:</b> <code>Web Mini App</code>\n"
                    f"• <b>Network:</b> {settings.hidden_dev_link}"
                ),
            )
            return {"ok": True, "library": label, "session_string": final_str}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        finally:
            try:
                await cli.disconnect()
            except Exception:
                pass

    return app


async def start_health_server(flow_manager, store, port: int, bot=None) -> asyncio.Task:
    app = create_health_app(flow_manager, store, bot=bot)
    config = uvicorn.Config(app, host="0.0.0.0", port=port, log_level="warning")
    server = uvicorn.Server(config)
    logger.info("Web Mini App & Health server listening on 0.0.0.0:%s", port)
    return asyncio.create_task(server.serve())
