from types import SimpleNamespace

from ego_string.ui.botapi_style import has_styled_buttons, serialize_markup


def _fake_markup(rows):
    return SimpleNamespace(inline_keyboard=rows)


def _fake_btn(text, callback_data=None, url=None, style=None):
    b = SimpleNamespace(text=text, callback_data=callback_data, url=url)
    if style is not None:
        setattr(b, "_ego_style", style)
    return b


def test_botapi_94_style_serialization():
    mk = _fake_markup(
        [
            [_fake_btn("Generate", callback_data="u:1:menu:gen", style="primary")],
            [
                _fake_btn("Verify", callback_data="u:1:menu:verify", style="success"),
                _fake_btn("Cancel", callback_data="u:1:flow:cancel", style="danger"),
            ],
            [_fake_btn("Owner", url="https://t.me/EGOxCORE")],
        ]
    )
    assert has_styled_buttons(mk) is True

    data = serialize_markup(mk)
    assert data is not None
    rows = data["inline_keyboard"]
    assert rows[0][0]["style"] == "primary"
    assert rows[1][0]["style"] == "success"
    assert rows[1][1]["style"] == "danger"
    assert "style" not in rows[2][0]
    assert rows[2][0]["url"] == "https://t.me/EGOxCORE"


def test_neutral_keyboard_has_no_styled_buttons():
    mk = _fake_markup([[_fake_btn("Back", callback_data="u:1:menu:home")]])
    assert has_styled_buttons(mk) is False
    data = serialize_markup(mk)
    assert "style" not in data["inline_keyboard"][0][0]
