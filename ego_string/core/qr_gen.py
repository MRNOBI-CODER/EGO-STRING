from __future__ import annotations

import io

import qrcode
from PIL import Image, ImageDraw


def render_qr_png(url: str, brand: str = "EGO NETWORKS") -> io.BytesIO:
    """Render a crisp dark-framed QR code PNG in memory."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=3,
    )
    qr.add_data(url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGB")

    pad_x = 36
    pad_top = 36
    pad_bottom = 66
    canvas = Image.new("RGB", (qr_img.width + pad_x * 2, qr_img.height + pad_top + pad_bottom), "#0B1120")

    draw = ImageDraw.Draw(canvas)
    draw.rectangle(
        [pad_x - 10, pad_top - 10, pad_x + qr_img.width + 10, pad_top + qr_img.height + 10],
        fill="#FFFFFF",
    )
    canvas.paste(qr_img, (pad_x, pad_top))

    footer = f"{brand}  |  SCAN IN TELEGRAM"
    bbox = draw.textbbox((0, 0), footer)
    text_w = bbox[2] - bbox[0]
    text_x = max(12, (canvas.width - text_w) // 2)
    text_y = pad_top + qr_img.height + 24
    draw.text((text_x, text_y), footer, fill="#94A3B8")

    buf = io.BytesIO()
    buf.name = "ego_qr_login.png"
    canvas.save(buf, format="PNG")
    buf.seek(0)
    return buf
