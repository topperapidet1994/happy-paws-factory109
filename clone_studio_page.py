from __future__ import annotations

from dataclasses import dataclass
import json
import math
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
    _prepare_jpeg_b64,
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
    "auto": ["KGPrimaryPenmanship.ttf", "DejaVuSans-Bold.ttf"],
    "penmanship": ["KGPrimaryPenmanship.ttf", "DejaVuSans-Bold.ttf"],
    "noto_thai": ["NotoSansThai-Bold.ttf", "DejaVuSans-Bold.ttf"],
    "sarabun": ["Sarabun-Bold.ttf", "DejaVuSans-Bold.ttf"],
}

_MODE_SPECS: Dict[str, Dict[str, Any]] = {
    "counting_1_10": {
        "keywords": ("นับ", "counting", "count 1", "1 to 10", "1-10"),
        "title": "Counting 1 to 10",
        "subtitle": "Directions: Count the dots in each box and write the number.",
        "card_layout": "counting_grid",
        "cols": 2,
        "rows": 5,
        "accent_hex": "#2E7D6B",
        "min_a": 1,
        "max_a": 10,
        "min_b": 1,
        "max_b": 10,
    },
    "mul_2x1": {
        "keywords": ("คูณ 2 หลัก", "multiply", "multiplication", "x", "×"),
        "title": "Multiplication Practice",
        "subtitle": "Directions: Multiply vertically and write each answer.",
        "card_layout": "vertical_math",
        "cols": 4,
        "rows": 5,
        "accent_hex": "#1E3A5F",
        "min_a": 12,
        "max_a": 99,
        "min_b": 2,
        "max_b": 9,
    },
    "mul_table": {
        "keywords": ("สูตรคูณ", "แม่", "times table", "table"),
        "title": "Times Tables Drill",
        "subtitle": "Directions: Multiply each pair and write the product.",
        "card_layout": "vertical_math",
        "cols": 4,
        "rows": 5,
        "accent_hex": "#1F4E78",
        "min_a": 2,
        "max_a": 12,
        "min_b": 2,
        "max_b": 12,
    },
    "add_2d": {
        "keywords": ("บวก", "add", "addition", "+"),
        "title": "Addition Practice",
        "subtitle": "Directions: Add each pair of numbers carefully.",
        "card_layout": "vertical_math",
        "cols": 4,
        "rows": 5,
        "accent_hex": "#1E3A5F",
        "min_a": 12,
        "max_a": 89,
        "min_b": 11,
        "max_b": 49,
    },
    "sub_2d": {
        "keywords": ("ลบ", "sub", "subtraction", "-"),
        "title": "Subtraction Practice",
        "subtitle": "Directions: Subtract and write each difference.",
        "card_layout": "vertical_math",
        "cols": 4,
        "rows": 5,
        "accent_hex": "#6D3B6E",
        "min_a": 25,
        "max_a": 99,
        "min_b": 5,
        "max_b": 24,
    },
    "div_basic": {
        "keywords": ("หาร", "divide", "division", "÷", "/"),
        "title": "Division Practice",
        "subtitle": "Directions: Divide and write each quotient.",
        "card_layout": "horizontal_eq",
        "cols": 3,
        "rows": 5,
        "accent_hex": "#1F4E78",
        "min_a": 2,
        "max_a": 12,
        "min_b": 2,
        "max_b": 10,
    },
    "compare_num": {
        "keywords": ("เปรียบเทียบ", "มากกว่า", "น้อยกว่า", "compare", ">", "<"),
        "title": "Compare Numbers",
        "subtitle": "Directions: Compare both sides and write >, <, or =.",
        "card_layout": "compare_boxes",
        "cols": 3,
        "rows": 5,
        "accent_hex": "#2E7D6B",
        "min_a": 10,
        "max_a": 99,
        "min_b": 10,
        "max_b": 99,
    },
    "ten_frame_tf": {
        "keywords": ("ten frame", "สิบช่อง", "true or false"),
        "title": "Ten Frame True or False",
        "subtitle": "Directions: Count the dots and circle True or False.",
        "card_layout": "ten_frame",
        "cols": 2,
        "rows": 5,
        "accent_hex": "#2E7D6B",
        "min_a": 1,
        "max_a": 10,
        "min_b": 1,
        "max_b": 10,
    },
    "clock_read": {
        "keywords": ("นาฬิกา", "เวลา", "clock", "time"),
        "title": "Telling Time Clocks",
        "subtitle": "Directions: Read the hands on each clock and write the time.",
        "card_layout": "clock_face",
        "cols": 3,
        "rows": 4,
        "accent_hex": "#2B5B84",
        "min_a": 1,
        "max_a": 12,
        "min_b": 0,
        "max_b": 55,
    },
}

