from __future__ import annotations

from dataclasses import dataclass, field
import io
import math
import os
import random
import re
from typing import List, Optional, Tuple
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod

BBox = Tuple[float, float, float, float]  # normalized (x0, y0, x1, y1) in [0, 1]
PAGE_W, PAGE_H = 612.0, 792.0  # US Letter 8.5 x 11 in

FONT_DIRS = [
    ".",
    "assets",
    "assets/fonts",
    "fonts",
    "static/fonts",
    "/usr/share/fonts/truetype/noto",
    "/usr/share/fonts/truetype/dejavu",
]

FONT_CANDIDATES = [
    "KGPrimaryPenmanship.ttf",
    "assets/KGPrimaryPenmanship.ttf",
    "fonts/KGPrimaryPenmanship.ttf",
    "NotoSansThai-Bold.ttf",
    "Sarabun-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

FONT_PRESET_FILES = {
    "auto": [
        "KGPrimaryPenmanship.ttf",
        "NotoSansThai-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "penmanship": [
        "KGPrimaryPenmanship.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "noto_thai": [
        "NotoSansThai-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "sarabun": [
        "Sarabun-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
}


@dataclass
class QuestionCard:
    qid: int
    card_bbox: BBox
    kind: str = "auto_card"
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


@dataclass
class BlueprintRenderSpec:
    title: str = "Multiplication Practice"
    subtitle: str = "Directions: Complete each problem carefully."
    accent_hex: str = "#1E3A5F"
    frame_style: str = "double"       # double | dashed | rounded
    card_style: str = "rounded"       # rounded | dashed | sharp
    font_preset: str = "auto"         # auto | penmanship | noto_thai | sarabun
    cols: int = 4
    rows: int = 5
    math_mode: str = "mul_2x1"        # mul_2x1 | mul_table | add_2d | sub_2d | ten_frame_tf | clock_read
    min_a: int = 12
    max_a: int = 99
    min_b: int = 2
    max_b: int = 9
    show_name_line: bool = True
    show_score_box: bool = True


def _contains_thai(text: str) -> bool:
    return any("\u0e00" <= ch <= "\u0e7f" for ch in (text or ""))


def _ensure_english(text: str, fallback: str) -> str:
    cleaned = " ".join(str(text or "").split()).strip()
    if not cleaned or _contains_thai(cleaned):
        return fallback
    return cleaned


def _resolve_font_path(preset: str = "auto") -> Optional[str]:
    names = FONT_PRESET_FILES.get(preset, FONT_PRESET_FILES["auto"])
    for name in names:
        for base in FONT_DIRS:
            p = os.path.join(base, name)
            if os.path.isfile(p):
                return p
    for path in FONT_CANDIDATES:
        if os.path.isfile(path):
            return path
    return None


def _load_font(size: int, preset: str = "auto") -> ImageFont.ImageFont:
    sz = max(12, int(size))
    fp = _resolve_font_path(preset)
    if fp:
        try:
            return ImageFont.truetype(fp, size=sz)
        except OSError:
            pass
    return ImageFont.load_default()


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> Tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1])


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    preset: str,
    max_w: int,
    max_h: int,
    start_size: int,
    min_size: int = 14,
) -> ImageFont.ImageFont:
    size = max(min_size, int(start_size))
    while size > min_size:
        f = _load_font(size, preset)
        tw, th = _text_size(draw, text, f)
        if tw <= max_w and th <= max_h:
            return f
        size -= 2
    return _load_font(min_size, preset)


def _draw_dashed_rect(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    fill: str,
    width: int = 3,
    dash: int = 16,
    gap: int = 10,
) -> None:
    x0, y0, x1, y1 = box
    x = x0
    while x < x1:
        xe = min(x1, x + dash)
        draw.line([(x, y0), (xe, y0)], fill=fill, width=width)
        draw.line([(x, y1), (xe, y1)], fill=fill, width=width)
        x += dash + gap
    y = y0
    while y < y1:
        ye = min(y1, y + dash)
        draw.line([(x0, y), (x0, ye)], fill=fill, width=width)
        draw.line([(x1, y), (x1, ye)], fill=fill, width=width)
        y += dash + gap


