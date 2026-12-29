from pathlib import Path
import pytest

from ego_string.core.ratelimit import CooldownLimiter
from ego_string.core.state import FlowManager
from ego_string.db.store import DataStore


@pytest.mark.asyncio
async def test_local_store_and_cross_export(tmp_path: Path):
    store = DataStore(mongo_uri="", fallback_path=tmp_path / "store.json")
    await store.connect()
    await store.register_user(101, "Raj", "mrxjatav")
    assert await store.user_count() == 1
    await store.increment_stat("revokes", 2)
    assert (await store.get_stats())["revokes"] == 2
    await store.close()

    flows = FlowManager(timeout_seconds=60)
    tok = flows.stash_cross_export(101, "Telethon", "1DEMOSTRING", ttl=60)
    assert flows.pop_cross_export(999, tok) is None
    tok2 = flows.stash_cross_export(101, "Telethon", "1DEMOSTRING", ttl=60)
    item = flows.pop_cross_export(101, tok2)
    assert item is not None and item.converted_string == "1DEMOSTRING"

    lim = CooldownLimiter(cooldown_seconds=10)
    lim.mark(101)
    assert lim.remaining(101) >= 1