_PROMPT_TEMPLATES: Dict[str, str] = {
    "นับ 1–10": "ใบงานนับจำนวน 1-10 ในกล่อง 10 ข้อ จัด 2x5 พร้อมเฉลย",
    "คูณ ป.2 (2 หลัก × 1 หลัก)": "แบบฝึกหัดการคูณ 2 หลัก คูณ 1 หลัก แนวตั้ง 20 ข้อ จัดตาราง 4x5 พร้อมเฉลย",
    "บวก ป.2 แนวตั้ง": "แบบฝึกหัดการบวก 2 หลัก แนวตั้ง 20 ข้อ พร้อมเฉลย",
    "ลบ ป.2 แนวตั้ง": "แบบฝึกหัดการลบ 2 หลัก แนวตั้ง 20 ข้อ พร้อมเฉลย",
    "หารเบื้องต้น": "แบบฝึกหัดการหารพื้นฐาน 15 ข้อ พร้อมเฉลย",
    "เปรียบเทียบจำนวน": "ใบงานเปรียบเทียบจำนวน มากกว่า น้อยกว่า เท่ากับ 15 ข้อ",
    "Ten Frame True/False": "ใบงาน Ten Frame นับจุดและตัดสิน True หรือ False 10 ข้อ",
    "อ่านเวลาบนนาฬิกา": "ใบงานอ่านเวลาบนนาฬิกาเข็ม แบ่ง 5 นาที 12 ข้อ",
}


@dataclass
class WorksheetDesignSpec:
    title: str = "Multiplication Practice"
    subtitle: str = "Directions: Multiply vertically and write each answer."
    accent_hex: str = "#1E3A5F"
    frame_style: str = "double"           # double | dashed | rounded
    card_style: str = "rounded"           # rounded | dashed | sharp
    card_layout: str = "vertical_math"    # vertical_math | horizontal_eq | compare_boxes | ten_frame | counting_grid | clock_face
    font_preset: str = "auto"
    cols: int = 4
    rows: int = 5
    math_mode: str = "mul_2x1"
    min_a: int = 12
    max_a: int = 99
    min_b: int = 2
    max_b: int = 9
    header_ratio: float = 0.088
    margin_ratio: float = 0.040
    gap_ratio: float = 0.020
    show_name_line: bool = True
    show_score_box: bool = True
    source_note: str = "AI-Guided Blueprint"


def _contains_thai(text: str) -> bool:
    return any("\u0e00" <= ch <= "\u0e7f" for ch in (text or ""))