def _draw_right_aligned(
    draw: ImageDraw.ImageDraw,
    text: str,
    right_x: int,
    y: int,
    font: ImageFont.ImageFont,
    fill: str,
) -> None:
    tw, _ = _text_size(draw, text, font)
    draw.text((right_x - tw, y), text, fill=fill, font=font)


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


def _detect_cards_from_image(gray_np: np.ndarray) -> Tuple[List[BBox], str]:
    h, w = gray_np.shape
    dark = (gray_np < 185).astype(np.float32)

    row_density = dark[:, int(w * 0.06) : int(w * 0.94)].mean(axis=1)
    y_min = int(h * 0.10)
    y_max = int(h * 0.97)
    for y in range(int(h * 0.08), int(h * 0.30)):
        if row_density[y] < 0.015 and y > int(h * 0.13):
            y_min = y
            break

    body_rows = row_density[y_min:y_max]
    gutter_y = np.where(body_rows < 0.012)[0] + y_min
    row_bands: List[Tuple[int, int]] = []
    if len(gutter_y) > 0:
        splits = np.where(np.diff(gutter_y) > 1)[0]
        g_centers = [int(gutter_y[0])]
        for sp in splits:
            g_centers.append(int(gutter_y[sp + 1]))
        g_centers.append(y_max)
        clean_y = [y_min]
        for yc in g_centers:
            if yc - clean_y[-1] >= max(45, int(h * 0.065)):
                clean_y.append(yc)
        for i in range(len(clean_y) - 1):
            if clean_y[i + 1] - clean_y[i] >= max(45, int(h * 0.065)):
                row_bands.append((clean_y[i], clean_y[i + 1]))

    if not row_bands:
        row_bands = [
            (
                y_min + int(i * (y_max - y_min) / 5),
                y_min + int((i + 1) * (y_max - y_min) / 5),
            )
            for i in range(5)
        ]

    boxes: List[BBox] = []
    col_counts: List[int] = []
    for r0, r1 in row_bands:
        band_dark = dark[r0:r1, int(w * 0.04) : int(w * 0.96)]
        col_density = band_dark.mean(axis=0)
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
    layout_desc = f"{len(row_bands)} rows x {dominant_cols} col(s)"
    return ordered, layout_desc


