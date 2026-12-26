from __future__ import annotations

import io
import math
import random
import re
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageOps
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

BBox = Tuple[float, float, float, float]  # normalized (x0, y0, x1, y1) in [0, 1]
PAGE_W, PAGE_H = letter  # 612 x 792 pt (8.5 x 11 in)


@dataclass
class QuestionCard:
    qid: int
    card_bbox: BBox
    kind: str = "ten_frame_tf"  # "ten_frame_tf" | "picture_count" | "fill_box"
    visual_bbox: Optional[BBox] = None
    dots_count: int = 5
    shown_value: int = 5
    options: List[str] = field(default_factory=lambda: ["True", "False"])
    answer: str = "True"
    confidence: float = 1.0
    debug_label: str = ""


@dataclass
class DetectionResult:
    page_size: Tuple[int, int]
    cards: List[QuestionCard]
    warnings: List[str] = field(default_factory=list)


def _clamp_bbox(b: BBox) -> BBox:
    x0, y0, x1, y1 = b
    x0 = max(0.0, min(1.0, x0))
    y0 = max(0.0, min(1.0, y0))
    x1 = max(x0 + 0.01, min(1.0, x1))
    y1 = max(y0 + 0.01, min(1.0, y1))
    return (x0, y0, x1, y1)


