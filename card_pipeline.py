from __future__ import annotations

import io
import math
import os
import random
import re
import zipfile
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod

BBox = Tuple[float, float, float, float]  # normalized (x0, y0, x1, y1) in [0, 1]
PAGE_W, PAGE_H = 612.0, 792.0  # US Letter 8.5 x 11 in

FONT_CANDIDATES = [
    "KGPrimaryPenmanship.ttf",
    "assets/KGPrimaryPenmanship.ttf",
    "fonts/KGPrimaryPenmanship.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


@dataclass
class QuestionCard:
    qid: int
    card_bbox: BBox
    kind: str = "auto_card"  # "ten_frame_tf" | "clock_read" | "picture_count" | "fraction_bar" | "compare_boxes" | "math_card"
    visual_bbox: Optional[BBox] = None
    dots_count: int = 0
    shown_value: int = 0
    detected_text: str = ""
    has_tf: bool = False
    options: List[str] = field(default_factory=list)
    answer: str = ""
    confidence: float = 0.0
    debug_label: str = ""


@dataclass
class DetectionResult:
    page_size: Tuple[int, int]
    detected_title: str
    detected_layout: str
    cards: List[QuestionCard]
    warnings: List[str] = field(default_factory=list)


def _load_font(size: int) -> ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _clamp_bbox(b: BBox) -> BBox:
    x0, y0, x1, y1 = b
    x0 = max(0.0, min(1.0, float(x0)))
    y0 = max(0.0, min(1.0, float(y0)))
    x1 = max(min(1.0, x0 + 0.03), min(1.0, float(x1)))
    y1 = max(min(1.0, y0 + 0.03), min(1.0, float(y1)))
    return (x0, y0, x1, y1)


def suppress_nested_boxes(boxes: List[BBox], containment_thresh: float = 0.68) -> List[BBox]:
    ordered = sorted(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    kept: List[BBox] = []
    for box in ordered:
        ax0, ay0, ax1, ay1 = _clamp_bbox(box)
        area_a = max(1e-9, (ax1 - ax0) * (ay1 - ay0))
        nested = False
        for kx0, ky0, kx1, ky1 in kept:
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


def sort_reading_order(boxes: List[BBox], row_tolerance: float = 0.055) -> List[BBox]:
    items = [((b[1] + b[3]) * 0.5, (b[0] + b[2]) * 0.5, b) for b in boxes]
    items.sort(key=lambda t: t[0])

    rows: List[List[Tuple[float, float, BBox]]] = []
    for cy, cx, b in items:
        if not rows or abs(cy - rows[-1][0][0]) > row_tolerance:
            rows.append([(cy, cx, b)])
        else:
            rows[-1].append((cy, cx, b))

    ordered: List[BBox] = []
    for row in rows:
        row.sort(key=lambda t: (t[1], t[2][0]))
        ordered.extend(t[2] for t in row)
    return ordered


def _find_segments_1d(profile: np.ndarray, thresh: float, min_len: int, gap_merge: int = 4) -> List[Tuple[int, int]]:
    mask = profile >= thresh
    segs: List[Tuple[int, int]] = []
    start: Optional[int] = None
    for i, val in enumerate(mask):
        if val and start is None:
            start = i
        elif not val and start is not None:
            if i - start >= min_len:
                segs.append((start, i))
            start = None
    if start is not None and len(mask) - start >= min_len:
        segs.append((start, len(mask)))

    merged: List[Tuple[int, int]] = []
    for s, e in segs:
        if merged and s - merged[-1][1] <= gap_merge:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged


def _detect_cards_from_image(gray_np: np.ndarray) -> Tuple[List[BBox], str]:
    """ตรวจจับโซนการ์ดจริงจากเส้นแบ่ง/ช่องว่าง โดยไม่ล็อกจำนวนแถวหรือคอลัมน์"""
    h, w = gray_np.shape
    dark = (gray_np < 185).astype(np.float32)

    # หาขอบเขตโซนโจทย์ (ตัดหัวกระดาษด้านบนและฟุตเตอร์ล่างแบบยืดหยุ่น)
    row_density = dark[:, int(w * 0.06) : int(w * 0.94)].mean(axis=1)
    y_min = int(h * 0.10)
    y_max = int(h * 0.97)
    for y in range(int(h * 0.08), int(h * 0.30)):
        if row_density[y] < 0.015 and y > int(h * 0.13):
            y_min = y
            break

    # หาช่องว่างแนวนอน (row gutters)
    body_rows = row_density[y_min:y_max]
    gutter_y = np.where(body_rows < 0.012)[0] + y_min
    row_bands: List[Tuple[int, int]] = []
    if len(gutter_y) > 0:
        splits = np.where(np.diff(gutter_y) > 1)[0]
        g_centers = [int(gutter_y[0])]
        for sp in splits:
            g_centers.append(int(gutter_y[sp + 1]))
        g_centers.append(y_max)
        # รวมจุดตัดที่ใกล้กันเกินไป
        clean_y = [y_min]
        for yc in g_centers:
            if yc - clean_y[-1] >= max(45, int(h * 0.065)):
                clean_y.append(yc)
        for i in range(len(clean_y) - 1):
            if clean_y[i + 1] - clean_y[i] >= max(45, int(h * 0.065)):
                row_bands.append((clean_y[i], clean_y[i + 1]))

    if not row_bands:
        row_bands = [(y_min + int(i * (y_max - y_min) / 5), y_min + int((i + 1) * (y_max - y_min) / 5)) for i in range(5)]

    # ตรวจว่าแต่ละแถวแบ่งเป็นกี่คอลัมน์จากช่องว่างแนวตั้ง
    boxes: List[BBox] = []
    col_counts: List[int] = []
    for r0, r1 in row_bands:
        band_dark = dark[r0:r1, int(w * 0.04) : int(w * 0.96)]
        col_density = band_dark.mean(axis=0)
        # หาช่องว่างแนวตั้งตรงกลางหน้า (42% - 58%)
        mid_start = int(col_density.size * 0.40)
        mid_end = int(col_density.size * 0.60)
        mid_gap = float(col_density[mid_start:mid_end].min()) if mid_end > mid_start else 1.0
        if mid_gap < 0.03:
            split_rel = mid_start + int(np.argmin(col_density[mid_start:mid_end]))
            split_x = (int(w * 0.04) + split_rel) / w
            boxes.append(_clamp_bbox((0.045, r0 / h, max(0.10, split_x - 0.006), r1 / h)))
            boxes.append(_clamp_bbox((min(0.90, split_x + 0.006), r0 / h, 0.955, r1 / h)))
            col_counts.append(2)
        else:
            boxes.append(_clamp_bbox((0.045, r0 / h, 0.955, r1 / h)))
            col_counts.append(1)

    deduped = suppress_nested_boxes(boxes, containment_thresh=0.68)
    ordered = sort_reading_order(deduped)
    dominant_cols = max(set(col_counts), key=col_counts.count) if col_counts else 1
    layout_desc = f"{len(row_bands)} rows × {dominant_cols} col(s)"
    return ordered, layout_desc


def _connected_components_stats(bw: np.ndarray) -> List[Tuple[int, int, int, int, int]]:
    """คืนค่า (area, x0, y0, x1, y1) ขององค์ประกอบที่เชื่อมต่อกันบนภาพขาวดำ"""
    h, w = bw.shape
    visited = np.zeros((h, w), dtype=bool)
    comps: List[Tuple[int, int, int, int, int]] = []
    ys, xs = np.where(bw)
    for y0_p, x0_p in zip(ys.tolist(), xs.tolist()):
        if visited[y0_p, x0_p]:
            continue
        stack = [(y0_p, x0_p)]
        visited[y0_p, x0_p] = True
        area = 0
        min_x = max_x = x0_p
        min_y = max_y = y0_p
        while stack:
            cy, cx = stack.pop()
            area += 1
            if cx < min_x:
                min_x = cx
            if cx > max_x:
                max_x = cx
            if cy < min_y:
                min_y = cy
            if cy > max_y:
                max_y = cy
            if area > 12000:
                break
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < h and 0 <= nx < w and bw[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    stack.append((ny, nx))
        if area >= 12:
            comps.append((area, min_x, min_y, max_x + 1, max_y + 1))
    return comps


def _classify_and_read_card(gray_np: np.ndarray, bbox: BBox, qid: int) -> QuestionCard:
    """จำแนกชนิดการ์ดและสกัดค่าจริงจากเนื้อหาภายในกรอบ"""
    h, w = gray_np.shape
    x0, y0, x1, y1 = bbox
    px0, py0 = int(x0 * w), int(y0 * h)
    px1, py1 = max(px0 + 8, int(x1 * w)), max(py0 + 8, int(y1 * h))
    patch = gray_np[py0:py1, px0:px1]
    ph, pw = patch.shape
    dark = patch < 155

    # ตรวจเส้นตารางแนวนอน/แนวตั้ง (เช่น Ten Frame หรือ Fraction Bar)
    h_lines = int((dark.mean(axis=1) > 0.55).sum())
    v_lines = int((dark.mean(axis=0) > 0.55).sum())

    # ตรวจรูปทรงกลมคล้ายหน้าปัดนาฬิกา
    circle_score = 0.0
    if min(ph, pw) >= 36:
        cy, cx = ph // 2, pw // 2
        radius = int(min(ph, pw) * 0.34)
        angles = np.linspace(0, 2 * math.pi, 72, endpoint=False)
        ring_y = np.clip((cy + radius * np.sin(angles)).astype(int), 0, ph - 1)
        ring_x = np.clip((cx + radius * np.cos(angles)).astype(int), 0, pw - 1)
        circle_score = float(dark[ring_y, ring_x].mean())

    # ตรวจพื้นที่แรเงาเข้ม (Fraction bar)
    shaded_ratio = float((patch < 90).mean())

    comps = _connected_components_stats(dark[: int(ph * 0.78), :])
    blob_count = len([c for c in comps if 20 <= c[0] <= 4500])

    # ตรวจว่ามีแถบตัวเลือกด้านล่างหรือไม่
    bottom_dark = float(dark[int(ph * 0.74) :, :].mean())
    has_tf = bottom_dark > 0.045 and (pw / max(1, ph)) > 1.3

    if circle_score > 0.62 and h_lines <= 3:
        kind = "clock_read"
        conf = round(min(0.95, circle_score), 2)
        summary = "Clock face detected"
        dots = 0
        shown = 0
        ans = "Read clock"
    elif h_lines >= 3 and v_lines >= 4:
        kind = "ten_frame_tf" if has_tf else "ten_frame"
        dots = max(0, min(10, blob_count // 2 if blob_count > 10 else blob_count))
        shown = dots
        conf = 0.86
        summary = f"Grid/Ten-frame (~{dots} marks)"
        ans = "True" if has_tf else str(dots)
    elif h_lines >= 2 and shaded_ratio > 0.14 and v_lines <= 2:
        kind = "fraction_bar"
        pct = int(round(shaded_ratio * 100))
        dots = max(1, min(10, round(shaded_ratio * 10)))
        shown = dots
        conf = 0.78
        summary = f"Bar/fraction (~{pct}% shaded)"
        ans = f"{pct}%"
    elif blob_count >= 2:
        kind = "picture_count"
        dots = min(20, blob_count)
        shown = dots
        conf = 0.75
        summary = f"Visual group (~{dots} items)"
        ans = str(dots)
    else:
        kind = "math_card"
        dots = 0
        shown = 0
        conf = 0.68
        summary = "Text/equation card"
        ans = "Check"

    visual_bbox = _clamp_bbox((x0 + (x1 - x0) * 0.06, y0 + (y1 - y0) * 0.08, x1 - (x1 - x0) * 0.06, y0 + (y1 - y0) * 0.72))
    return QuestionCard(
        qid=qid,
        card_bbox=bbox,
        kind=kind,
        visual_bbox=visual_bbox,
        dots_count=dots,
        shown_value=shown,
        detected_text=summary,
        has_tf=has_tf,
        options=["True", "False"] if has_tf else [],
        answer=ans,
        confidence=conf,
        debug_label=f"#{qid} {kind} ({conf:.2f})",
    )


def analyze_worksheet_image(image_bytes: bytes, default_kind: str = "auto") -> DetectionResult:
    """วิเคราะห์ใบงานจริงแบบไม่ล็อกหัวข้อล่วงหน้า"""
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img).convert("RGB")
    gray_np = np.asarray(img.convert("L"), dtype=np.uint8)
    h, w = gray_np.shape

    # อ่านโซนหัวกระดาษคร่าวๆ เพื่อตั้งชื่อเริ่มต้น (ไม่บังคับ)
    header_dark = float((gray_np[: int(h * 0.12), :] < 160).mean())
    detected_title = "Detected Worksheet" if header_dark > 0.02 else "Worksheet"

    boxes, layout_desc = _detect_cards_from_image(gray_np)
    cards = [_classify_and_read_card(gray_np, b, idx) for idx, b in enumerate(boxes, start=1)]

    warnings: List[str] = []
    if not cards:
        warnings.append("ไม่พบกรอบการ์ดโจทย์ในภาพ ลองเพิ่มความคมชัดหรือครอบขอบกระดาษ")
    elif len(cards) < 4:
        warnings.append(f"ตรวจพบการ์ดเพียง {len(cards)} ช่อง — ตรวจสอบในแท็บ Card Inspector ได้")

    return DetectionResult(
        page_size=(w, h),
        detected_title=detected_title,
        detected_layout=layout_desc,
        cards=cards,
        warnings=warnings,
    )


def sanitize_render_text(text: str) -> str:
    cleaned = re.sub(r"\[[^\]]*parts[^\]]*\]", "", str(text), flags=re.IGNORECASE)
    cleaned = re.sub(r"#\d+\s*pc\b", "", cleaned, flags=re.IGNORECASE)
    return " ".join(cleaned.split()).strip()


def validate_cards_qa(cards: List[QuestionCard], expected_count: Optional[int] = None) -> List[str]:
    issues: List[str] = []
    if not cards:
        return ["ไม่มีการ์ดโจทย์ให้สร้าง"]
    seen_ids = set()
    for c in cards:
        if c.qid in seen_ids:
            issues.append(f"เลขข้อซ้ำ: {c.qid}")
        seen_ids.add(c.qid)
    return issues


def draw_ten_frame_image(dots_count: int, width: int = 560, height: int = 210) -> Image.Image:
    dots_count = max(0, min(10, int(dots_count)))
    im = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(im)

    pad_x, pad_y = 14, 14
    grid_w = width - pad_x * 2
    grid_h = height - pad_y * 2
    cell_w = grid_w / 5.0
    cell_h = grid_h / 2.0

    draw.rectangle([pad_x, pad_y, pad_x + grid_w, pad_y + grid_h], outline="#1E293B", width=3)
    for c in range(1, 5):
        x = pad_x + c * cell_w
        draw.line([(x, pad_y), (x, pad_y + grid_h)], fill="#334155", width=2)
    draw.line([(pad_x, pad_y + cell_h), (pad_x + grid_w, pad_y + cell_h)], fill="#334155", width=2)

    radius = int(min(cell_w, cell_h) * 0.28)
    for i in range(dots_count):
        r, c = divmod(i, 5)
        cx = pad_x + (c + 0.5) * cell_w
        cy = pad_y + (r + 0.5) * cell_h
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill="#0F172A")
    return im


def render_overlay_debug_image(image_bytes: bytes, cards: List[QuestionCard]) -> Image.Image:
    base = Image.open(io.BytesIO(image_bytes))
    base = ImageOps.exif_transpose(base).convert("RGB")
    w, h = base.size
    draw = ImageDraw.Draw(base)
    font = _load_font(max(14, int(h * 0.015)))

    for c in cards:
        x0, y0, x1, y1 = [
            int(c.card_bbox[0] * w),
            int(c.card_bbox[1] * h),
            int(c.card_bbox[2] * w),
            int(c.card_bbox[3] * h),
        ]
        draw.rectangle([x0, y0, x1, y1], outline="#DC2626", width=3)
        label = sanitize_render_text(c.debug_label or f"#{c.qid} {c.kind}")
        box_h = max(24, int(h * 0.022))
        box_w = max(120, len(label) * 9)
        draw.rectangle([x0, max(0, y0 - box_h), min(w, x0 + box_w), y0], fill="#DC2626")
        draw.text((x0 + 6, max(2, y0 - box_h + 3)), label, fill="#FFFFFF", font=font)
    return base


def generate_regenerated_cards(
    template_cards: List[QuestionCard],
    seed: int = 1,
    min_dots: int = 0,
    max_dots: int = 10,
) -> List[QuestionCard]:
    rng = random.Random(seed)
    out: List[QuestionCard] = []
    prev_dots = -1
    for c in template_cards:
        if c.kind in ("ten_frame", "ten_frame_tf", "picture_count"):
            hi = 10 if "ten_frame" in c.kind else max(6, max_dots)
            choices = list(range(min_dots, hi + 1))
            if prev_dots in choices and len(choices) > 1:
                choices.remove(prev_dots)
            dots = rng.choice(choices)
            prev_dots = dots
            is_true = rng.choice([True, False])
            shown = dots if is_true else rng.choice([n for n in range(min_dots, hi + 1) if n != dots] or [dots])
            ans = "True" if (c.has_tf and dots == shown) else ("False" if c.has_tf else str(dots))
        else:
            dots = c.dots_count
            shown = c.shown_value
            ans = c.answer

        out.append(
            QuestionCard(
                qid=c.qid,
                card_bbox=c.card_bbox,
                kind=c.kind,
                visual_bbox=c.visual_bbox,
                dots_count=dots,
                shown_value=shown,
                detected_text=c.detected_text,
                has_tf=c.has_tf,
                options=list(c.options),
                answer=ans,
                confidence=1.0,
                debug_label=f"#{c.qid} {c.kind}",
            )
        )
    return out


def render_clean_page_image(
    cards: List[QuestionCard],
    title: str = "Detected Worksheet",
    subtitle: str = "Directions: Complete each problem carefully.",
    brand: str = "Happy Paws Learning",
    page_num: int = 1,
    is_answer_key: bool = False,
    accent_hex: str = "#1E3A8A",
    canvas_w: int = 1700,
    canvas_h: int = 2200,
) -> Image.Image:
    page = Image.new("RGB", (canvas_w, canvas_h), "#FFFFFF")
    draw = ImageDraw.Draw(page)

    f_title = _load_font(60)
    f_sub = _load_font(34)
    f_meta = _load_font(30)
    f_qid = _load_font(34)
    f_foot = _load_font(30)
    f_small = _load_font(26)

    margin_x = 90
    top_y = 70

    header_title = sanitize_render_text(f"{title} — Answer Key" if is_answer_key else title)
    draw.text((margin_x, top_y), header_title, fill=accent_hex, font=f_title)
    draw.rounded_rectangle([canvas_w - 360, top_y + 4, canvas_w - margin_x, top_y + 72], radius=10, outline="#475569", width=3)
    draw.text((canvas_w - 340, top_y + 18), f"Score:      /{max(1, len(cards))}", fill="#0F172A", font=f_meta)

    draw.line([(margin_x, top_y + 88), (canvas_w - margin_x, top_y + 88)], fill=accent_hex, width=5)
    draw.text((margin_x, top_y + 106), sanitize_render_text(subtitle), fill="#1E293B", font=f_sub)

    meta_y = top_y + 162
    draw.text((margin_x, meta_y), "Name: ________________________", fill="#334155", font=f_meta)
    draw.text((canvas_w - 530, meta_y), "Date: _______________", fill="#334155", font=f_meta)

    grid_top = meta_y + 62
    grid_bottom = canvas_h - 115
    cols = 2 if len(cards) >= 4 else 1
    rows = max(1, math.ceil(len(cards) / cols))
    gap_x = 34
    gap_y = 24
    card_w = (canvas_w - margin_x * 2 - gap_x * (cols - 1)) / cols
    card_h = (grid_bottom - grid_top - gap_y * (rows - 1)) / rows

    for idx, c in enumerate(cards):
        r, col = divmod(idx, cols)
        x0 = int(margin_x + col * (card_w + gap_x))
        y0 = int(grid_top + r * (card_h + gap_y))
        x1 = int(x0 + card_w)
        y1 = int(y0 + card_h)

        draw.rounded_rectangle([x0, y0, x1, y1], radius=18, outline="#475569", width=3, fill="#FFFFFF")
        draw.text((x0 + 22, y0 + 14), f"{c.qid}.", fill="#0F172A", font=f_qid)

        if "ten_frame" in c.kind:
            tf_w = max(260, int(card_w * 0.66))
            tf_h = max(110, int(card_h * 0.52))
            tf_x = int(x0 + (card_w - tf_w) / 2)
            tf_y = int(y0 + 46)
            page.paste(draw_ten_frame_image(c.dots_count, width=tf_w, height=tf_h), (tf_x, tf_y))
            foot_y = tf_y + tf_h + 12
        else:
            info = sanitize_render_text(c.detected_text or c.kind)
            draw.text((x0 + 78, y0 + 18), info, fill="#334155", font=f_meta)
            draw.rounded_rectangle([x0 + 78, y0 + 64, x1 - 36, y1 - 58], radius=10, outline="#CBD5E1", width=2)
            foot_y = y1 - 44

        if is_answer_key:
            ans_txt = f"Answer: {sanitize_render_text(c.answer)}"
            draw.text((x0 + 24, foot_y), ans_txt, fill="#047857", font=f_foot)
        elif c.has_tf:
            shown_txt = f"Shown: {c.shown_value}     [  ] True     [  ] False"
            draw.text((x0 + 24, foot_y), sanitize_render_text(shown_txt), fill="#0F172A", font=f_foot)
        else:
            draw.text((x0 + 24, foot_y), "Answer: ___________________", fill="#0F172A", font=f_foot)

    draw.text((margin_x, canvas_h - 72), sanitize_render_text(brand), fill="#64748B", font=f_small)
    draw.text((canvas_w - 220, canvas_h - 72), f"Page {page_num}", fill="#64748B", font=f_small)
    return page


def build_pdf_bytes(pages: List[Image.Image]) -> bytes:
    doc = _pdfmod.open()
    try:
        rect = _pdfmod.Rect(0, 0, PAGE_W, PAGE_H)
        for page in pages:
            img_buf = io.BytesIO()
            page.convert("RGB").save(img_buf, format="JPEG", quality=92)
            pdf_page = doc.new_page(width=PAGE_W, height=PAGE_H)
            pdf_page.insert_image(rect, stream=img_buf.getvalue())
        return doc.tobytes()
    finally:
        doc.close()


def build_pack_zip(
    pages: List[Image.Image],
    answer_pages: List[Image.Image],
    base_name: str = "happy_paws_pack",
) -> bytes:
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{base_name}_worksheets.pdf", build_pdf_bytes(pages))
        zf.writestr(f"{base_name}_answer_key.pdf", build_pdf_bytes(answer_pages))
        for i, p in enumerate(pages[:5], start=1):
            p_buf = io.BytesIO()
            p.save(p_buf, format="PNG")
            zf.writestr(f"preview/page_{i:02d}.png", p_buf.getvalue())
    return zip_buf.getvalue()