def _connected_components_stats(bw: np.ndarray) -> List[Tuple[int, int, int, int, int]]:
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
    h, w = gray_np.shape
    x0, y0, x1, y1 = bbox
    px0, py0 = int(x0 * w), int(y0 * h)
    px1, py1 = max(px0 + 8, int(x1 * w)), max(py0 + 8, int(y1 * h))
    patch = gray_np[py0:py1, px0:px1]
    ph, pw = patch.shape
    dark = patch < 155

    h_lines = int((dark.mean(axis=1) > 0.55).sum())
    v_lines = int((dark.mean(axis=0) > 0.55).sum())

    circle_score = 0.0
    if min(ph, pw) >= 36:
        cy, cx = ph // 2, pw // 2
        radius = int(min(ph, pw) * 0.34)
        angles = np.linspace(0, 2 * math.pi, 72, endpoint=False)
        ring_y = np.clip((cy + radius * np.sin(angles)).astype(int), 0, ph - 1)
        ring_x = np.clip((cx + radius * np.cos(angles)).astype(int), 0, pw - 1)
        circle_score = float(dark[ring_y, ring_x].mean())

    shaded_ratio = float((patch < 90).mean())
    comps = _connected_components_stats(dark[: int(ph * 0.78), :])
    blob_count = len([c for c in comps if 20 <= c[0] <= 4500])

    bottom_dark = float(dark[int(ph * 0.74) :, :].mean())
    has_tf = bottom_dark > 0.045 and (pw / max(1, ph)) > 1.3

    if circle_score > 0.62 and h_lines <= 3:
        kind, conf, summary, dots, shown, ans = "clock_read", round(min(0.95, circle_score), 2), "Clock face detected", 0, 0, "Read clock"
    elif h_lines >= 3 and v_lines >= 4:
        dots = max(0, min(10, blob_count // 2 if blob_count > 10 else blob_count))
        kind = "ten_frame_tf" if has_tf else "ten_frame"
        conf, summary, shown, ans = 0.86, f"Grid/Ten-frame (~{dots} marks)", dots, ("True" if has_tf else str(dots))
    elif h_lines >= 2 and shaded_ratio > 0.14 and v_lines <= 2:
        pct = int(round(shaded_ratio * 100))
        dots = max(1, min(10, round(shaded_ratio * 10)))
        kind, conf, summary, shown, ans = "fraction_bar", 0.78, f"Bar/fraction (~{pct}% shaded)", dots, f"{pct}%"
    elif blob_count >= 2:
        dots = min(20, blob_count)
        kind, conf, summary, shown, ans = "picture_count", 0.75, f"Visual group (~{dots} items)", dots, str(dots)
    else:
        kind, conf, summary, dots, shown, ans = "math_card", 0.68, "Text/equation card", 0, 0, "Check"

    visual_bbox = _clamp_bbox(
        (x0 + (x1 - x0) * 0.06, y0 + (y1 - y0) * 0.08, x1 - (x1 - x0) * 0.06, y0 + (y1 - y0) * 0.72)
    )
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
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img).convert("RGB")
    gray_np = np.asarray(img.convert("L"), dtype=np.uint8)
    h, w = gray_np.shape

    header_dark = float((gray_np[: int(h * 0.12), :] < 160).mean())
    detected_title = "Detected Worksheet" if header_dark > 0.02 else "Worksheet"

    boxes, layout_desc = _detect_cards_from_image(gray_np)
    cards = [_classify_and_read_card(gray_np, b, idx) for idx, b in enumerate(boxes, start=1)]

    warnings: List[str] = []
    if not cards:
        warnings.append("ไม่พบกรอบการ์ดโจทย์ในภาพ")
    elif len(cards) < 4:
        warnings.append(f"ตรวจพบการ์ดเพียง {len(cards)} ช่อง — ตรวจสอบใน Card Inspector ได้")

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


def draw_ten_frame_image(dots_count: int, width: int = 560, height: int = 210, dot_color: str = "#0F172A") -> Image.Image:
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
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=dot_color)
    return im


def draw_clock_image(hour: int, minute: int, size: int = 200, accent_hex: str = "#1E3A5F") -> Image.Image:
    im = Image.new("RGB", (size, size), "#FFFFFF")
    draw = ImageDraw.Draw(im)
    cx = cy = size // 2
    rad = int(size * 0.42)
    draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline="#1E293B", width=4, fill="#FFFFFF")

    for h_idx in range(12):
        ang = math.radians(h_idx * 30 - 90)
        x0 = cx + math.cos(ang) * (rad * 0.80)
        y0 = cy + math.sin(ang) * (rad * 0.80)
        x1 = cx + math.cos(ang) * (rad * 0.94)
        y1 = cy + math.sin(ang) * (rad * 0.94)
        draw.line([(x0, y0), (x1, y1)], fill="#0F172A", width=3)

    hr_ang = math.radians(((hour % 12) + minute / 60.0) * 30 - 90)
    min_ang = math.radians(minute * 6 - 90)
    draw.line([(cx, cy), (cx + math.cos(hr_ang) * rad * 0.52, cy + math.sin(hr_ang) * rad * 0.52)], fill="#0F172A", width=6)
    draw.line([(cx, cy), (cx + math.cos(min_ang) * rad * 0.78, cy + math.sin(min_ang) * rad * 0.78)], fill=accent_hex, width=4)
    draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=accent_hex)
    return im


