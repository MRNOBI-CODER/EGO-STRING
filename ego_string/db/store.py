from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class DataStore:
    """Async data store supporting MongoDB (motor) with automatic local JSON fallback."""

    def __init__(self, mongo_uri: str = "", db_name: str = "ego_string_db", fallback_path: Optional[Path] = None):
        self._mongo_uri = mongo_uri.strip()
        self._db_name = db_name
        self._fallback_path = fallback_path or Path("data/store.json")
        self._client = None
        self._db = None
        self._memory: Dict[str, Any] = {
            "users": {},
            "banned": {},
            "stats": {
                "pyro_user": 0,
                "pyro_v1": 0,
                "tele_user": 0,
                "pyro_bot": 0,
                "tele_bot": 0,
                "qr_login": 0,
                "conversions": 0,
                "checks": 0,
                "revokes": 0,
                "sessions_viewed": 0,
            },
            "config": {
                "maintenance": False,
                "start_media": "",
                "ping_media": "",
            },
        }
        self.mode = "local"

    async def connect(self) -> None:
        if self._mongo_uri:
            try:
                from motor.motor_asyncio import AsyncIOMotorClient

                self._client = AsyncIOMotorClient(self._mongo_uri, serverSelectionTimeoutMS=5000)
                await self._client.admin.command("ping")
                self._db = self._client[self._db_name]
                self.mode = "mongodb"
                logger.info("Connected to MongoDB database '%s'.", self._db_name)
                return
            except Exception as exc:
                logger.warning("MongoDB connection failed (%s). Falling back to local JSON store.", exc)

        self.mode = "local"
        self._load_local()

    async def close(self) -> None:
        if self._client is not None:
            self._client.close()
        elif self.mode == "local":
            self._save_local()

    def _load_local(self) -> None:
        if self._fallback_path.exists():
            try:
                data = json.loads(self._fallback_path.read_text(encoding="utf-8"))
                for key in self._memory:
                    if key in data and isinstance(data[key], dict):
                        self._memory[key].update(data[key])
            except Exception as exc:
                logger.warning("Failed to load local store: %s", exc)

    def _save_local(self) -> None:
        try:
            self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
            self._fallback_path.write_text(json.dumps(self._memory, indent=2), encoding="utf-8")
        except Exception as exc:
            logger.warning("Failed to save local store: %s", exc)

    async def register_user(self, user_id: int, first_name: str = "", username: str = "") -> None:
        now = int(time.time())
        if self._db is not None:
            await self._db.users.update_one(
                {"_id": user_id},
                {
                    "$set": {"first_name": first_name, "username": username, "last_seen": now},
                    "$setOnInsert": {"first_seen": now},
                },
                upsert=True,
            )
            return

        key = str(user_id)
        existing = self._memory["users"].get(key, {"first_seen": now})
        existing.update({"first_name": first_name, "username": username, "last_seen": now})
        self._memory["users"][key] = existing
        self._save_local()

    async def get_all_user_ids(self) -> List[int]:
        if self._db is not None:
            cursor = self._db.users.find({}, {"_id": 1})
            return [doc["_id"] async for doc in cursor]
        return [int(k) for k in self._memory["users"].keys()]

    async def remove_user(self, user_id: int) -> None:
        if self._db is not None:
            await self._db.users.delete_one({"_id": user_id})
            return
        self._memory["users"].pop(str(user_id), None)
        self._save_local()

    async def user_count(self) -> int:
        if self._db is not None:
            return await self._db.users.count_documents({})
        return len(self._memory["users"])

    async def ban_user(self, user_id: int, reason: str = "Violation") -> None:
        if self._db is not None:
            await self._db.banned.update_one(
                {"_id": user_id},
                {"$set": {"reason": reason, "at": int(time.time())}},
                upsert=True,
            )
            return
        self._memory["banned"][str(user_id)] = {"reason": reason, "at": int(time.time())}
        self._save_local()

    async def unban_user(self, user_id: int) -> bool:
        if self._db is not None:
            res = await self._db.banned.delete_one({"_id": user_id})
            return res.deleted_count > 0
        removed = self._memory["banned"].pop(str(user_id), None) is not None
        if removed:
            self._save_local()
        return removed

    async def is_banned(self, user_id: int) -> Optional[str]:
        if self._db is not None:
            doc = await self._db.banned.find_one({"_id": user_id})
            return doc.get("reason", "Banned") if doc else None
        rec = self._memory["banned"].get(str(user_id))
        return rec.get("reason", "Banned") if rec else None

    async def banned_count(self) -> int:
        if self._db is not None:
            return await self._db.banned.count_documents({})
        return len(self._memory["banned"])

    async def increment_stat(self, metric: str, amount: int = 1) -> None:
        if self._db is not None:
            await self._db.stats.update_one(
                {"_id": "global"},
                {"$inc": {metric: amount}},
                upsert=True,
            )
            return
        self._memory["stats"][metric] = self._memory["stats"].get(metric, 0) + amount
        self._save_local()

    async def get_stats(self) -> Dict[str, int]:
        if self._db is not None:
            doc = await self._db.stats.find_one({"_id": "global"}) or {}
            return {k: int(v) for k, v in doc.items() if k != "_id"}
        return dict(self._memory["stats"])

    async def get_config(self, key: str, default: Any = None) -> Any:
        if self._db is not None:
            doc = await self._db.config.find_one({"_id": "bot_config"}) or {}
            return doc.get(key, default)
        return self._memory["config"].get(key, default)

    async def set_config(self, key: str, value: Any) -> None:
        if self._db is not None:
            await self._db.config.update_one(
                {"_id": "bot_config"},
                {"$set": {key: value}},
                upsert=True,
            )
            return
        self._memory["config"][key] = value
        self._save_local()