def suppress_nested_boxes(boxes: List[BBox], containment_thresh: float = 0.72) -> List[BBox]:
    """ตัดกรอบย่อยที่อยู่ข้างในกรอบใหญ่ทิ้ง เพื่อกันอาการแตกเป็น 16-20 parts"""
    ordered = sorted(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    kept: List[BBox] = []
    for box in ordered:
        ax0, ay0, ax1, ay1 = _clamp_bbox(box)
        area_a = max(1e-9, (ax1 - ax0) * (ay1 - ay0))
        nested = False
        for k in kept:
            kx0, ky0, kx1, ky1 = k
            ix0, iy0 = max(ax0, kx0), max(ay0, ky0)
            ix1, iy1 = min(ax1, kx1), min(ay1, ky1)
            if ix1 > ix0 and iy1 > iy0:
                inter = (ix1 - ix0) * (iy1 - iy0)
                if (inter / area_a) >= containment_thresh:
                    nested = True
                    break
        if not nested:
            kept.append((ax0, ay0, ax1, ay1))
    return kept


def sort_reading_order(boxes: List[BBox], row_tolerance: float = 0.06) -> List[BBox]:
    """เรียงการ์ดตามแถว (บนลงล่าง) แล้วซ้ายไปขวา"""
    items = []
    for b in boxes:
        cy = (b[1] + b[3]) * 0.5
        cx = (b[0] + b[2]) * 0.5
        items.append((cy, cx, b))
    items.sort(key=lambda t: t[0])

    rows: List[List[Tuple[float, float, BBox]]] = []
    for cy, cx, b in items:
        if not rows or abs(cy - rows[-1][0][0]) > row_tolerance:
            rows.append([(cy, cx, b)])
        else:
            rows[-1].append((cy, cx, b))

    sorted_boxes: List[BBox] = []
    for row in rows:
        row.sort(key=lambda t: (t[1], t[2][0]))
        sorted_boxes.extend([t[2] for t in row])
    return sorted_boxes


def _detect_card_boxes_cv(gray: Image.Image) -> List[BBox]:
    """ตรวจจับกรอบการ์ดโจทย์ด้วย morphological projection โดยไม่พึ่ง OpenCV/Gemini"""
    w, h = gray.size
    # มองหาแนวนอนของเส้นขอบการ์ด (ตัดส่วนหัวด้านบน 14% และท้าย 4%)
    top_cut = int(h * 0.14)
    bot_cut = int(h * 0.96)
    crop = gray.crop((int(w * 0.04), top_cut, int(w * 0.96), bot_cut))
    cw, ch = crop.size

    # แปลงเป็นขาวดำเข้มเพื่อหาเส้นขอบ
    bw = crop.point(lambda p: 255 if p < 170 else 0)
    px = bw.load()

    row_counts = []
    for y in range(ch):
        cnt = sum(1 for x in range(0, cw, 2) if px[x, y] > 0)
        row_counts.append(cnt / max(1, cw // 2))

    # รวมแถวที่มีเส้นขอบแนวนอนเป็น bands
    bands: List[Tuple[int, int]] = []
    in_band = False
    start = 0
    for y, ratio in enumerate(row_counts):
        if ratio > 0.35 and not in_band:
            in_band = True
            start = y
        elif ratio <= 0.20 and in_band:
            if y - start >= 6:
                bands.append((start, y))
            in_band = False
    if in_band and ch - start >= 6:
        bands.append((start, ch))

    # สร้างกรอบการ์ดจากคู่เส้นบน-ล่าง (หรือ fallback เป็นกริด 2 คอลัมน์)
    raw_boxes: List[BBox] = []
    if len(bands) >= 4:
        # จับคู่เส้นแนวนอนที่ห่างกันพอเหมาะ (ประมาณ 8% - 28% ของความสูงหน้า)
        y_lines = [((a + b) * 0.5 + top_cut) / h for a, b in bands]
        # กรองเส้นที่ชิดกันเกินไป
        merged_lines: List[float] = []
        for yl in y_lines:
            if not merged_lines or yl - merged_lines[-1] > 0.04:
                merged_lines.append(yl)

        for i in range(len(merged_lines) - 1):
            y0, y1 = merged_lines[i], merged_lines[i + 1]
            if 0.07 <= (y1 - y0) <= 0.28:
                # ตรวจว่ามีเส้นแบ่งกลางหน้า (คอลัมน์ซ้าย/ขวา) หรือไม่
                mid_dark = sum(
                    1
                    for y in range(int(y0 * h) + 4, int(y1 * h) - 4, 3)
                    if gray.getpixel((int(w * 0.5), y)) < 150
                )
                total_samples = max(1, (int(y1 * h) - int(y0 * h) - 8) // 3)
                if mid_dark / total_samples > 0.45:
                    raw_boxes.append(_clamp_bbox((0.05, y0, 0.495, y1)))
                    raw_boxes.append(_clamp_bbox((0.505, y0, 0.95, y1)))
                else:
                    raw_boxes.append(_clamp_bbox((0.05, y0, 0.95, y1)))

    if len(raw_boxes) < 4:
        # Fallback กริด 2x5 มาตรฐานสำหรับใบงาน Ten Frames
        cols = [0.05, 0.50]
        col_w = 0.44
        y_start = 0.19
        row_h = 0.145
        for r in range(5):
            for c in range(2):
                x0 = cols[c]
                y0 = y_start + r * row_h
                raw_boxes.append(_clamp_bbox((x0, y0, x0 + col_w, y0 + row_h - 0.008)))

    deduped = suppress_nested_boxes(raw_boxes, containment_thresh=0.72)
    return sort_reading_order(deduped)


def _estimate_dots_in_card(gray: Image.Image, card_bbox: BBox) -> int:
    """นับจำนวนจุดทึบคร่าวๆ ในโซนภาพของการ์ด (จำกัดช่วง 0..10)"""
    w, h = gray.size
    x0, y0, x1, y1 = card_bbox
    vx0 = int((x0 + (x1 - x0) * 0.18) * w)
    vx1 = int((x0 + (x1 - x0) * 0.82) * w)
    vy0 = int((y0 + (y1 - y0) * 0.12) * h)
    vy1 = int((y0 + (y1 - y0) * 0.62) * h)
    if vx1 <= vx0 or vy1 <= vy0:
        return 5

    patch = gray.crop((vx0, vy0, vx1, vy1))
    bw = patch.point(lambda p: 1 if p < 95 else 0)
    pw, ph = bw.size
    px = bw.load()
    visited = bytearray(pw * ph)
    blobs = 0

    for y in range(1, ph - 1):
        for x in range(1, pw - 1):
            idx = y * pw + x
            if px[x, y] and not visited[idx]:
                # BFS ขนาดเล็กเฉพาะ blob ที่น่าจะเป็นจุด Ten Frame
                stack = [(x, y)]
                visited[idx] = 1
                area = 0
                min_x = max_x = x
                min_y = max_y = y
                while stack:
                    cx, cy = stack.pop()
                    area += 1
                    if cx < min_x: min_x = cx
                    if cx > max_x: max_x = cx
                    if cy < min_y: min_y = cy
                    if cy > max_y: max_y = cy
                    if area > 4000:
                        break
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < pw and 0 <= ny < ph:
                            nidx = ny * pw + nx
                            if px[nx, ny] and not visited[nidx]:
                                visited[nidx] = 1
                                stack.append((nx, ny))
                bw_box = max_x - min_x + 1
                bh_box = max_y - min_y + 1
                if 8 <= area <= 2500 and 0.55 <= (bw_box / max(1, bh_box)) <= 1.8:
                    blobs += 1

    return max(0, min(10, blobs))


def analyze_worksheet_image(image_bytes: bytes, default_kind: str = "ten_frame_tf") -> DetectionResult:
    """วิเคราะห์ใบงานแบบ Card-first คืนค่า QuestionCard ที่สะอาดและไม่ซ้อนกัน"""
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img).convert("RGB")
    gray = img.convert("L")

    card_boxes = _detect_card_boxes_cv(gray)
    cards: List[QuestionCard] = []
    warnings: List[str] = []

    for idx, bbox in enumerate(card_boxes, start=1):
        x0, y0, x1, y1 = bbox
        cw = x1 - x0
        ch = y1 - y0
        visual_bbox = _clamp_bbox((x0 + cw * 0.16, y0 + ch * 0.10, x1 - cw * 0.16, y0 + ch * 0.64))
        dots = _estimate_dots_in_card(gray, bbox)
        shown = max(0, min(10, dots + random.choice([-1, 0, 0, 1]))) if default_kind == "ten_frame_tf" else dots
        ans = "True" if dots == shown else "False"

        cards.append(
            QuestionCard(
                qid=idx,
                card_bbox=bbox,
                kind=default_kind,
                visual_bbox=visual_bbox,
                dots_count=dots,
                shown_value=shown,
                options=["True", "False"] if default_kind == "ten_frame_tf" else [],
                answer=ans if default_kind == "ten_frame_tf" else str(dots),
                confidence=0.92,
                debug_label=f"#{idx} {default_kind}",
            )
        )

    if len(cards) == 0:
        warnings.append("ไม่พบกรอบการ์ดโจทย์ในภาพ")
    return DetectionResult(page_size=img.size, cards=cards, warnings=warnings)


def sanitize_render_text(text: str) -> str:
    """กันป้าย debug เช่น [picture_count · 16 parts] หรือ #13 pc หลุดเข้าใบงานจริง"""
    cleaned = re.sub(r"\[[^\]]*parts[^\]]*\]", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"#\d+\s*pc\b", "", cleaned, flags=re.IGNORECASE)
    return " ".join(cleaned.split()).strip()


def validate_cards_qa(cards: List[QuestionCard], expected_count: Optional[int] = None) -> List[str]:
    """QA Gate ก่อนเรนเดอร์ PDF/ZIP"""
    issues: List[str] = []
    if not cards:
        issues.append("ไม่มีการ์ดโจทย์ให้สร้าง")
        return issues
    if expected_count and abs(len(cards) - expected_count) > 4:
        issues.append(f"จำนวนการ์ด ({len(cards)}) ต่างจากที่ตั้งไว้ ({expected_count}) มากเกินไป")
    seen_ids = set()
    for c in cards:
        if c.qid in seen_ids:
            issues.append(f"เลขข้อซ้ำ: {c.qid}")
        seen_ids.add(c.qid)
        if c.kind == "ten_frame_tf" and not (0 <= c.dots_count <= 10):
            issues.append(f"ข้อ {c.qid}: dots_count นอกช่วง 0-10")
    return issues


def draw_ten_frame_image(dots_count: int, width: int = 560, height: int = 210) -> Image.Image:
    """วาด Ten Frame 2x5 คมชัดสำหรับใส่ในการ์ด (ไม่ยืดสัดส่วน)"""
    dots_count = max(0, min(10, int(dots_count)))
    im = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(im)

    pad_x, pad_y = 14, 14
    grid_w = width - pad_x * 2
    grid_h = height - pad_y * 2
    cell_w = grid_w / 5.0
    cell_h = grid_h / 2.0

    # กรอบนอก
    draw.rectangle([pad_x, pad_y, pad_x + grid_w, pad_y + grid_h], outline="#1E293B", width=3)
    for c in range(1, 5):
        x = pad_x + c * cell_w
        draw.line([(x, pad_y), (x, pad_y + grid_h)], fill="#334155", width=2)
    draw.line([(pad_x, pad_y + cell_h), (pad_x + grid_w, pad_y + cell_h)], fill="#334155", width=2)

    radius = int(min(cell_w, cell_h) * 0.28)
    for i in range(dots_count):
        r = i // 5
        c = i % 5
        cx = pad_x + (c + 0.5) * cell_w
        cy = pad_y + (r + 0.5) * cell_h
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill="#0F172A")
    return im


def render_overlay_debug_image(image_bytes: bytes, cards: List[QuestionCard]) -> Image.Image:
    """โหมด Debug เท่านั้น: แสดงกรอบการ์ดแบบไม่ซ้อนทับ"""
    base = Image.open(io.BytesIO(image_bytes))
    base = ImageOps.exif_transpose(base).convert("RGB")
    w, h = base.size
    draw = ImageDraw.Draw(base)
    for c in cards:
        x0, y0, x1, y1 = [
            int(c.card_bbox[0] * w),
            int(c.card_bbox[1] * h),
            int(c.card_bbox[2] * w),
            int(c.card_bbox[3] * h),
        ]
        draw.rectangle([x0, y0, x1, y1], outline="#DC2626", width=3)
        label = sanitize_render_text(c.debug_label or f"#{c.qid} {c.kind}")
        draw.rectangle([x0, max(0, y0 - 22), x0 + max(90, len(label) * 9), y0], fill="#DC2626")
        draw.text((x0 + 6, max(2, y0 - 20)), label, fill="#FFFFFF")
    return base


def generate_regenerated_cards(
    template_cards: List[QuestionCard],
    seed: int = 1,
    min_dots: int = 0,
    max_dots: int = 10,
) -> List[QuestionCard]:
    """สร้างชุดโจทย์ใหม่ตามโครงสร้างต้นฉบับ โดยเปลี่ยนจุด/Shown/เฉลย แบบไม่ซ้ำติดกัน"""
    rng = random.Random(seed)
    out: List[QuestionCard] = []
    prev_dots = -1
    for c in template_cards:
        choices = list(range(min_dots, max_dots + 1))
        if prev_dots in choices and len(choices) > 1:
            choices.remove(prev_dots)
        dots = rng.choice(choices)
        prev_dots = dots

        is_true = rng.choice([True, False])
        if is_true:
            shown = dots
        else:
            alt = [n for n in range(min_dots, max_dots + 1) if n != dots]
            shown = rng.choice(alt) if alt else dots

        out.append(
            QuestionCard(
                qid=c.qid,
                card_bbox=c.card_bbox,
                kind=c.kind,
                visual_bbox=c.visual_bbox,
                dots_count=dots,
                shown_value=shown,
                options=["True", "False"] if c.kind == "ten_frame_tf" else [],
                answer="True" if dots == shown else "False",
                confidence=1.0,
                debug_label=f"#{c.qid} {c.kind}",
            )
        )
    return out


def render_clean_page_image(
    cards: List[QuestionCard],
    title: str = "Ten Frames (1-10)",
    subtitle: str = "Directions: Count the dots in each ten frame.",
    brand: str = "Happy Paws Learning",
    page_num: int = 1,
    is_answer_key: bool = False,
    accent_hex: str = "#1E3A8A",
    canvas_w: int = 1700,
    canvas_h: int = 2200,
) -> Image.Image:
    """เรนเดอร์หน้าใบงาน US Letter (สัดส่วน 8.5x11) แบบสะอาด ไม่มีป้าย debug ซ้อนทับ"""
    page = Image.new("RGB", (canvas_w, canvas_h), "#FFFFFF")
    draw = ImageDraw.Draw(page)

    margin_x = 90
    top_y = 75

    # Header
    header_title = sanitize_render_text(f"{title} — Answer Key" if is_answer_key else title)
    draw.text((margin_x, top_y), header_title, fill=accent_hex)
    draw.line([(margin_x, top_y + 72), (canvas_w - margin_x, top_y + 72)], fill=accent_hex, width=5)
    draw.text((margin_x, top_y + 92), sanitize_render_text(subtitle), fill="#1E293B")

    # Name / Date / Score
    meta_y = top_y + 150
    draw.text((margin_x, meta_y), "Name: _______________________", fill="#334155")
    draw.text((canvas_w - 490, meta_y), "Date: _______________", fill="#334155")

    # Grid 2 columns
    grid_top = meta_y + 65
    grid_bottom = canvas_h - 110
    cols = 2
    rows = max(1, math.ceil(len(cards) / cols))
    gap_x = 34
    gap_y = 26
    card_w = (canvas_w - margin_x * 2 - gap_x * (cols - 1)) / cols
    card_h = (grid_bottom - grid_top - gap_y * (rows - 1)) / rows

    for idx, c in enumerate(cards):
        r = idx // cols
        col = idx % cols
        x0 = int(margin_x + col * (card_w + gap_x))
        y0 = int(grid_top + r * (card_h + gap_y))
        x1 = int(x0 + card_w)
        y1 = int(y0 + card_h)

        draw.rounded_rectangle([x0, y0, x1, y1], radius=16, outline="#475569", width=3, fill="#FFFFFF")
        draw.text((x0 + 20, y0 + 14), f"{c.qid}.", fill="#0F172A")

        # Ten Frame (แยกชั้นชัดเจน ไม่ซ้อนตัวเลือก)
        tf_w = int(card_w * 0.64)
        tf_h = int(card_h * 0.56)
        tf_x = int(x0 + (card_w - tf_w) / 2)
        tf_y = int(y0 + 46)
        tf_img = draw_ten_frame_image(c.dots_count, width=max(240, tf_w), height=max(110, tf_h))
        page.paste(tf_img, (tf_x, tf_y))

        # Shown + True/False หรือ Answer Key
        foot_y = tf_y + tf_h + 12
        if is_answer_key:
            ans_txt = f"Answer: {c.answer} (Dots: {c.dots_count}, Shown: {c.shown_value})"
            draw.text((x0 + 24, foot_y), sanitize_render_text(ans_txt), fill="#047857")
        else:
            shown_txt = f"Shown: {c.shown_value}    [  ] True    [  ] False"
            draw.text((x0 + 24, foot_y), sanitize_render_text(shown_txt), fill="#1E293B")

    # Footer
    draw.text((margin_x, canvas_h - 68), sanitize_render_text(brand), fill="#64748B")
    draw.text((canvas_w - 220, canvas_h - 68), f"Page {page_num}", fill="#64748B")
    return page


def build_pdf_bytes(pages: List[Image.Image]) -> bytes:
    """รวมหน้า PIL เป็นไฟล์ PDF ขนาด US Letter (8.5x11 นิ้ว)"""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    for page in pages:
        img_buf = io.BytesIO()
        page.convert("RGB").save(img_buf, format="JPEG", quality=92)
        img_buf.seek(0)
        c.drawImage(ImageReader(img_buf), 0, 0, width=PAGE_W, height=PAGE_H)
        c.showPage()
    c.save()
    return buf.getvalue()


def build_pack_zip(
    pages: List[Image.Image],
    answer_pages: List[Image.Image],
    base_name: str = "happy_paws_pack",
) -> bytes:
    """แพ็ก PDF ใบงาน + PDF เฉลย + PNG ตัวอย่างลง ZIP"""
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{base_name}_worksheets.pdf", build_pdf_bytes(pages))
        zf.writestr(f"{base_name}_answer_key.pdf", build_pdf_bytes(answer_pages))
        for i, p in enumerate(pages[:5], start=1):
            p_buf = io.BytesIO()
            p.save(p_buf, format="PNG")
            zf.writestr(f"preview/page_{i:02d}.png", p_buf.getvalue())
    return zip_buf.getvalue()