def build_cards_from_blueprint(spec: BlueprintRenderSpec, seed: int = 42, page_num: int = 1) -> List[QuestionCard]:
    rng = random.Random(int(seed) * 10007 + int(page_num) * 131)
    total = max(1, int(spec.cols) * int(spec.rows))
    cards: List[QuestionCard] = []

    for i in range(total):
        mode = spec.math_mode
        dots = 0
        shown = 0
        has_tf = False
        text = ""
        ans = ""

        if mode == "ten_frame_tf":
            has_tf = True
            dots = rng.randint(1, 10)
            is_true = rng.choice([True, False])
            shown = dots if is_true else rng.choice([n for n in range(1, 11) if n != dots])
            text = f"Shown: {shown}"
            ans = "True" if is_true else "False"
        elif mode == "clock_read":
            hr = rng.randint(1, 12)
            mn = rng.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55])
            text = f"{hr}:{mn:02d}"
            ans = text
        elif mode == "add_2d":
            a = rng.randint(max(10, spec.min_a), max(12, spec.max_a))
            b = rng.randint(max(2, spec.min_b), max(10, spec.max_b))
            text = f"{a}|+|{b}"
            ans = str(a + b)
        elif mode == "sub_2d":
            a = rng.randint(max(20, spec.min_a), max(25, spec.max_a))
            b = rng.randint(1, max(2, min(a - 1, spec.max_b)))
            text = f"{a}|-|{b}"
            ans = str(a - b)
        elif mode == "mul_table":
            a = rng.randint(2, 12)
            b = rng.randint(2, 12)
            text = f"{a}|x|{b}"
            ans = str(a * b)
        else:
            a = rng.randint(max(10, spec.min_a), max(12, spec.max_a))
            b = rng.randint(max(2, spec.min_b), max(9, spec.max_b))
            text = f"{a}|x|{b}"
            ans = str(a * b)

        cards.append(
            QuestionCard(
                qid=i + 1,
                card_bbox=(0.0, 0.0, 1.0, 1.0),
                kind=mode,
                visual_bbox=(0.0, 0.0, 1.0, 1.0),
                dots_count=dots,
                shown_value=shown,
                detected_text=text,
                has_tf=has_tf,
                options=["True", "False"] if has_tf else [],
                answer=ans,
                confidence=1.0,
                debug_label="",
            )
        )
    return cards


