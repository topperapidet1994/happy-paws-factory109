from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import random
import re
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont
import streamlit as st

from card_pipeline import QuestionCard, build_pack_zip
from gemini_vision_analyzer import (
    MODEL_CANDIDATES,
    _GEMINI_BASE,
    _clean_secret,
    _extract_json_object,
    _request_gemini,
    get_gemini_api_key,
)

_FONT_DIRS = [
    ".",
    "assets",
    "assets/fonts",
    "fonts",
    "static/fonts",
    "/usr/share/fonts/truetype/noto",
    "/usr/share/fonts/truetype/dejavu",
]

_FONT_PRESETS: Dict[str, List[str]] = {
    "auto": [
        "KGPrimaryPenmanship.ttf",
        "NotoSansThai-Bold.ttf",
        "Sarabun-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "penmanship": [
        "KGPrimaryPenmanship.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "noto_thai": [
        "NotoSansThai-Bold.ttf",
        "NotoSansThai-Regular.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "sarabun": [
        "Sarabun-Bold.ttf",
        "Sarabun-Regular.ttf",
        "DejaVuSans-Bold.ttf",
    ],
}

_PROMPT_TEMPLATES: Dict[str, str] = {
    "คูณ ป.2 (2 หลัก × 1 หลัก)": "สร้างแบบฝึกหัดการคูณ ป.2 ตัวคูณ 2 หลัก คูณ 1 หลัก 20 ข้อ จัดแบบ 4x5 แนวตั้งชิดขวา กรอบสวยสดใส อ่านง่าย พร้อมเฉลย",
    "บวก-ลบ ป.1–ป.2 (Ten Frame)": "สร้างใบงานคณิตศาสตร์ ป.1-ป.2 ผสม Ten Frame และบวกลบไม่เกิน 20 กรอบโค้งน่ารัก มีช่องชื่อและคะแนน",
    "อ่านเวลาบนนาฬิกา": "สร้างใบงานอ่านเวลาบนนาฬิกาเข็ม ชั่วโมงและนาทีลงตัวด้วย 5 นาที 12 ข้อ กรอบสะอาดพร้อมเฉลย",
    "สูตรคูณ 2–12": "สร้างแบบฝึกสูตรคูณแม่ 2-12 แบบแนวตั้ง 20 ข้อ สำหรับฝึกความเร็ว มีแถบเฉลยแยกหน้า",
}


@dataclass
class WorksheetDesignSpec:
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
    source_note: str = "Local Designer"


def _contains_thai(text: str) -> bool:
    return any("\u0e00" <= ch <= "\u0e7f" for ch in (text or ""))


def _ensure_english_text(text: str, fallback: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned or _contains_thai(cleaned):
        return fallback
    return cleaned


def _resolve_font_path(preset: str) -> Optional[str]:
    names = _FONT_PRESETS.get(preset, _FONT_PRESETS["auto"])
    for name in names:
        for base in _FONT_DIRS:
            p = os.path.join(base, name)
            if os.path.isfile(p):
                return p
    for root, _, files in os.walk("."):
        if root.count(os.sep) > 3:
            continue
        for f in files:
            low = f.lower()
            if low.endswith((".ttf", ".otf")) and any(
                k in low for k in ("penmanship", "noto", "sarabun", "prompt", "kanit", "dejavu")
            ):
                return os.path.join(root, f)
    return None


def _load_font(size: int, font_path: Optional[str]) -> ImageFont.ImageFont:
    sz = max(12, int(size))
    if font_path:
        try:
            return ImageFont.truetype(font_path, size=sz)
        except Exception:
            pass
    return ImageFont.load_default()


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> Tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1])


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: Optional[str],
    max_w: int,
    max_h: int,
    start_size: int,
    min_size: int = 14,
) -> ImageFont.ImageFont:
    size = max(min_size, int(start_size))
    while size > min_size:
        f = _load_font(size, font_path)
        tw, th = _text_size(draw, text, f)
        if tw <= max_w and th <= max_h:
            return f
        size -= 2
    return _load_font(min_size, font_path)


