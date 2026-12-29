from ego_string.ui.fonts import stylize


def test_stylize_full_html_protects_code_entities_and_hidden_links():
    raw = (
        '✨ <b>EGO NETWORKS</b> &amp; <a href="https://t.me/EGOxCORE">Developer</a> '
        'via /start <code>1BQANOTEu_RAW_SESSION</code>'
    )
    out = stylize(raw)
    assert "𝐄𝐆𝐎 𝐍𝐄𝐓𝐖𝐎𝐑𝐊𝐒" in out
    assert "&amp;" in out
    assert '<a href="https://t.me/EGOxCORE">' in out
    assert "𝐃ᴇᴠᴇʟᴏᴘᴇʀ</a>" in out
    assert "/start" in out
    assert "<code>1BQANOTEu_RAW_SESSION</code>" in out