def render_blueprint_page_image(
    spec: BlueprintRenderSpec,
    cards: List[QuestionCard],
    page_num: int = 1,
    total_pages: int = 1,
    is_answer_key: bool = False,
    canvas_w: int = 1700,
    canvas_h: int = 2200,
) -> Image.Image:
    page = Image.new("RGB", (canvas_w, canvas_h), "#FFFFFF")
    draw = ImageDraw.Draw(page)

    preset = spec.font_preset if spec.font_preset in FONT_PRESET_FILES else "auto"
    accent = "#B91C1C" if is_answer_key else (spec.accent_hex or "#1E3A5F")
    banner_bg = "#FEF2F2" if is_answer_key else "#F1F5F9"

    title_en = _ensure_english(spec.title, "Math Practice Worksheet")
    subtitle_en = _ensure_english(spec.subtitle, "Directions: Complete each problem carefully.")

    outer = int(min(canvas_w, canvas_h) * 0.042)
    ox0, oy0, ox1, oy1 = outer, outer, canvas_w - outer, canvas_h - outer
    if spec.frame_style == "double":
        draw.rounded_rectangle([ox0, oy0, ox1, oy1], radius=24, outline=accent, width=6)
        inset = int(outer * 0.28)
        draw.rounded_rectangle([ox0 + inset, oy0 + inset, ox1 - inset, oy1 - inset], radius=18, outline="#94A3B8", width=2)
    elif spec.frame_style == "dashed":
        _draw_dashed_rect(draw, (ox0, oy0, ox1, oy1), fill=accent, width=5, dash=22, gap=14)
    else:
        draw.rounded_rectangle([ox0, oy0, ox1, oy1], radius=38, outline=accent, width=6)

    pad_x = int(canvas_w * 0.072)
    top_y = int(canvas_h * 0.058)
    banner_h = int(canvas_h * 0.076)
    draw.rounded_rectangle([pad_x, top_y, canvas_w - pad_x, top_y + banner_h], radius=18, fill=banner_bg, outline=accent, width=3)

    heading = f"{title_en} — Answer Key" if is_answer_key else title_en
    f_title = _fit_font(draw, heading, preset, max_w=int((canvas_w - pad_x * 2) * 0.76), max_h=int(banner_h * 0.54), start_size=int(canvas_w * 0.028))
    _, th = _text_size(draw, heading, f_title)
    draw.text((pad_x + 24, top_y + (banner_h - th) // 2 - 2), heading, fill=accent if is_answer_key else "#0F172A", font=f_title)

    f_badge = _load_font(max(16, int(canvas_w * 0.0145)), preset)
    badge = f"Page {page_num}/{max(1, total_pages)}"
    bw, bh = _text_size(draw, badge, f_badge)
    draw.rounded_rectangle([canvas_w - pad_x - bw - 34, top_y + (banner_h - bh) // 2 - 8, canvas_w - pad_x - 16, top_y + (banner_h + bh) // 2 + 8], radius=12, fill=accent)
    draw.text((canvas_w - pad_x - bw - 25, top_y + (banner_h - bh) // 2 - 2), badge, fill="#FFFFFF", font=f_badge)

    meta_y = top_y + banner_h + int(canvas_h * 0.016)
    f_meta = _load_font(max(16, int(canvas_w * 0.0145)), preset)
    meta_parts = []
    if spec.show_name_line:
        meta_parts.append("Name: _____________________________")
    if spec.show_score_box:
        meta_parts.append("Score: _______")
    if meta_parts:
        draw.text((pad_x, meta_y), "    ".join(meta_parts), fill="#334155", font=f_meta)
        meta_y += int(canvas_h * 0.028)
    draw.text((pad_x, meta_y), subtitle_en, fill="#475569", font=f_meta)

    grid_top = meta_y + int(canvas_h * 0.036)
    grid_bottom = canvas_h - int(canvas_h * 0.064)
    grid_w = canvas_w - pad_x * 2
    grid_h = max(300, grid_bottom - grid_top)

    cols = max(1, int(spec.cols))
    rows = max(1, int(spec.rows))
    gap_x = max(12, int(grid_w * 0.022))
    gap_y = max(12, int(grid_h * 0.018))
    cell_w = (grid_w - gap_x * (cols - 1)) / cols
    cell_h = (grid_h - gap_y * (rows - 1)) / rows

    f_qid = _load_font(max(15, int(canvas_w * 0.013)), preset)

    for idx, c in enumerate(cards[: cols * rows]):
        r, col = divmod(idx, cols)
        x0 = int(pad_x + col * (cell_w + gap_x))
        y0 = int(grid_top + r * (cell_h + gap_y))
        x1 = int(x0 + cell_w)
        y1 = int(y0 + cell_h)

        if spec.card_style == "rounded":
            draw.rounded_rectangle([x0, y0, x1, y1], radius=16, outline="#475569", width=3, fill="#FFFFFF")
        elif spec.card_style == "dashed":
            _draw_dashed_rect(draw, (x0, y0, x1, y1), fill="#64748B", width=2, dash=10, gap=6)
        else:
            draw.rectangle([x0, y0, x1, y1], outline="#64748B", width=2, fill="#FFFFFF")

        draw.text((x0 + 12, y0 + 8), f"{c.qid}.", fill=accent, font=f_qid)

        if c.kind == "ten_frame_tf":
            tf_w = max(160, min(int(cell_w * 0.84), int(cell_h * 0.54) * 2))
            tf_h = max(70, min(int(cell_h * 0.48), 160))
            tx0 = x0 + (int(cell_w) - tf_w) // 2
            ty0 = y0 + int(cell_h * 0.22)
            page.paste(draw_ten_frame_image(c.dots_count, width=tf_w, height=tf_h, dot_color=accent), (tx0, ty0))
            f_lbl = _load_font(max(15, int(cell_h * 0.13)), preset)
            lbl = f"{c.detected_text}  |  Answer: {c.answer}" if is_answer_key else f"{c.detected_text}  |  [ ] True  [ ] False"
            draw.text((x0 + 14, y1 - int(cell_h * 0.20)), lbl, fill="#B91C1C" if is_answer_key else "#1E293B", font=f_lbl)
        elif c.kind == "clock_read" and ":" in c.detected_text:
            try:
                hr_s, mn_s = c.detected_text.split(":", 1)
                clk_sz = max(90, min(int(cell_w * 0.52), int(cell_h * 0.56)))
                clk_im = draw_clock_image(int(hr_s), int(mn_s), size=clk_sz, accent_hex=accent)
                page.paste(clk_im, (x0 + (int(cell_w) - clk_sz) // 2, y0 + int(cell_h * 0.18)))
            except Exception:
                pass
            f_lbl = _load_font(max(16, int(cell_h * 0.14)), preset)
            lbl = f"Time: {c.answer}" if is_answer_key else "Time: _____"
            draw.text((x0 + 16, y1 - int(cell_h * 0.20)), lbl, fill="#B91C1C" if is_answer_key else "#0F172A", font=f_lbl)
        elif "|" in c.detected_text:
            a_str, op, b_str = c.detected_text.split("|", 2)
            inner_h = (y1 - y0) - 24
            f_num = _fit_font(draw, "888", preset, max_w=int(cell_w * 0.55), max_h=int(inner_h * 0.28), start_size=int(cell_h * 0.23), min_size=18)
            f_op = _load_font(max(20, int(inner_h * 0.22)), preset)
            f_ans = _fit_font(draw, c.answer or "8888", preset, max_w=int(cell_w * 0.62), max_h=int(inner_h * 0.24), start_size=int(cell_h * 0.20), min_size=16)

            right_x = x1 - int(cell_w * 0.14)
            y_top = y0 + int(cell_h * 0.12)
            y_bot = y0 + int(cell_h * 0.40)
            y_line = y0 + int(cell_h * 0.70)

            _draw_right_aligned(draw, a_str, right_x, y_top, f_num, "#0F172A")
            draw.text((x0 + int(cell_w * 0.16), y_bot + 2), op, fill=accent, font=f_op)
            _draw_right_aligned(draw, b_str, right_x, y_bot, f_num, "#0F172A")
            draw.line([(x0 + int(cell_w * 0.12), y_line), (x1 - int(cell_w * 0.08), y_line)], fill="#0F172A", width=3)
            if is_answer_key and c.answer:
                _draw_right_aligned(draw, c.answer, right_x, y_line + 6, f_ans, "#B91C1C")
        else:
            info = sanitize_render_text(c.detected_text or c.kind)
            draw.text((x0 + 18, y0 + int(cell_h * 0.35)), info, fill="#0F172A", font=f_qid)
            if is_answer_key and c.answer:
                draw.text((x0 + 18, y1 - int(cell_h * 0.20)), f"Answer: {c.answer}", fill="#B91C1C", font=f_qid)

    draw.text((pad_x, canvas_h - int(canvas_h * 0.042)), "Happy Paws Learning  •  US Letter (8.5 × 11 in)", fill="#64748B", font=f_meta)
    return page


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

    header_title = _ensure_english(
        sanitize_render_text(f"{title} — Answer Key" if is_answer_key else title),
        "Math Practice Worksheet — Answer Key" if is_answer_key else "Math Practice Worksheet",
    )
    draw.text((margin_x, top_y), header_title, fill=accent_hex, font=f_title)
    draw.rounded_rectangle(
        [canvas_w - 360, top_y + 4, canvas_w - margin_x, top_y + 72],
        radius=10,
        outline="#475569",
        width=3,
    )
    draw.text((canvas_w - 340, top_y + 18), f"Score:      /{max(1, len(cards))}", fill="#0F172A", font=f_meta)

    draw.line([(margin_x, top_y + 88), (canvas_w - margin_x, top_y + 88)], fill=accent_hex, width=5)
    draw.text((margin_x, top_y + 106), _ensure_english(sanitize_render_text(subtitle), "Directions: Complete each problem carefully."), fill="#1E293B", font=f_sub)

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
        elif "|" in c.detected_text:
            a_str, op, b_str = c.detected_text.split("|", 2)
            right_x = x1 - 44
            _draw_right_aligned(draw, a_str, right_x, y0 + 22, f_qid, "#0F172A")
            draw.text((x0 + 68, y0 + 60), op, fill=accent_hex, font=f_qid)
            _draw_right_aligned(draw, b_str, right_x, y0 + 60, f_qid, "#0F172A")
            draw.line([(x0 + 62, y0 + 104), (x1 - 36, y0 + 104)], fill="#0F172A", width=3)
            foot_y = y1 - 44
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