def _hex_to_rgb(hex_str: str, fallback: Tuple[int, int, int] = (30, 58, 95)) -> Tuple[int, int, int]:
    s = (hex_str or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return tuple(int(s[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
        except Exception:
            pass
    return fallback


def _infer_local_spec(prompt_th: str) -> WorksheetDesignSpec:
    p = (prompt_th or "").lower()
    spec = WorksheetDesignSpec(source_note="Local AI Blueprint")

    if any(k in p for k in ("นาฬิกา", "เวลา", "clock")):
        spec.title = "Telling Time Clocks"
        spec.subtitle = "Directions: Read the time shown on each clock."
        spec.math_mode = "clock_read"
        spec.cols, spec.rows = 3, 4
        spec.accent_hex = "#2B5B84"
        spec.frame_style = "rounded"
    elif any(k in p for k in ("ten frame", "สิบช่อง", "นับรูป", "ป.1")):
        spec.title = "Ten Frame True or False"
        spec.subtitle = "Directions: Count the dots and circle True or False."
        spec.math_mode = "ten_frame_tf"
        spec.cols, spec.rows = 2, 5
        spec.accent_hex = "#2E7D6B"
        spec.frame_style = "dashed"
    elif any(k in p for k in ("บวก", "add")):
        spec.title = "Addition Practice"
        spec.subtitle = "Directions: Add each pair of numbers carefully."
        spec.math_mode = "add_2d"
        spec.cols, spec.rows = 4, 5
        spec.accent_hex = "#1E3A5F"
    elif any(k in p for k in ("ลบ", "sub")):
        spec.title = "Subtraction Practice"
        spec.subtitle = "Directions: Subtract and find each difference."
        spec.math_mode = "sub_2d"
        spec.cols, spec.rows = 4, 5
        spec.accent_hex = "#6D3B6E"
    elif any(k in p for k in ("สูตรคูณ", "แม่")):
        spec.title = "Times Tables Drill"
        spec.subtitle = "Directions: Find each product accurately."
        spec.math_mode = "mul_table"
        spec.cols, spec.rows = 4, 5
        spec.accent_hex = "#1F4E78"
    else:
        spec.title = "Multiplication Practice"
        spec.subtitle = "Directions: Multiply vertically and write each answer."
        spec.math_mode = "mul_2x1"
        spec.cols, spec.rows = 4, 5
        spec.accent_hex = "#1E3A5F"

    if any(k in p for k in ("น่ารัก", "เด็ก", "ประ", "สดใส")):
        spec.frame_style = "dashed"
        spec.card_style = "rounded"
    if any(k in p for k in ("ลายมือ", "penmanship")):
        spec.font_preset = "penmanship"
    return spec


def design_worksheet_blueprint_with_gemini(
    prompt_th: str,
    api_key: str = "",
    preferred_model: str = "gemini-3.8-flash",
    ref_image_bytes: Optional[bytes] = None,
) -> Tuple[WorksheetDesignSpec, str]:
    key = get_gemini_api_key(api_key)
    fallback = _infer_local_spec(prompt_th)
    if not key:
        return fallback, "Local Blueprint (no GEMINI_API_KEY)"

    system_prompt = (
        "You are an educational worksheet designer for US Letter (8.5x11 in) printables.\n"
        "Based on the user's description (which may be in Thai), design ONE cohesive worksheet page.\n"
        "CRITICAL: ALL output fields (title, subtitle) MUST be written in natural English ONLY.\n"
        "Return ONLY valid JSON with this exact schema:\n"
        "{\n"
        '  "title": "English worksheet title",\n'
        '  "subtitle": "Directions: concise English instruction",\n'
        '  "accent_hex": "#1E3A5F",\n'
        '  "frame_style": "double | dashed | rounded",\n'
        '  "card_style": "rounded | dashed | sharp",\n'
        '  "font_preset": "auto | penmanship | noto_thai | sarabun",\n'
        '  "cols": 4,\n'
        '  "rows": 5,\n'
        '  "math_mode": "mul_2x1 | mul_table | add_2d | sub_2d | ten_frame_tf | clock_read",\n'
        '  "min_a": 12, "max_a": 99, "min_b": 2, "max_b": 9,\n'
        '  "show_name_line": true,\n'
        '  "show_score_box": true\n'
        "}\n"
        "Rules: cols in [1..5], rows in [2..8], English only, no markdown."
    )

    parts: List[Dict[str, Any]] = [{"text": f"{system_prompt}\n\nUser request: {prompt_th}"}]
    if ref_image_bytes:
        from gemini_vision_analyzer import _prepare_jpeg_b64

        b64_img, _ = _prepare_jpeg_b64(ref_image_bytes, max_side=1280)
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64_img}})

    pref = _clean_secret(preferred_model)
    models = [pref] + [m for m in MODEL_CANDIDATES if m != pref]
    headers = {"Content-Type": "application/json", "x-goog-api-key": key}
    errors: List[str] = []

    for model_name in models:
        m_clean = re.sub(r"[^A-Za-z0-9._-]", "", model_name or "")
        if not m_clean:
            continue
        url = f"{_GEMINI_BASE}/{m_clean}:generateContent"
        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {"temperature": 0.35, "responseMimeType": "application/json"},
        }
        try:
            code, text = _request_gemini("POST", url, headers=headers, payload=payload, timeout=40)
            if code in (400, 401, 403, 404, 429):
                errors.append(f"{m_clean}:{code}")
                if code in (401, 403):
                    break
                continue
            if code >= 400:
                errors.append(f"{m_clean}:HTTP {code}")
                continue
            data = json.loads(text)
            cands = data.get("candidates") or []
            raw_parts = ((cands[0] or {}).get("content") or {}).get("parts") or []
            raw_json = "".join(str(p.get("text", "")) for p in raw_parts if isinstance(p, dict))
            obj = _extract_json_object(raw_json)

            spec = WorksheetDesignSpec(
                title=_ensure_english_text(str(obj.get("title") or ""), fallback.title)[:80],
                subtitle=_ensure_english_text(str(obj.get("subtitle") or ""), fallback.subtitle)[:120],
                accent_hex=str(obj.get("accent_hex") or fallback.accent_hex).strip(),
                frame_style=obj.get("frame_style") if obj.get("frame_style") in ("double", "dashed", "rounded") else fallback.frame_style,
                card_style=obj.get("card_style") if obj.get("card_style") in ("rounded", "dashed", "sharp") else fallback.card_style,
                font_preset=obj.get("font_preset") if obj.get("font_preset") in _FONT_PRESETS else fallback.font_preset,
                cols=max(1, min(5, int(obj.get("cols", fallback.cols) or fallback.cols))),
                rows=max(2, min(8, int(obj.get("rows", fallback.rows) or fallback.rows))),
                math_mode=obj.get("math_mode") if obj.get("math_mode") in ("mul_2x1", "mul_table", "add_2d", "sub_2d", "ten_frame_tf", "clock_read") else fallback.math_mode,
                min_a=max(1, int(obj.get("min_a", fallback.min_a) or fallback.min_a)),
                max_a=max(2, int(obj.get("max_a", fallback.max_a) or fallback.max_a)),
                min_b=max(1, int(obj.get("min_b", fallback.min_b) or fallback.min_b)),
                max_b=max(2, int(obj.get("max_b", fallback.max_b) or fallback.max_b)),
                show_name_line=bool(obj.get("show_name_line", True)),
                show_score_box=bool(obj.get("show_score_box", True)),
                source_note=f"Gemini ({m_clean})",
            )
            if spec.max_a < spec.min_a:
                spec.min_a, spec.max_a = spec.max_a, spec.min_a
            if spec.max_b < spec.min_b:
                spec.min_b, spec.max_b = spec.max_b, spec.min_b
            return spec, f"Gemini designed ({m_clean})"
        except Exception as exc:
            errors.append(f"{m_clean}:{exc}")

    return fallback, f"Fallback Blueprint ({' | '.join(errors[:3])})"


