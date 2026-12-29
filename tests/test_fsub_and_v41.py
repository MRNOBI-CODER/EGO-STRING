import pytest

from ego_string.config import parse_must_join_targets
from ego_string.ui.texts import must_join_text, ping_text


def test_parse_must_join_targets_variants():
    assert parse_must_join_targets("EGOxNETWORKs") == ["EGOxNETWORKs"]
    assert parse_must_join_targets("@EGOxNETWORKs") == ["EGOxNETWORKs"]
    assert parse_must_join_targets("https://t.me/EGOxNETWORKs") == ["EGOxNETWORKs"]
    assert parse_must_join_targets("@EGOxNETWORKs, -1001234567890, https://t.me/SecondChan") == [
        "EGOxNETWORKs",
        "-1001234567890",
        "SecondChan",
    ]
    assert parse_must_join_targets("off") == []
    assert parse_must_join_targets("") == []


def test_must_join_ui_and_ping_card():
    txt = must_join_text("<𝟑> User", ["@EGOxNETWORKs"], user_id=12345)
    assert "&lt;𝟑&gt; User" in txt
    assert "@EGOxNETWORKs" in txt
    assert "EGOxNETWORKs" in txt

    p = ping_text(24.5, "1h 2m", "local_json", 0, "@EGOxNETWORKs")
    assert "24.5 ms" in p
    assert "@EGOxNETWORKs" in p


def test_must_join_keyboard_structure():
    pytest.importorskip("pyrogram")
    from ego_string.ui.keyboards import must_join_keyboard

    kb = must_join_keyboard(12345, [("EGO NETWORKS", "https://t.me/EGOxNETWORKs")])
    assert len(kb.inline_keyboard) == 2
    assert kb.inline_keyboard[0][0].url == "https://t.me/EGOxNETWORKs"
    assert kb.inline_keyboard[1][0].callback_data == "u:12345:menu:verify"