def _ensure_english_text(text: str, fallback: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned or _contains_thai(cleaned):
        return fallback
    return cleaned


def _resolve_mode_from_prompt(prompt_th: str, fallback_mode: str = "mul_2x1") -> str:
    p = (prompt_th or "").lower()
    priority_order = [
        "ten_frame_tf",
        "clock_read",
        "compare_num",
        "div_basic",
        "sub_2d",
        "add_2d",
        "mul_table",
        "mul_2x1",
        "counting_1_10",
    ]
    for mode_id in priority_order:
        if any(k in p for k in _MODE_SPECS[mode_id]["keywords"]):
            return mode_id
    return fallback_mode if fallback_mode in _MODE_SPECS else "mul_2x1"


def _align_spec_to_prompt(spec: WorksheetDesignSpec, prompt_th: str) -> WorksheetDesignSpec:
    mode = _resolve_mode_from_prompt(prompt_th, fallback_mode=spec.math_mode)
    cfg = _MODE_SPECS[mode]

    # ความจริงหลักมาจาก mode เดียวเสมอ: ชื่อเรื่อง คำสั่ง โครงการ์ด และโหมดโจทย์ตรงกัน 100%
    spec.math_mode = mode
    spec.card_layout = cfg["card_layout"]
    spec.title = cfg["title"]
    spec.subtitle = cfg["subtitle"]

    if mode in ("counting_1_10", "ten_frame_tf"):
        spec.cols = max(2, min(3, spec.cols))
        spec.rows = max(3, min(5, spec.rows))
    elif mode == "clock_read":
        spec.cols = max(2, min(4, spec.cols))
        spec.rows = max(3, min(5, spec.rows))
    else:
        spec.cols = max(2, min(5, spec.cols))
        spec.rows = max(3, min(6, spec.rows))
    return spec


def _resolve_font_path(preset: str) -> Optional[str]:
    names = _FONT_PRESETS.get(preset, _FONT_PRESETS["auto"])
    for name in names:
        for base in _FONT_DIRS:
            p = os.path.join(base, name)
            if os.path.isfile(p):
                return p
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
    min_size: int = 12,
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
    mode = _resolve_mode_from_prompt(prompt_th, fallback_mode="mul_2x1")
    cfg = _MODE_SPECS[mode]
    spec = WorksheetDesignSpec(
        title=cfg["title"],
        subtitle=cfg["subtitle"],
        accent_hex=cfg["accent_hex"],
        card_layout=cfg["card_layout"],
        cols=cfg["cols"],
        rows=cfg["rows"],
        math_mode=mode,
        min_a=cfg["min_a"],
        max_a=cfg["max_a"],
        min_b=cfg["min_b"],
        max_b=cfg["max_b"],
        source_note="Local Blueprint",
    )
    return _align_spec_to_prompt(spec, prompt_th)


def _parse_gemini_code_patch(raw_text: str) -> Dict[str, Any]:
    try:
        obj = _extract_json_object(raw_text)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def design_worksheet_blueprint_with_gemini(
    prompt_th: str,
    api_key: str = "",
    preferred_model: str = "gemini-3.8-flash",
    ref_image_bytes: Optional[bytes] = None,
) -> Tuple[WorksheetDesignSpec, str]:
    fallback = _infer_local_spec(prompt_th)
    key = get_gemini_api_key(api_key)
    if not key:
        return fallback, "Local Blueprint (English locked; no GEMINI_API_KEY)"

    system_prompt = (
        "You are an autonomous worksheet designer. Plan a fresh layout for THIS run based on the Thai prompt.\n"
        "ALL text fields (title, subtitle) MUST be English ONLY.\n"
        "Return ONLY JSON:\n"
        "{\n"
        '  "math_mode": "counting_1_10 | mul_2x1 | mul_table | add_2d | sub_2d | div_basic | compare_num | ten_frame_tf | clock_read",\n'
        '  "title": "English title",\n'
        '  "subtitle": "Directions: concise English instruction",\n'
        '  "accent_hex": "#1E3A5F",\n'
        '  "frame_style": "double | dashed | rounded",\n'
        '  "card_style": "rounded | dashed | sharp",\n'
        '  "font_preset": "auto | penmanship | noto_thai | sarabun",\n'
        '  "cols": 4, "rows": 5,\n'
        '  "header_ratio": 0.088, "margin_ratio": 0.040, "gap_ratio": 0.020,\n'
        '  "min_a": 12, "max_a": 99, "min_b": 2, "max_b": 9\n'
        "}"
    )

    parts: List[Dict[str, Any]] = [{"text": f"{system_prompt}\n\nUser request: {prompt_th}"}]
    if ref_image_bytes:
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
            "generationConfig": {"temperature": 0.65, "responseMimeType": "application/json"},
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
            obj = _parse_gemini_code_patch(raw_json)

            spec = WorksheetDesignSpec(
                title=_ensure_english_text(str(obj.get("title") or ""), fallback.title)[:80],
                subtitle=_ensure_english_text(str(obj.get("subtitle") or ""), fallback.subtitle)[:120],
                accent_hex=str(obj.get("accent_hex") or fallback.accent_hex).strip(),
                frame_style=obj.get("frame_style") if obj.get("frame_style") in ("double", "dashed", "rounded") else fallback.frame_style,
                card_style=obj.get("card_style") if obj.get("card_style") in ("rounded", "dashed", "sharp") else fallback.card_style,
                card_layout=fallback.card_layout,
                font_preset=obj.get("font_preset") if obj.get("font_preset") in _FONT_PRESETS else fallback.font_preset,
                cols=max(2, min(5, int(obj.get("cols", fallback.cols) or fallback.cols))),
                rows=max(3, min(6, int(obj.get("rows", fallback.rows) or fallback.rows))),
                math_mode=str(obj.get("math_mode") or fallback.math_mode).strip(),
                header_ratio=max(0.068, min(0.12, float(obj.get("header_ratio", fallback.header_ratio) or fallback.header_ratio))),
                margin_ratio=max(0.032, min(0.06, float(obj.get("margin_ratio", fallback.margin_ratio) or fallback.margin_ratio))),
                gap_ratio=max(0.012, min(0.035, float(obj.get("gap_ratio", fallback.gap_ratio) or fallback.gap_ratio))),
                min_a=max(1, int(obj.get("min_a", fallback.min_a) or fallback.min_a)),
                max_a=max(2, int(obj.get("max_a", fallback.max_a) or fallback.max_a)),
                min_b=max(0, int(obj.get("min_b", fallback.min_b) or fallback.min_b)),
                max_b=max(2, int(obj.get("max_b", fallback.max_b) or fallback.max_b)),
                source_note=f"Gemini ({m_clean})",
            )
            spec = _align_spec_to_prompt(spec, prompt_th)
            return spec, f"AI planned ({m_clean})"
        except Exception as exc:
            errors.append(f"{m_clean}:{exc}")

    return fallback, f"Fallback ({' | '.join(errors[:2])})"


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

        if kind == "counting_1_10":
            cnt = rng.randint(1, 10)
            dots = cnt
            text = f"Count: {cnt}"
            ans = str(cnt)
        elif kind == "ten_frame_tf":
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
        elif kind == "div_basic":
            b = rng.randint(2, 10)
            q = rng.randint(2, 12)
            a = b * q
            text = f"{a} ÷ {b} = "
            ans = str(q)
        elif kind == "compare_num":
            a = rng.randint(max(10, spec.min_a), max(12, spec.max_a))
            b = rng.randint(max(10, spec.min_b), max(12, spec.max_b))
            text = f"{a}|{b}"
            ans = ">" if a > b else ("<" if a < b else "=")
        elif kind == "add_2d":
            a = rng.randint(max(10, spec.min_a), max(12, spec.max_a))
            b = rng.randint(max(2, spec.min_b), max(10, spec.max_b))
            text = f"{a}|+|{b}"
            ans = str(a + b)
        elif kind == "sub_2d":
            a = rng.randint(max(25, spec.min_a), max(30, spec.max_a))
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


def _draw_clock_face(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    hour: int,
    minute: int,
    accent: Tuple[int, int, int],
    font_path: Optional[str],
) -> None:
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(255, 255, 255), outline=(25, 35, 48), width=3)
    for m in range(60):
        ang = math.radians(m * 6 - 90)
        r_out = radius - 2
        r_in = radius - (radius * 0.16 if m % 5 == 0 else radius * 0.08)
        draw.line(
            [(cx + r_in * math.cos(ang), cy + r_in * math.sin(ang)), (cx + r_out * math.cos(ang), cy + r_out * math.sin(ang))],
            fill=(30, 41, 59),
            width=2 if m % 5 == 0 else 1,
        )
    f_num = _load_font(max(11, int(radius * 0.22)), font_path)
    for n in range(1, 13):
        ang = math.radians(n * 30 - 90)
        tx = cx + math.cos(ang) * (radius * 0.68)
        ty = cy + math.sin(ang) * (radius * 0.68)
        tw, th = _text_size(draw, str(n), f_num)
        draw.text((tx - tw / 2, ty - th / 2), str(n), fill=(15, 23, 42), font=f_num)

    h_ang = math.radians(((hour % 12) + minute / 60.0) * 30 - 90)
    m_ang = math.radians(minute * 6 - 90)
    draw.line([(cx, cy), (cx + math.cos(h_ang) * radius * 0.46, cy + math.sin(h_ang) * radius * 0.46)], fill=(15, 23, 42), width=4)
    draw.line([(cx, cy), (cx + math.cos(m_ang) * radius * 0.72, cy + math.sin(m_ang) * radius * 0.72)], fill=accent, width=3)
    draw.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=accent)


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
    store_brand: str = "Happy Paws Learning",
) -> Image.Image:
    w, h = page_size
    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    font_path = _resolve_font_path(spec.font_preset)
    accent = (185, 42, 42) if is_answer_key else _hex_to_rgb(spec.accent_hex)
    banner_bg = (254, 243, 243) if is_answer_key else (243, 247, 252)

    title_en = _ensure_english_text(spec.title, "Math Practice Worksheet")
    subtitle_en = _ensure_english_text(spec.subtitle, "Directions: Complete each problem carefully.")

    outer = int(min(w, h) * spec.margin_ratio)
    ox0, oy0, ox1, oy1 = outer, outer, w - outer, h - outer
    if spec.frame_style == "double":
        draw.rounded_rectangle([ox0, oy0, ox1, oy1], radius=24, outline=accent, width=5)
        inset = max(8, int(outer * 0.25))
        draw.rounded_rectangle([ox0 + inset, oy0 + inset, ox1 - inset, oy1 - inset], radius=18, outline=(165, 175, 190), width=2)
    elif spec.frame_style == "dashed":
        _draw_dashed_rect(draw, (ox0, oy0, ox1, oy1), fill=accent, width=4, dash=20, gap=14)
    else:
        draw.rounded_rectangle([ox0, oy0, ox1, oy1], radius=34, outline=accent, width=5)

    pad_x = outer + int(w * 0.028)
    top_y = outer + int(h * 0.016)
    banner_h = int(h * spec.header_ratio)
    draw.rounded_rectangle([pad_x, top_y, w - pad_x, top_y + banner_h], radius=16, fill=banner_bg, outline=accent, width=3)

    f_badge = _load_font(max(14, int(w * 0.013)), font_path)
    badge = f"{page_num}/{total_pages}"
    bw, bh = _text_size(draw, badge, f_badge)
    badge_x0 = w - pad_x - bw - 26
    badge_y0 = top_y + 10
    draw.rounded_rectangle([badge_x0, badge_y0, w - pad_x - 10, badge_y0 + bh + 10], radius=10, fill=accent)
    draw.text((badge_x0 + 8, badge_y0 + 4), badge, fill=(255, 255, 255), font=f_badge)

    heading = f"{title_en} — Answer Key" if is_answer_key else title_en
    center_max_w = max(140, (w - pad_x * 2) - (bw * 2) - 64)
    f_title = _fit_font(draw, heading, font_path, max_w=center_max_w, max_h=int(banner_h * 0.68), start_size=int(w * 0.036))
    tw, th = _text_size(draw, heading, f_title)
    tx = (w - tw) // 2
    ty = top_y + (banner_h - th) // 2 - 2
    draw.text((tx, ty), heading, fill=accent if is_answer_key else (15, 28, 48), font=f_title)

    body_size = max(18, int(w * 0.0185))
    f_body = _load_font(body_size, font_path)

    meta_y = top_y + banner_h + int(h * 0.016)
    _, meta_h = _text_size(draw, "Name: ______________   Score: _____", f_body)
    draw.text((pad_x, meta_y), "Name: ______________     Score: _____", fill=(30, 41, 59), font=f_body)

    dir_y = meta_y + meta_h + int(h * 0.014)
    f_dir = _fit_font(draw, subtitle_en, font_path, max_w=w - pad_x * 2, max_h=meta_h + 6, start_size=body_size, min_size=16)
    _, dir_h = _text_size(draw, subtitle_en, f_dir)
    draw.text((pad_x, dir_y), subtitle_en, fill=(30, 41, 59), font=f_dir)

    footer_y = oy1 - int(h * 0.030)
    grid_top = dir_y + dir_h + int(h * 0.022)
    grid_bottom = footer_y - int(h * 0.016)
    grid_w = w - pad_x * 2
    grid_h = max(240, grid_bottom - grid_top)

    gap_x = max(10, int(grid_w * spec.gap_ratio))
    gap_y = max(10, int(grid_h * spec.gap_ratio))
    cell_w = (grid_w - gap_x * (spec.cols - 1)) / spec.cols
    cell_h = (grid_h - gap_y * (spec.rows - 1)) / spec.rows

    f_qid = _load_font(max(15, int(w * 0.0135)), font_path)

    for idx, c in enumerate(cards):
        r, col = divmod(idx, spec.cols)
        x0 = int(pad_x + col * (cell_w + gap_x))
        y0 = int(grid_top + r * (cell_h + gap_y))
        x1 = int(x0 + cell_w)
        y1 = int(y0 + cell_h)
        cw_i, ch_i = max(60, x1 - x0), max(60, y1 - y0)

        if spec.card_style == "rounded":
            draw.rounded_rectangle([x0, y0, x1, y1], radius=14, outline=(75, 88, 106), width=2, fill=(255, 255, 255))
        elif spec.card_style == "dashed":
            _draw_dashed_rect(draw, (x0, y0, x1, y1), fill=(95, 108, 126), width=2, dash=9, gap=6)
        else:
            draw.rectangle([x0, y0, x1, y1], outline=(105, 118, 136), width=2, fill=(255, 255, 255))

        draw.text((x0 + 10, y0 + 7), f"{c.qid}.", fill=accent, font=f_qid)

        if c.kind == "counting_1_10":
            n_dots = max(1, min(10, int(c.dots_count)))
            dot_cols = 5
            rad = max(10, min(int(cw_i * 0.065), int(ch_i * 0.14)))
            spacing_x = rad * 2.7
            spacing_y = rad * 2.7
            start_x = x0 + (cw_i - (dot_cols - 1) * spacing_x) / 2
            start_y = y0 + ch_i * 0.32
            for k in range(n_dots):
                rr, cc = divmod(k, dot_cols)
                cx_d = start_x + cc * spacing_x
                cy_d = start_y + rr * spacing_y
                draw.ellipse([cx_d - rad, cy_d - rad, cx_d + rad, cy_d + rad], fill=accent)
            f_ans = _fit_font(draw, "Answer: 10", font_path, max_w=cw_i - 24, max_h=int(ch_i * 0.22), start_size=int(ch_i * 0.16), min_size=14)
            lbl = f"Answer: {c.answer}" if is_answer_key else "Answer: _____"
            draw.text((x0 + 16, y1 - int(ch_i * 0.24)), lbl, fill=(185, 28, 28) if is_answer_key else (25, 32, 44), font=f_ans)
        elif c.kind == "ten_frame_tf":
            tf_w = min(int(cw_i * 0.84), int(ch_i * 0.46) * 2)
            tf_h = min(int(ch_i * 0.42), int(cw_i * 0.36))
            tx0 = x0 + (cw_i - tf_w) // 2
            ty0 = y0 + int(ch_i * 0.22)
            gcw, gch = tf_w / 5.0, tf_h / 2.0
            for k in range(10):
                rr, cc = divmod(k, 5)
                cx0, cy0 = tx0 + cc * gcw, ty0 + rr * gch
                draw.rectangle([cx0, cy0, cx0 + gcw, cy0 + gch], outline=(45, 55, 70), width=2)
                if k < c.dots_count:
                    rad = min(gcw, gch) * 0.30
                    draw.ellipse([cx0 + gcw / 2 - rad, cy0 + gch / 2 - rad, cx0 + gcw / 2 + rad, cy0 + gch / 2 + rad], fill=accent)
            f_lbl = _fit_font(draw, "Shown: 10 | [ ] True  [ ] False", font_path, max_w=cw_i - 20, max_h=int(ch_i * 0.18), start_size=int(ch_i * 0.12), min_size=12)
            lbl = f"{c.detected_text} | Ans: {c.answer}" if is_answer_key else f"{c.detected_text} | [ ] True  [ ] False"
            draw.text((x0 + 12, y1 - int(ch_i * 0.21)), lbl, fill=(185, 30, 30) if is_answer_key else (35, 45, 60), font=f_lbl)
        elif c.kind == "clock_read" and ":" in c.detected_text:
            hr_s, mn_s = c.detected_text.split(":", 1)
            rad = min(cw_i * 0.34, ch_i * 0.34)
            cx = x0 + cw_i * 0.5
            cy = y0 + ch_i * 0.44
            _draw_clock_face(draw, cx, cy, rad, int(hr_s), int(mn_s), accent, font_path)
            f_lbl = _fit_font(draw, "Time: 12:00", font_path, max_w=cw_i - 20, max_h=int(ch_i * 0.18), start_size=int(ch_i * 0.13), min_size=12)
            lbl = f"Time: {c.answer}" if is_answer_key else "Time: _____"
            tw_c, _ = _text_size(draw, lbl, f_lbl)
            draw.text((x0 + (cw_i - tw_c) // 2, y1 - int(ch_i * 0.20)), lbl, fill=(185, 28, 28) if is_answer_key else (25, 32, 44), font=f_lbl)
        elif c.kind == "compare_num" and "|" in c.detected_text:
            l_val, r_val = c.detected_text.split("|", 1)
            f_cmp = _fit_font(draw, "99   [   ]   99", font_path, max_w=cw_i - 24, max_h=int(ch_i * 0.42), start_size=int(ch_i * 0.28), min_size=16)
            mid_txt = f" {c.answer} " if is_answer_key else "   "
            full_txt = f"{l_val} [{mid_txt}] {r_val}"
            tw_c, th_c = _text_size(draw, full_txt, f_cmp)
            draw.text((x0 + (cw_i - tw_c) // 2, y0 + (ch_i - th_c) // 2), full_txt, fill=(185, 28, 28) if is_answer_key else (20, 26, 38), font=f_cmp)
        elif c.kind == "div_basic":
            f_eq = _fit_font(draw, f"{c.detected_text}____", font_path, max_w=cw_i - 24, max_h=int(ch_i * 0.36), start_size=int(ch_i * 0.24), min_size=16)
            disp = f"{c.detected_text}{c.answer}" if is_answer_key else f"{c.detected_text}____"
            tw_c, th_c = _text_size(draw, disp, f_eq)
            draw.text((x0 + (cw_i - tw_c) // 2, y0 + (ch_i - th_c) // 2), disp, fill=(185, 28, 28) if is_answer_key else (20, 26, 38), font=f_eq)
        elif "|" in c.detected_text:
            a_str, op, b_str = c.detected_text.split("|", 2)
            inner_h = ch_i - 26
            f_num = _fit_font(draw, "888", font_path, max_w=int(cw_i * 0.52), max_h=int(inner_h * 0.27), start_size=int(ch_i * 0.22), min_size=16)
            f_op = _load_font(max(18, int(inner_h * 0.21)), font_path)
            f_ans = _fit_font(draw, c.answer or "8888", font_path, max_w=int(cw_i * 0.62), max_h=int(inner_h * 0.23), start_size=int(ch_i * 0.19), min_size=14)

            right_x = x1 - int(cw_i * 0.14)
            y_top = y0 + int(ch_i * 0.13)
            y_bot = y0 + int(ch_i * 0.40)
            y_line = y0 + int(ch_i * 0.69)

            _draw_right_aligned(draw, a_str, right_x, y_top, f_num, (20, 26, 38))
            draw.text((x0 + int(cw_i * 0.16), y_bot + 2), op, fill=accent, font=f_op)
            _draw_right_aligned(draw, b_str, right_x, y_bot, f_num, (20, 26, 38))
            draw.line([(x0 + int(cw_i * 0.14), y_line), (x1 - int(cw_i * 0.10), y_line)], fill=(25, 32, 44), width=3)
            if is_answer_key and c.answer:
                _draw_right_aligned(draw, c.answer, right_x, y_line + 5, f_ans, (185, 28, 28))

    brand_txt = _ensure_english_text(store_brand, "Happy Paws Learning")
    draw.text((pad_x, footer_y), brand_txt, fill=(105, 115, 130), font=f_qid)
    return img


def render_clone_studio_page() -> None:
    st.subheader("AI Worksheet Studio (AI Plans • Code Draws)")
    st.caption("สั่งเป็นภาษาไทยได้เลย — AI วางโครงรอบต่อรอบ โค้ดวาดเอง ล็อกเรื่องเดียวทั้งหน้า และข้อความบนใบงาน/เฉลยเป็นภาษาอังกฤษเสมอ")

    col_ctrl, col_main = st.columns([1, 2.2], gap="large")

    with col_ctrl:
        template_key = st.selectbox("ตัวอย่างคำสั่งด่วน", ["กำหนดเอง"] + list(_PROMPT_TEMPLATES.keys()))
        default_prompt = _PROMPT_TEMPLATES.get(template_key, "")
        prompt_th = st.text_area(
            "อธิบายเรื่องที่อยากได้ (ภาษาไทย)",
            value=default_prompt if template_key != "กำหนดเอง" else st.session_state.get("ai_studio_prompt", _PROMPT_TEMPLATES["คูณ ป.2 (2 หลัก × 1 หลัก)"]),
            height=115,
        )
        ref_upload = st.file_uploader("ภาพอ้างอิงสไตล์ (ไม่บังคับ)", type=["png", "jpg", "jpeg"])

        model_name = st.selectbox("Gemini Model", MODEL_CANDIDATES, index=0)
        api_key_input = st.text_input("GEMINI_API_KEY (ถ้าไม่ตั้งใน Secrets)", type="password")

        dpi_choice = st.selectbox("ความละเอียดเรนเดอร์", ["200 DPI", "300 DPI"], index=0)
        page_size = (2550, 3300) if "300 DPI" in dpi_choice else (1700, 2200)

        num_pages = st.slider("จำนวนหน้า (สูงสุด 100)", min_value=1, max_value=100, value=10)
        seed = st.number_input("Seed สุ่มโจทย์", min_value=1, max_value=999999, value=42)
        gen_design = st.button("1. ให้ AI วางโครง & สร้างต้นฉบับ", type="primary", use_container_width=True)

    if "ai_design_spec" not in st.session_state:
        st.session_state["ai_design_spec"] = _infer_local_spec(prompt_th)
        st.session_state["ai_design_status"] = "Ready"

    if gen_design:
        ref_bytes = ref_upload.getvalue() if ref_upload is not None else None
        with st.spinner("AI planning layout & drawing English worksheet..."):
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

    spec: WorksheetDesignSpec = _align_spec_to_prompt(st.session_state["ai_design_spec"], prompt_th)
    st.caption(f"สถานะ: {st.session_state.get('ai_design_status', '')} | Topic: `{spec.math_mode}` | Grid: `{spec.cols}×{spec.rows}`")

    with col_main:
        p1_cards = _build_page_cards(spec, seed=int(seed), page_num=1)
        preview_img = _render_blueprint_page(
            spec=spec,
            cards=p1_cards,
            page_num=1,
            total_pages=int(num_pages),
            is_answer_key=False,
            page_size=page_size,
        )
        st.image(preview_img, caption="Master Page 1 Preview", use_container_width=True)

        col_b, col_d = st.columns([1.4, 1.0])
        with col_b:
            if st.button("2. สร้างแพ็ก ZIP (ใบงาน + เฉลย)", type="primary", use_container_width=True):
                with st.spinner("Generating worksheets & answer keys..."):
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