def _build_page_cards(spec: WorksheetDesignSpec, seed: int, page_num: int) -> List[QuestionCard]:
    rng = random.Random(int(seed) * 10007 + int(page_num) * 131)
    total = max(1, spec.cols * spec.rows)
    cards: List[QuestionCard] = []

    for i in range(total):
        kind = spec.math_mode
        dots = 0
        shown = 0
        has_tf = False
        text = ""
        ans = ""

        if kind == "ten_frame_tf":
            has_tf = True
            dots = rng.randint(1, 10)
            is_true = rng.choice([True, False])
            shown = dots if is_true else rng.choice([n for n in range(1, 11) if n != dots])
            text = f"Shown: {shown}"
            ans = "True" if is_true else "False"
        elif kind == "clock_read":
            hr = rng.randint(1, 12)
            mn = rng.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55])
            text = f"{hr}:{mn:02d}"
            ans = text
        elif kind == "add_2d":
            a = rng.randint(max(10, spec.min_a), max(12, spec.max_a))
            b = rng.randint(max(2, spec.min_b), max(10, spec.max_b))
            text = f"{a}|+|{b}"
            ans = str(a + b)
        elif kind == "sub_2d":
            a = rng.randint(max(20, spec.min_a), max(25, spec.max_a))
            b = rng.randint(1, max(2, min(a - 1, spec.max_b)))
            text = f"{a}|-|{b}"
            ans = str(a - b)
        elif kind == "mul_table":
            a = rng.randint(2, 12)
            b = rng.randint(2, 12)
            text = f"{a}|×|{b}"
            ans = str(a * b)
        else:
            a = rng.randint(max(10, spec.min_a), max(12, spec.max_a))
            b = rng.randint(max(2, spec.min_b), max(9, spec.max_b))
            text = f"{a}|×|{b}"
            ans = str(a * b)

        cards.append(
            QuestionCard(
                qid=i + 1,
                card_bbox=(0.0, 0.0, 1.0, 1.0),
                kind=kind,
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


def _draw_dashed_rect(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    fill: Tuple[int, int, int],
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
    fill: Tuple[int, int, int],
) -> None:
    tw, _ = _text_size(draw, text, font)
    draw.text((right_x - tw, y), text, fill=fill, font=font)


def _render_blueprint_page(
    spec: WorksheetDesignSpec,
    cards: List[QuestionCard],
    page_num: int,
    total_pages: int,
    is_answer_key: bool,
    page_size: Tuple[int, int],
) -> Image.Image:
    w, h = page_size
    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    font_path = _resolve_font_path(spec.font_preset)
    accent = (185, 42, 42) if is_answer_key else _hex_to_rgb(spec.accent_hex)
    banner_bg = (254, 243, 243) if is_answer_key else (243, 247, 252)

    title_en = _ensure_english_text(spec.title, "Math Practice Worksheet")
    subtitle_en = _ensure_english_text(spec.subtitle, "Directions: Complete each problem carefully.")

    outer = int(min(w, h) * 0.042)
    ox0, oy0, ox1, oy1 = outer, outer, w - outer, h - outer
    if spec.frame_style == "double":
        draw.rounded_rectangle([ox0, oy0, ox1, oy1], radius=24, outline=accent, width=6)
        inset = int(outer * 0.28)
        draw.rounded_rectangle([ox0 + inset, oy0 + inset, ox1 - inset, oy1 - inset], radius=18, outline=(165, 175, 190), width=2)
    elif spec.frame_style == "dashed":
        _draw_dashed_rect(draw, (ox0, oy0, ox1, oy1), fill=accent, width=5, dash=22, gap=14)
    else:
        draw.rounded_rectangle([ox0, oy0, ox1, oy1], radius=38, outline=accent, width=6)

    pad_x = int(w * 0.072)
    top_y = int(h * 0.058)
    banner_h = int(h * 0.076)
    draw.rounded_rectangle([pad_x, top_y, w - pad_x, top_y + banner_h], radius=18, fill=banner_bg, outline=accent, width=3)

    heading = f"{title_en} — Answer Key" if is_answer_key else title_en
    f_title = _fit_font(draw, heading, font_path, max_w=int((w - pad_x * 2) * 0.76), max_h=int(banner_h * 0.54), start_size=int(w * 0.028))
    _, th = _text_size(draw, heading, f_title)
    draw.text((pad_x + 24, top_y + (banner_h - th) // 2 - 2), heading, fill=accent if is_answer_key else (20, 32, 48), font=f_title)

    f_badge = _load_font(max(16, int(w * 0.0145)), font_path)
    badge = f"Page {page_num}/{total_pages}"
    bw, bh = _text_size(draw, badge, f_badge)
    draw.rounded_rectangle([w - pad_x - bw - 34, top_y + (banner_h - bh) // 2 - 8, w - pad_x - 16, top_y + (banner_h + bh) // 2 + 8], radius=12, fill=accent)
    draw.text((w - pad_x - bw - 25, top_y + (banner_h - bh) // 2 - 2), badge, fill=(255, 255, 255), font=f_badge)

    meta_y = top_y + banner_h + int(h * 0.016)
    f_meta = _load_font(max(16, int(w * 0.0145)), font_path)
    meta_parts = []
    if spec.show_name_line:
        meta_parts.append("Name: _____________________________")
    if spec.show_score_box:
        meta_parts.append("Score: _______")
    if meta_parts:
        draw.text((pad_x, meta_y), "    ".join(meta_parts), fill=(40, 50, 65), font=f_meta)
        meta_y += int(h * 0.028)
    draw.text((pad_x, meta_y), subtitle_en, fill=(85, 95, 110), font=f_meta)

    grid_top = meta_y + int(h * 0.036)
    grid_bottom = h - int(h * 0.064)
    grid_w = w - pad_x * 2
    grid_h = max(300, grid_bottom - grid_top)

    gap_x = max(12, int(grid_w * 0.022))
    gap_y = max(12, int(grid_h * 0.018))
    cell_w = (grid_w - gap_x * (spec.cols - 1)) / spec.cols
    cell_h = (grid_h - gap_y * (spec.rows - 1)) / spec.rows

    f_qid = _load_font(max(15, int(w * 0.013)), font_path)

    for idx, c in enumerate(cards):
        r, col = divmod(idx, spec.cols)
        x0 = int(pad_x + col * (cell_w + gap_x))
        y0 = int(grid_top + r * (cell_h + gap_y))
        x1 = int(x0 + cell_w)
        y1 = int(y0 + cell_h)

        if spec.card_style == "rounded":
            draw.rounded_rectangle([x0, y0, x1, y1], radius=16, outline=(65, 78, 96), width=3, fill=(255, 255, 255))
        elif spec.card_style == "dashed":
            _draw_dashed_rect(draw, (x0, y0, x1, y1), fill=(85, 98, 116), width=2, dash=10, gap=6)
        else:
            draw.rectangle([x0, y0, x1, y1], outline=(105, 118, 136), width=2, fill=(255, 255, 255))

        draw.text((x0 + 12, y0 + 8), f"{c.qid}.", fill=accent, font=f_qid)

        if c.kind == "ten_frame_tf":
            tf_w = min(int(cell_w * 0.84), int(cell_h * 0.54) * 2)
            tf_h = min(int(cell_h * 0.48), 160)
            tx0 = x0 + (int(cell_w) - tf_w) // 2
            ty0 = y0 + int(cell_h * 0.22)
            cw, ch = tf_w / 5.0, tf_h / 2.0
            for k in range(10):
                rr, cc = divmod(k, 5)
                cx0 = tx0 + cc * cw
                cy0 = ty0 + rr * ch
                draw.rectangle([cx0, cy0, cx0 + cw, cy0 + ch], outline=(45, 55, 70), width=2)
                if k < c.dots_count:
                    rad = min(cw, ch) * 0.30
                    cx, cy = cx0 + cw / 2.0, cy0 + ch / 2.0
                    draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=accent)
            f_lbl = _load_font(max(16, int(cell_h * 0.13)), font_path)
            lbl = f"{c.detected_text}  |  Answer: {c.answer}" if is_answer_key else f"{c.detected_text}  |  [ ] True  [ ] False"
            draw.text((x0 + 14, y1 - int(cell_h * 0.20)), lbl, fill=(185, 30, 30) if is_answer_key else (35, 45, 60), font=f_lbl)
        elif "|" in c.detected_text:
            a_str, op, b_str = c.detected_text.split("|", 2)
            inner_h = (y1 - y0) - 24
            f_num = _fit_font(draw, "888", font_path, max_w=int(cell_w * 0.55), max_h=int(inner_h * 0.28), start_size=int(cell_h * 0.23), min_size=18)
            f_op = _load_font(max(20, int(inner_h * 0.22)), font_path)
            f_ans = _fit_font(draw, c.answer or "8888", font_path, max_w=int(cell_w * 0.62), max_h=int(inner_h * 0.24), start_size=int(cell_h * 0.20), min_size=16)

            right_x = x1 - int(cell_w * 0.14)
            y_top = y0 + int(cell_h * 0.12)
            y_bot = y0 + int(cell_h * 0.40)
            y_line = y0 + int(cell_h * 0.70)

            _draw_right_aligned(draw, a_str, right_x, y_top, f_num, (20, 26, 38))
            draw.text((x0 + int(cell_w * 0.16), y_bot + 2), op, fill=accent, font=f_op)
            _draw_right_aligned(draw, b_str, right_x, y_bot, f_num, (20, 26, 38))
            draw.line([(x0 + int(cell_w * 0.12), y_line), (x1 - int(cell_w * 0.08), y_line)], fill=(25, 32, 44), width=3)
            if is_answer_key and c.answer:
                _draw_right_aligned(draw, c.answer, right_x, y_line + 6, f_ans, (185, 28, 28))
        else:
            f_clk = _fit_font(draw, c.detected_text, font_path, max_w=int(cell_w * 0.8), max_h=int(cell_h * 0.35), start_size=int(cell_h * 0.26))
            draw.text((x0 + 18, y0 + int(cell_h * 0.32)), f"Time: {c.detected_text if is_answer_key else '____'}", fill=(185, 28, 28) if is_answer_key else (25, 32, 44), font=f_clk)

    draw.text((pad_x, h - int(h * 0.042)), "Happy Paws Learning  •  US Letter (8.5 × 11 in)", fill=(115, 125, 140), font=f_meta)
    return img


def render_clone_studio_page() -> None:
    st.subheader("AI Worksheet Studio (Gemini Designs • Python Builds)")
    st.caption("อธิบายเป็นภาษาไทยได้ แต่เนื้อหาบนใบงานและเฉลยจะถูกสร้างเป็นภาษาอังกฤษเสมอ")

    col_ctrl, col_main = st.columns([1, 2.2], gap="large")

    with col_ctrl:
        template_key = st.selectbox("ตัวอย่างคำสั่งด่วน", ["กำหนดเอง"] + list(_PROMPT_TEMPLATES.keys()))
        default_prompt = _PROMPT_TEMPLATES.get(template_key, "")
        prompt_th = st.text_area(
            "อธิบายใบงานที่อยากได้ (ภาษาไทย)",
            value=st.session_state.get("ai_studio_prompt", default_prompt or _PROMPT_TEMPLATES["คูณ ป.2 (2 หลัก × 1 หลัก)"]),
            height=120,
        )
        ref_upload = st.file_uploader("ภาพอ้างอิงสไตล์ (ไม่บังคับ)", type=["png", "jpg", "jpeg"])

        model_name = st.selectbox("Gemini Model", MODEL_CANDIDATES, index=0)
        api_key_input = st.text_input("GEMINI_API_KEY (ถ้าไม่ตั้งใน Secrets)", type="password")

        dpi_choice = st.selectbox("ขนาด 8.5×11 นิ้ว", ["200 DPI (1700×2200)", "300 DPI (2550×3300)"], index=0)
        page_size = (2550, 3300) if "300 DPI" in dpi_choice else (1700, 2200)

        num_pages = st.slider("จำนวนหน้า (สูงสุด 100)", min_value=1, max_value=100, value=10)
        seed = st.number_input("Seed สุ่มโจทย์", min_value=1, max_value=999999, value=42)
        gen_design = st.button("1. ให้ Gemini ออกแบบหน้าต้นฉบับ", type="primary", use_container_width=True)

    if "ai_design_spec" not in st.session_state:
        st.session_state["ai_design_spec"] = _infer_local_spec(prompt_th)
        st.session_state["ai_design_status"] = "Ready (English output enforced)"

    if gen_design:
        ref_bytes = ref_upload.getvalue() if ref_upload is not None else None
        with st.spinner("Designing English worksheet blueprint..."):
            spec, status = design_worksheet_blueprint_with_gemini(
                prompt_th=prompt_th,
                api_key=api_key_input,
                preferred_model=model_name,
                ref_image_bytes=ref_bytes,
            )
        st.session_state["ai_design_spec"] = spec
        st.session_state["ai_design_status"] = status
        st.session_state["ai_studio_prompt"] = prompt_th
        st.session_state.pop("ai_studio_zip", None)

    spec: WorksheetDesignSpec = st.session_state["ai_design_spec"]
    st.caption(f"สถานะ: {st.session_state.get('ai_design_status', '')}")

    with col_main:
        with st.expander("ปรับแต่ง Blueprint (English Output)", expanded=False):
            spec.title = _ensure_english_text(
                st.text_input("Title (English)", value=spec.title, key="spec_title"),
                "Math Practice Worksheet",
            )
            spec.subtitle = _ensure_english_text(
                st.text_input("Directions (English)", value=spec.subtitle, key="spec_sub"),
                "Directions: Complete each problem carefully.",
            )
            c1, c2, c3 = st.columns(3)
            spec.cols = c1.number_input("Columns", min_value=1, max_value=5, value=int(spec.cols), key="spec_cols")
            spec.rows = c2.number_input("Rows", min_value=2, max_value=8, value=int(spec.rows), key="spec_rows")
            spec.accent_hex = c3.color_picker("Accent Color", value=spec.accent_hex, key="spec_color")

        p1_cards = _build_page_cards(spec, seed=int(seed), page_num=1)
        preview_img = _render_blueprint_page(
            spec=spec,
            cards=p1_cards,
            page_num=1,
            total_pages=int(num_pages),
            is_answer_key=False,
            page_size=page_size,
        )
        st.image(preview_img, caption="Master Page 1 Preview (8.5×11\" Full Frame, English)", use_container_width=True)

        col_b, col_d = st.columns([1.4, 1.0])
        with col_b:
            if st.button("2. สร้างแพ็ก ZIP (ใบงาน + เฉลย)", type="primary", use_container_width=True):
                with st.spinner("Generating English worksheets & answer keys..."):
                    work_pages, ans_pages = [], []
                    for p in range(1, int(num_pages) + 1):
                        p_cards = _build_page_cards(spec, seed=int(seed), page_num=p)
                        work_pages.append(_render_blueprint_page(spec, p_cards, p, int(num_pages), False, page_size))
                        ans_pages.append(_render_blueprint_page(spec, p_cards, p, int(num_pages), True, page_size))
                    st.session_state["ai_studio_zip"] = build_pack_zip(work_pages, ans_pages, base_name="happy_paws_ai_pack")

        zip_bytes = st.session_state.get("ai_studio_zip")
        with col_d:
            if zip_bytes:
                st.download_button("ดาวน์โหลด ZIP แพ็กใบงาน", data=zip_bytes, file_name="happy_paws_ai_pack.zip", mime="application/zip", use_container_width=True)
            else:
                st.button("ดาวน์โหลด ZIP แพ็กใบงาน", disabled=True, use_container_width=True)
