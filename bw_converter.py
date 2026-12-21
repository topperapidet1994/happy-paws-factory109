"""
bw_converter.py
แปลงรูปภาพสี (PNG/JPG/WEBP) เป็นลายเส้นขาว-ดำประหยัดหมึก (Line Art) สำหรับใบงานพิมพ์
"""
import base64
import io
from PIL import Image, ImageFilter, ImageOps


def image_bytes_to_line_art_uri(
    img_bytes: bytes,
    mode: str = "line_art",  # "line_art" | "grayscale" | "high_contrast"
    threshold: int = 185,
    max_width: int = 600,
) -> str:
    img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")

    # ย่อขนาดให้เหมาะกับ PDF และไม่กินหน่วยความจำ
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)

    # พื้นหลังโปร่งใส -> ขาวล้วนก่อนแปลง
    bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
    composed = Image.alpha_composite(bg, img).convert("L")

    if mode == "grayscale":
        out = composed
    elif mode == "high_contrast":
        out = ImageOps.autocontrast(composed, cutoff=2)
    else:
        # Line Art: จับขอบ + ขาว-ดำคมชัด
        edges = composed.filter(ImageFilter.FIND_EDGES)
        inverted = ImageOps.invert(edges)
        out = inverted.point(lambda p: 255 if p > threshold else 0, mode="1").convert("L")

    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"
