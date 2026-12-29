from pathlib import Path
from types import SimpleNamespace

from ego_string.config import settings
from ego_string.ui.botapi_style import has_styled_buttons, serialize_markup
from ego_string.ui.texts import generation_error_text


def test_generation_error_card_owner_signature_escaped():
    txt = generation_error_text("PHONE_NUMBER_INVALID")
    assert "PHONE_NUMBER_INVALID" in txt
    assert "https://t.me/EGOxCORE" in txt
    # <𝟑> must be HTML-escaped so Telegram HTML parser never breaks
    assert "&lt;𝟑&gt;" in txt
    assert "Web Method" in txt
    assert "purvi" not in txt.lower()


def test_webapp_button_serialization_with_style():
    btn = SimpleNamespace(text="Generate By Web", callback_data=None, url=None, _ego_webapp_url="https://ego.onrender.com", _ego_style="primary")
    mk = SimpleNamespace(inline_keyboard=[[btn]])
    assert has_styled_buttons(mk) is True
    data = serialize_markup(mk)
    assert data["inline_keyboard"][0][0]["web_app"] == {"url": "https://ego.onrender.com"}
    assert data["inline_keyboard"][0][0]["style"] == "primary"


def test_builtin_web_mini_app_html_integrity():
    html_path = Path("ego_string/web/static/index.html")
    assert html_path.exists()
    content = html_path.read_text(encoding="utf-8")
    assert "/api/send_code" in content
    assert "/api/verify_code" in content
    assert "/api/bot_session" in content
    assert "EGO NETWORKS" in content
    assert "https://t.me/EGOxCORE" in content
    assert "https://t.me/EGOxNETWORKs" in content
    assert "teampurvi" not in content.lower()
    assert "purvi bots" not in content.lower()
