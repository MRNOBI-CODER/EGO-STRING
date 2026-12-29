import pytest
from ego_string.core.security import mask_phone, mask_secret


def test_masking():
    assert mask_phone("+919876543210") == "+919****10"
    assert mask_secret("abcdef1234567890", visible=3) == "abc...890"


def test_qr_png_renders():
    pytest.importorskip("qrcode")
    from ego_string.core.qr_gen import render_qr_png

    buf = render_qr_png("tg://login?token=demo1234567890", brand="EGO NETWORKS")
    data = buf.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
