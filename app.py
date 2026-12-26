"""
app.py
Happy Paws Learning — Worksheet Factory (Full Production Version)
(Single-Page Lock + Zero Overlap + In-Box Answer Keys + Fonts + Cached Preview + Full TPT ZIP
 + Topic-Scoped Kid-Sized Same-Group Custom Visuals + Topic Pacing & Sub-format Planner
 + Clock Draw Hands Mode & 5-Minute Intervals + Compact 1-Screen Control Panel
 + Plug-in AI Worksheet Studio)
"""
import base64
from functools import lru_cache
import io
import json
import math
import os
import random
import re
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from PIL import Image, ImageDraw, ImageFont
import streamlit as st
from weasyprint import HTML

from clone_studio_page import render_clone_studio_page
from curriculum_us_v6 import (
    BORDER_STYLES,
    FONT_OPTIONS,
    allowed_subformats,
    get_grade_spec,
    get_grade_topics,
)
from engine_v6 import generate_pages_v6
from fonts_setup import build_font_face_css
from models import LayoutConfig, MetaConfig, ProblemItem, ThemeConfig, WorksheetContext
from pack_exporter import build_tpt_pack_zip
from qa_verifier import verify_v6_pages

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


VISUAL_TOPIC_KEYWORDS = (
    "count",
    "ten frame",
    "compare",
    "greater",
    "less",
    "add",
    "addition",
    "picture",
)


def _topic_uses_visuals(topic: str) -> bool:
    t = (topic or "").strip().lower()
    return any(k in t for k in VISUAL_TOPIC_KEYWORDS)


def _uploaded_images_to_uris(uploaded_files: Any, max_side: int = 512) -> List[str]:
    if not uploaded_files:
        return []
    uris: List[str] = []
    for f in uploaded_files:
        raw = f.getvalue()
        if not raw:
            continue
        try:
            img = Image.open(io.BytesIO(raw)).convert("RGBA")
            w, h = img.size
            if max(w, h) > max_side:
                scale = max_side / float(max(w, h))
                img = img.resize(
                    (max(1, int(w * scale)), max(1, int(h * scale))),
                    Image.Resampling.LANCZOS,
                )
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            uris.append(f"data:image/png;base64,{b64}")
        except Exception:
            ext = (f.name.rsplit(".", 1)[-1] if "." in f.name else "png").lower()
            mime = (
                "image/jpeg"
                if ext in ("jpg", "jpeg")
                else ("image/webp" if ext == "webp" else "image/png")
            )
            b64 = base64.b64encode(raw).decode("ascii")
            uris.append(f"data:{mime};base64,{b64}")
    return uris


def _custom_picture_group_html(
    uris: List[str],
    count: int,
    cols: int = 5,
    size: int = 44,
    ink_saver_bw: bool = False,
    seed_offset: int = 0,
) -> str:
    n = max(0, min(int(count), 12))
    if not uris or n == 0:
        return ""

    # 1 กลุ่ม = ภาพชนิดเดียวกันเสมอ ไม่ปนหลายชนิดในกลุ่มเดียว
    uri = uris[seed_offset % len(uris)]

    if n >= 10:
        eff_cols, eff_size = max(cols, 5), min(size, 34)
    elif n >= 7:
        eff_cols, eff_size = max(cols, 4), min(size, 38)
    else:
        eff_cols, eff_size = min(cols, max(1, n)), size

    bw_filter = "filter:grayscale(100%) contrast(135%);" if ink_saver_bw else ""
    cells: List[str] = [
        f"<td style='padding:2px 3px;text-align:center;'>"
        f"<img src='{uri}' width='{eff_size}' height='{eff_size}' "
        f"style='display:block;margin:0 auto;width:{eff_size}px;height:{eff_size}px;object-fit:contain;{bw_filter}' alt='custom'/>"
        f"</td>"
        for _ in range(n)
    ]
    rows = [
        "<tr>" + "".join(cells[i : i + eff_cols]) + "</tr>"
        for i in range(0, len(cells), eff_cols)
    ]
    return f"<table style='margin:0 auto;border-collapse:collapse;'>{''.join(rows)}</table>"


def _allocate_topic_pages(
    ordered_topics: List[str],
    total_pages: int,
    custom_counts: Optional[Dict[str, int]] = None,
    pacing_mode: str = "Auto Split (Equal)",
) -> List[Tuple[str, int]]:
    if not ordered_topics:
        return []
    total = max(1, int(total_pages))

    if pacing_mode == "Custom Pages per Topic" and custom_counts:
        raw = [(t, max(0, int(custom_counts.get(t, 0)))) for t in ordered_topics]
        sum_raw = sum(c for _, c in raw)
        if sum_raw > 0:
            scaled = [int(math.floor(c * total / sum_raw)) for _, c in raw]
            rem = total - sum(scaled)
            order_idx = sorted(
                range(len(raw)),
                key=lambda i: (raw[i][1] * total / sum_raw) - scaled[i],
                reverse=True,
            )
            for i in range(rem):
                scaled[order_idx[i % len(scaled)]] += 1
            return [
                (ordered_topics[i], scaled[i])
                for i in range(len(ordered_topics))
                if scaled[i] > 0
            ]

    n = len(ordered_topics)
    base = total // n
    rem = total % n
    alloc: List[Tuple[str, int]] = []
    for i, t in enumerate(ordered_topics):
        cnt = base + (1 if i < rem else 0)
        if cnt > 0:
            alloc.append((t, cnt))
    return alloc


def _generate_planned_pages(
    grade: str,
    topic_plan: List[Tuple[str, int]],
    subformats: List[str],
    seed: int,
) -> List[Dict[str, Any]]:
    combined: List[Dict[str, Any]] = []
    for idx, (topic, count) in enumerate(topic_plan):
        if count <= 0:
            continue
        topic_sfs = [sf for sf in subformats if sf in allowed_subformats(topic)] or allowed_subformats(topic)
        chunk = generate_pages_v6(
            grade, [topic], topic_sfs, int(count), int(seed) + idx * 97
        )
        combined.extend(chunk)

    for p_idx, page in enumerate(combined, start=1):
        page["page_num"] = p_idx
    return combined


def _spec_value(spec: Any, key: str, default: Any) -> Any:
    if isinstance(spec, dict):
        return spec.get(key, default)
    return getattr(spec, key, default)


def _eval_expr_text(expr: str) -> Optional[int]:
    clean = str(expr).replace("−", "-").strip()
    m = re.fullmatch(r"\s*(-?\d+)\s*([+\-])\s*(-?\d+)\s*", clean)
    if not m:
        return None
    a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
    return a + b if op == "+" else a - b


def _resolved_answer(item: Dict[str, Any]) -> str:
    kind = str(item.get("kind", ""))
    if kind == "cmp":
        left_raw = str(item.get("left", "")).strip()
        right_raw = str(item.get("right", "")).strip()
        lv = _eval_expr_text(left_raw)
        if lv is None and left_raw.lstrip("-").isdigit():
            lv = int(left_raw)
        rv = _eval_expr_text(right_raw)
        if rv is None and right_raw.lstrip("-").isdigit():
            rv = int(right_raw)
        if lv is not None and rv is not None:
            return ">" if lv > rv else ("<" if lv < rv else "=")
    return str(item.get("answer", "")).strip()


def _box_html(
    color: str,
    w: str = "56px",
    h: str = "28px",
    ans_text: str = "",
    ans_color: str = "#b91c1c",
) -> str:
    if ans_text:
        return (
            f"<span style='display:inline-flex;align-items:center;justify-content:center;"
            f"min-width:{w};height:{h};padding:0 5px;border:2px solid {ans_color};"
            f"border-radius:5px;vertical-align:middle;background:#fff5f5;color:{ans_color};"
            f"font-weight:800;font-size:12.5pt;line-height:1;'>{ans_text}</span>"
        )
    return (
        f"<span style='display:inline-block;width:{w};height:{h};"
        f"border:1.8px solid {color};border-radius:5px;vertical-align:middle;background:#ffffff;'></span>"
    )


def _split_title_two_lines(topic: str, max_chars_per_line: int = 28) -> List[str]:
    clean = re.sub(r"\s+", " ", topic.strip())
    if len(clean) <= max_chars_per_line:
        return [clean]

    raw_tokens = clean.split(" ")
    tokens: List[str] = []
    for tok in raw_tokens:
        if tokens and re.fullmatch(r"\([^)]*\)", tok):
            tokens[-1] = f"{tokens[-1]} {tok}"
        elif tokens and tokens[-1].endswith("/"):
            tokens[-1] = f"{tokens[-1]}{tok}"
        else:
            tokens.append(tok)

    lines: List[str] = []
    current = ""
    for idx, tok in enumerate(tokens):
        candidate = tok if not current else f"{current} {tok}"
        if len(candidate) <= max_chars_per_line or not current:
            current = candidate
        else:
            lines.append(current)
            current = " ".join(tokens[idx:]).strip()
            break

    if current:
        lines.append(current)
    return lines[:2]


def _format_title_html(topic: str, grade: str) -> Tuple[str, int]:
    lines = _split_title_two_lines(
        topic, max_chars_per_line=28 if grade == "K" else 32
    )
    longest = max(len(x) for x in lines)
    base_pt = 20 if grade == "K" else 18
    if len(lines) == 2:
        pt = min(base_pt, 16 if longest <= 28 else 14)
    else:
        pt = base_pt if longest <= 24 else min(base_pt, 17)
    return "<br>".join(lines), pt


@lru_cache(maxsize=64)
def _load_clock_font(size: int) -> ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "arialbd.ttf",
    ):
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


@lru_cache(maxsize=1024)
def _clock_png_data_uri(
    hour: int, minute: int, ink_hex: str, draw_hands: bool = True
) -> str:
    h_norm = int(hour) % 12
    h_disp = 12 if h_norm == 0 else h_norm
    m_norm = int(minute) % 60

    dim = 360
    cx, cy, r = dim / 2.0, dim / 2.0, 162.0
    img = Image.new("RGBA", (dim, dim), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)

    hx = ink_hex.lstrip("#")
    rgb = (
        tuple(int(hx[i : i + 2], 16) for i in (0, 2, 4))
        if len(hx) == 6
        else (0, 0, 0)
    )
    stroke = (*rgb, 255)

    draw.ellipse(
        (cx - r, cy - r, cx + r, cy + r),
        fill=(255, 255, 255, 255),
        outline=stroke,
        width=8,
    )
    for m in range(60):
        ang = math.radians(m * 6 - 90)
        r_out = r - 4
        r_in = r - (26 if m % 5 == 0 else 13)
        w_tick = 6 if m % 5 == 0 else 3
        draw.line(
            (
                cx + r_in * math.cos(ang),
                cy + r_in * math.sin(ang),
                cx + r_out * math.cos(ang),
                cy + r_out * math.sin(ang),
            ),
            fill=stroke,
            width=w_tick,
        )

    font = _load_clock_font(30)
    for num in range(1, 13):
        ang = math.radians(num * 30 - 90)
        tx = cx + (r - 46) * math.cos(ang)
        ty = cy + (r - 46) * math.sin(ang)
        label = str(num)
        bbox = draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((tx - tw / 2.0, ty - th / 2.0 - 2), label, fill=stroke, font=font)

    if draw_hands:
        h_ang = math.radians(h_disp * 30 + m_norm * 0.5 - 90)
        draw.line(
            (cx, cy, cx + 62 * math.cos(h_ang), cy + 62 * math.sin(h_ang)),
            fill=stroke,
            width=13,
        )

        m_ang = math.radians(m_norm * 6 - 90)
        draw.line(
            (cx, cy, cx + 92 * math.cos(m_ang), cy + 92 * math.sin(m_ang)),
            fill=stroke,
            width=7,
        )

    draw.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=stroke)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _clock_img_html(
    hour: int,
    minute: int,
    color: str = "#000000",
    size: int = 122,
    draw_hands: bool = True,
) -> str:
    uri = _clock_png_data_uri(
        hour,
        minute,
        color if color.startswith("#") else "#000000",
        draw_hands=draw_hands,
    )
    return (
        f"<img src='{uri}' width='{size}' height='{size}' "
        f"style='display:block;margin:0 auto;width:{size}px;height:{size}px;max-width:{size}px;object-fit:contain;' alt='clock'/>"
    )


def _single_icon_svg(icon: str, color: str, size: int = 36) -> str:
    k = (icon or "apple").lower()
    if k == "circle":
        return f"<svg width='{size}' height='{size}' viewBox='0 0 40 40'><circle cx='20' cy='20' r='14' fill='#ffffff' stroke='{color}' stroke-width='2.4'/></svg>"
    if k == "triangle":
        return f"<svg width='{size}' height='{size}' viewBox='0 0 40 40'><polygon points='20,6 35,34 5,34' fill='#ffffff' stroke='{color}' stroke-width='2.4'/></svg>"
    if k == "square":
        return f"<svg width='{size}' height='{size}' viewBox='0 0 40 40'><rect x='7' y='7' width='26' height='26' fill='#ffffff' stroke='{color}' stroke-width='2.4'/></svg>"
    if k == "star":
        return (
            f"<svg width='{size}' height='{size}' viewBox='0 0 40 40'>"
            f"<polygon points='20,4 24.8,14.2 36,15.6 27.8,23.4 30,34.5 20,29 10,34.5 12.2,23.4 4,15.6 15.2,14.2' "
            f"fill='#ffffff' stroke='{color}' stroke-width='2.2'/></svg>"
        )
    if k == "heart":
        return (
            f"<svg width='{size}' height='{size}' viewBox='0 0 40 40'>"
            f"<path d='M20 34 C8 25 4 17 9 11 C13 7 18 9 20 13 C22 9 27 7 31 11 C36 17 32 25 20 34 Z' "
            f"fill='#ffffff' stroke='{color}' stroke-width='2.2'/></svg>"
        )
    if k == "orange":
        return (
            f"<svg width='{size}' height='{size}' viewBox='0 0 40 40'>"
            f"<circle cx='20' cy='22' r='13' fill='#ffffff' stroke='{color}' stroke-width='2.4'/>"
            f"<path d='M20 9 Q24 4 28 7' fill='none' stroke='{color}' stroke-width='2.2'/></svg>"
        )
    return (
        f"<svg width='{size}' height='{size}' viewBox='0 0 40 40'>"
        f"<path d='M20 13 C13 11 7 16 8 24 C9 31 14 35 18 35 C19.3 35 19.7 34.3 20 34.3 "
        f"C20.3 34.3 20.7 35 22 35 C26 35 31 31 32 24 C33 16 27 11 20 13 Z' fill='#ffffff' stroke='{color}' stroke-width='2.2'/>"
        f"<line x1='20' y1='13' x2='21' y2='6' stroke='{color}' stroke-width='2.4'/></svg>"
    )


def _picture_group_html(
    icon: str, count: int, color: str, cols: int = 5, size: int = 42
) -> str:
    n = max(0, min(int(count), 12))
    if n >= 10:
        eff_cols, eff_size = max(cols, 5), min(size, 32)
    elif n >= 7:
        eff_cols, eff_size = max(cols, 4), min(size, 36)
    else:
        eff_cols, eff_size = min(cols, max(1, n)), size

    cells = [
        f"<td style='padding:2px 3px;text-align:center;'>{_single_icon_svg(icon, color, eff_size)}</td>"
        for _ in range(n)
    ]
    rows = [
        "<tr>" + "".join(cells[i : i + eff_cols]) + "</tr>"
        for i in range(0, len(cells), eff_cols)
    ]
    return f"<table style='margin:0 auto;border-collapse:collapse;'>{''.join(rows)}</table>"


def _ten_frame_svg(count: int, color: str, w: int = 195, h: int = 72) -> str:
    cw, ch = w / 5.0, h / 2.0
    parts = [
        f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' style='display:block;margin:2px auto;'>",
        f"<rect x='1' y='1' width='{w-2}' height='{h-2}' fill='#ffffff' stroke='{color}' stroke-width='1.8'/>",
    ]
    for c in range(1, 5):
        parts.append(
            f"<line x1='{c*cw:.1f}' y1='0' x2='{c*cw:.1f}' y2='{h}' stroke='{color}' stroke-width='1.3'/>"
        )
    parts.append(
        f"<line x1='0' y1='{ch:.1f}' x2='{w}' y2='{ch:.1f}' stroke='{color}' stroke-width='1.3'/>"
    )
    r_dot = min(cw, ch) * 0.28
    for idx in range(min(count, 10)):
        parts.append(
            f"<circle cx='{(idx%5+0.5)*cw:.1f}' cy='{(idx//5+0.5)*ch:.1f}' r='{r_dot:.1f}' fill='{color}'/>"
        )
    parts.append("</svg>")
    return "".join(parts)


def _fraction_svg(den: int, shaded: int, color: str) -> str:
    w, h = 210, 34
    cw = w / max(1, den)
    parts = [
        f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' style='display:block;margin:4px auto;'>"
    ]
    for i in range(den):
        fill = color if i < shaded else "#ffffff"
        parts.append(
            f"<rect x='{i*cw:.1f}' y='1' width='{cw:.1f}' height='{h-2}' fill='{fill}' stroke='{color}' stroke-width='1.6'/>"
        )
    parts.append("</svg>")
    return "".join(parts)


def _number_line_svg(
    max_nl: int, color: str, start_v: int = 0, end_v: Optional[int] = None
) -> str:
    w, h = 290, 56
    left_x, right_x = 14, w - 14
    span = right_x - left_x
    base_y = 36
    parts = [
        f"<svg width='100%' height='{h}' viewBox='0 0 {w} {h}' style='display:block;margin-top:4px;'>",
        f"<line x1='{left_x}' y1='{base_y}' x2='{right_x}' y2='{base_y}' stroke='{color}' stroke-width='2'/>",
    ]
    for k in range(max_nl + 1):
        x = left_x + (k * span / max(1, max_nl))
        parts.append(
            f"<line x1='{x:.1f}' y1='{base_y-5}' x2='{x:.1f}' y2='{base_y+5}' stroke='{color}' stroke-width='1.3'/>"
        )
        if max_nl <= 10 or k % 2 == 0:
            parts.append(
                f"<text x='{x:.1f}' y='{base_y+16}' text-anchor='middle' font-size='9' font-weight='700' fill='{color}'>{k}</text>"
            )
    if (
        end_v is not None
        and 0 <= start_v <= max_nl
        and 0 <= end_v <= max_nl
        and start_v != end_v
    ):
        x1 = left_x + (start_v * span / max(1, max_nl))
        x2 = left_x + (end_v * span / max(1, max_nl))
        mid_x = (x1 + x2) / 2.0
        arc_h = max(14.0, min(28.0, abs(x2 - x1) * 0.35 + 10.0))
        ctrl_y = base_y - arc_h
        parts.append(
            f"<circle cx='{x1:.1f}' cy='{base_y}' r='3.2' fill='{color}'/>"
        )
        parts.append(
            f"<path d='M {x1:.1f} {base_y-2} Q {mid_x:.1f} {ctrl_y:.1f} {x2:.1f} {base_y-2}' fill='none' stroke='{color}' stroke-width='1.8' stroke-dasharray='4,2'/>"
        )
        dir_sign = 1.0 if x2 > x1 else -1.0
        parts.append(
            f"<polygon points='{x2:.1f},{base_y-1} {x2-5*dir_sign:.1f},{base_y-8} {x2-1*dir_sign:.1f},{base_y-10}' fill='{color}'/>"
        )
    parts.append("</svg>")
    return "".join(parts)


def _opts_html(
    options: List[Dict[str, str]],
    ans_val: str = "",
    ans_color: str = "#b91c1c",
) -> str:
    ans_clean = ans_val.strip()
    ans_time_only = ans_clean.replace(" AM", "").replace(" PM", "").strip()
    parts: List[str] = []
    for o in options:
        letter = str(o.get("letter", "")).strip()
        val = str(o.get("val", "")).strip()
        is_hit = bool(ans_clean) and (
            letter.upper() == ans_clean.upper()
            or val == ans_clean
            or val == ans_time_only
        )
        style = (
            f"border:2.2px solid {ans_color};border-radius:999px;background:#fff5f5;color:{ans_color};font-weight:800;"
            if is_hit
            else ""
        )
        parts.append(
            f"<span class='opt-box' style='{style}'><strong>{letter})</strong> {val}</span>"
        )
    return "<div class='bottom-row'>" + "".join(parts) + "</div>"


def _icon_opts_html(
    options: List[Dict[str, str]],
    ans_icon: str = "",
    color: str = "#000000",
    ans_color: str = "#b91c1c",
) -> str:
    ans_clean = (ans_icon or "").strip().lower()
    parts: List[str] = []
    for o in options:
        letter = str(o.get("letter", "")).strip()
        icon = str(o.get("icon", "")).strip().lower()
        is_hit = bool(ans_clean) and icon == ans_clean
        style = (
            f"border:2.2px solid {ans_color};border-radius:999px;background:#fff5f5;color:{ans_color};font-weight:800;"
            if is_hit
            else ""
        )
        svg = _single_icon_svg(icon, ans_color if is_hit else color, 24)
        parts.append(
            f"<span class='opt-box' style='{style}display:inline-flex;align-items:center;gap:4px;'>"
            f"<strong>{letter})</strong> {svg}</span>"
        )
    return "<div class='bottom-row'>" + "".join(parts) + "</div>"


def _tf_html(ans_val: str = "", ans_color: str = "#b91c1c") -> str:
    norm = ans_val.strip().lower()
    t_mark = "✓" if norm == "true" else " "
    f_mark = "✓" if norm == "false" else " "
    t_style = (
        f"border:2.2px solid {ans_color};background:#fff5f5;color:{ans_color};font-weight:800;"
        if norm == "true"
        else ""
    )
    f_style = (
        f"border:2.2px solid {ans_color};background:#fff5f5;color:{ans_color};font-weight:800;"
        if norm == "false"
        else ""
    )
    return (
        "<div class='bottom-row'>"
        f"<span class='tf-box' style='{t_style}'>[{t_mark}] True</span>"
        f"<span class='tf-box' style='{f_style}'>[{f_mark}] False</span>"
        "</div>"
    )


def _short_directions(topic: str, kinds_in_page: List[str]) -> str:
    t = topic.lower()
    uniq = set(kinds_in_page)
    if "clock_draw" in uniq:
        return "Directions: Draw the hour and minute hands to show each time."
    if "time" in t or "clock" in t:
        if len(uniq) > 1:
            return "Directions: Read each clock and complete each problem."
        sample = next(iter(uniq), "")
        if "mcq" in sample:
            return "Directions: Read each clock and circle A, B, or C."
        if "tf" in sample:
            return "Directions: Check True or False for each clock."
        return "Directions: Read each clock and write the time."
    if "picture_compare" in uniq:
        return "Directions: Count each group and write >, <, or = in the box."
    if any(k.startswith("picture_count") for k in uniq):
        return "Directions: Count the pictures and complete each problem."
    if "picture_math" in uniq:
        return "Directions: Count the pictures, solve, and write the answer."
    if "compare" in t or "cmp" in uniq:
        return "Directions: Compare and write >, <, or = in the box."
    if "ten frame" in t or "count" in t:
        return "Directions: Count the dots in each ten frame."
    if "fraction" in t:
        return "Directions: Write the shaded fraction in the box."
    if "shape" in t:
        return "Directions: Identify each shape or count its sides."
    if "pattern" in t:
        if uniq == {"pattern_tf"}:
            return "Directions: Look at the pattern and check True or False."
        return "Directions: Circle the picture that comes next in each pattern."
    return "Directions: Solve each problem and write your answer."


def _attach_periods_and_answers(
    pages: List[Dict[str, Any]],
    grade: str,
    seed: int,
    clock_mode: str = "Auto by Topic / Stage",
    clock_draw_hands: bool = False,
) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    n_pages = len(pages)
    for idx, p in enumerate(pages):
        topic = str(p.get("topic", ""))
        is_time_g1 = grade == "1" and ("time" in topic.lower() or "clock" in topic.lower())
        is_five_min_topic = ("5" in topic.lower() or "five" in topic.lower()) or (
            clock_mode == "5-Minute Intervals"
        )

        stage = None
        if clock_mode == "Hour (:00)":
            stage = "hour"
        elif clock_mode == "Half Hour (:30)":
            stage = "half"
        elif clock_mode == "5-Minute Intervals":
            stage = "five"
        elif is_time_g1 and n_pages >= 6:
            if idx < n_pages // 3:
                stage = "hour"
            elif idx < (2 * n_pages) // 3:
                stage = "half"
            else:
                stage = "mixed"
            label = {
                "hour": "Hour Review",
                "half": "Half Hour Review",
                "mixed": "Mixed Review",
            }[stage]
            if label not in topic:
                p["topic"] = f"{topic} ({label})"

        for pr in p["problems"]:
            kind = str(pr.get("kind", ""))
            if "clock_hour" in pr:
                if clock_draw_hands:
                    pr["kind"] = "clock_draw"
                    kind = "clock_draw"

                h_val = int(pr["clock_hour"]) % 12
                h_disp = 12 if h_val == 0 else h_val
                m_val = int(pr.get("clock_minute", 0)) % 60
                if stage == "hour":
                    m_val = 0
                elif stage == "half":
                    m_val = 30
                elif stage == "five" or is_five_min_topic:
                    m_val = rng.choice(list(range(0, 60, 5)))
                elif m_val not in (0, 30):
                    m_val = 0 if m_val < 15 or m_val >= 45 else 30

                pr["clock_hour"] = h_disp
                pr["clock_minute"] = m_val
                period = pr.get("period") or rng.choice(["AM", "PM"])
                pr["period"] = period
                clean_time = f"{h_disp}:{m_val:02d}"

                if kind == "clock_mcq":
                    correct = clean_time
                    pool: List[str] = []
                    if stage == "hour":
                        for dh in (-1, 1, 2, -2):
                            hh = ((h_disp - 1 + dh) % 12) + 1
                            pool.append(f"{hh}:00")
                    elif stage == "half":
                        for dh in (-1, 1, 2, -2):
                            hh = ((h_disp - 1 + dh) % 12) + 1
                            pool.append(f"{hh}:30")
                    elif stage == "five" or is_five_min_topic:
                        for dm in (-10, -5, 5, 10, 15):
                            mm = (m_val + dm) % 60
                            pool.append(f"{h_disp}:{mm:02d}")
                    else:
                        alt_m = 30 if m_val == 0 else 0
                        alt_h = 12 if h_disp == 1 else h_disp - 1
                        pool = [
                            f"{alt_h}:{m_val:02d}",
                            f"{h_disp}:{alt_m:02d}",
                            f"{((h_disp % 12) + 1)}:{m_val:02d}",
                        ]

                    distractors = [x for x in dict.fromkeys(pool) if x != correct][:2]
                    choices = [correct] + distractors
                    rng.shuffle(choices)
                    pr["options"] = [
                        {"letter": let, "val": val}
                        for let, val in zip(["A", "B", "C"], choices)
                    ]
                    pr["answer"] = correct
                elif kind == "clock_tf":
                    is_true = bool(pr.get("is_true", rng.choice([True, False])))
                    pr["is_true"] = is_true
                    if is_true:
                        pr["shown_time"] = clean_time
                        pr["answer"] = "True"
                    else:
                        alt_h = 12 if h_disp == 1 else h_disp - 1
                        pr["shown_time"] = f"{alt_h}:{m_val:02d}"
                        pr["answer"] = "False"
                else:
                    pr["answer"] = f"{clean_time} {period}"
            elif kind == "picture_compare":
                lc = int(pr.get("left_count", 0))
                rc = int(pr.get("right_count", 0))
                pr["answer"] = ">" if lc > rc else ("<" if lc < rc else "=")
            elif kind == "picture_math":
                lc = int(pr.get("left_count", 0))
                rc = int(pr.get("right_count", 0))
                op = pr.get("op", "+")
                pr["answer"] = str(lc + rc if op == "+" else lc - rc)
            elif kind == "picture_count_tf":
                cnt = int(pr.get("count", 0))
                is_true = bool(pr.get("is_true", cnt == int(pr.get("shown", cnt))))
                pr["is_true"] = is_true
                pr["answer"] = "True" if is_true else "False"
            elif kind.startswith("picture_count"):
                pr["answer"] = str(pr.get("count", 0))
    return pages


def _parse_nl_jump(item: Dict[str, Any]) -> Tuple[int, Optional[int]]:
    expr = str(item.get("expr", ""))
    ans_raw = str(item.get("answer", "")).strip()
    end_v = int(ans_raw) if ans_raw.isdigit() else None
    parts = expr.replace("−", "-").split()
    if len(parts) == 3 and parts[0].isdigit():
        return int(parts[0]), end_v
    return 0, end_v


def _build_worksheet_html(
    pages: List[Dict[str, Any]],
    store_name: str,
    font_family: str,
    border_name: str,
    ink_saver_bw: bool,
    answer_mode: bool = False,
    custom_visual_uris: Optional[List[str]] = None,
) -> str:
    bcfg = BORDER_STYLES.get(border_name, BORDER_STYLES["Classic Double"])
    primary = "#000000" if ink_saver_bw else "#1e3a8a"
    muted = "#000000" if ink_saver_bw else "#475569"
    ans_color = "#b91c1c"
    font_css = build_font_face_css(
        fonts_dir="assets/fonts", include_google_fallback=not ink_saver_bw
    )
    custom_uris = custom_visual_uris or []

    sheets: List[str] = []
    for p in pages:
        probs = p["problems"]
        rows = max(1, (len(probs) + 1) // 2)
        grid_h = 775
        row_h = int((grid_h - (rows - 1) * 7) / rows)
        dir_text = _short_directions(
            p["topic"], [str(x.get("kind", "")) for x in probs]
        )
        use_custom_visuals = bool(custom_uris) and _topic_uses_visuals(
            str(p.get("topic", ""))
        )

        tr_rows: List[str] = []
        for i in range(0, len(probs), 2):
            pair = [probs[i], probs[i + 1] if i + 1 < len(probs) else None]
            tds: List[str] = []
            for item in pair:
                if item is None:
                    tds.append("<td class='cell' style='visibility:hidden;'></td>")
                    continue

                kind = str(item["kind"])
                ans = _resolved_answer(item) if answer_mode else ""

                if "clock_hour" in item:
                    per = item.get("period", "AM")
                    is_draw = kind == "clock_draw"
                    img_color = ans_color if (is_draw and answer_mode) else primary
                    img_html = _clock_img_html(
                        int(item["clock_hour"]),
                        int(item["clock_minute"]),
                        img_color,
                        size=122,
                        draw_hands=(not is_draw) or answer_mode,
                    )
                    if is_draw:
                        target_t = (
                            f"{int(item['clock_hour'])}:{int(item['clock_minute']):02d}"
                        )
                        right_html = (
                            f"<div class='q-main'>Draw Hands</div>"
                            f"<div class='bottom-row' style='font-size:14pt;font-weight:800;'>"
                            f"{target_t} <span class='ampm-tag'>{per}</span></div>"
                        )
                    elif kind == "clock_mcq":
                        right_html = (
                            f"<div class='q-main'>Choose Time</div>"
                            f"{_opts_html(item.get('options', []), ans, ans_color)}"
                        )
                    elif kind == "clock_tf":
                        shown = item.get(
                            "shown_time",
                            f"{item['clock_hour']}:{item['clock_minute']:02d}",
                        )
                        right_html = (
                            f"<div class='q-main'>Shown: {shown} {per}</div>"
                            f"{_tf_html(ans, ans_color)}"
                        )
                    else:
                        ans_time = (
                            ans.replace(" AM", "").replace(" PM", "").strip()
                            if ans
                            else ""
                        )
                        right_html = (
                            f"<div class='q-main'>Write Time</div>"
                            f"<div class='bottom-row'>{_box_html(primary, '86px', '28px', ans_time, ans_color)} "
                            f"<span class='ampm-tag'>{per}</span></div>"
                        )
                    body = (
                        f"<table class='inner'><tr>"
                        f"<td class='clock-col'>{img_html}</td>"
                        f"<td class='info-col'>{right_html}</td>"
                        f"</tr></table>"
                    )
                elif kind == "picture_count":
                    cnt = int(item.get("count", 0))
                    grp = (
                        _custom_picture_group_html(
                            custom_uris,
                            cnt,
                            cols=5,
                            size=44,
                            ink_saver_bw=ink_saver_bw,
                            seed_offset=i,
                        )
                        if use_custom_visuals
                        else _picture_group_html(
                            item.get("icon", "apple"), cnt, primary, cols=5, size=42
                        )
                    )
                    body = (
                        f"{grp}<div class='bottom-row'>Count: "
                        f"{_box_html(primary, '60px', '28px', ans, ans_color)}</div>"
                    )
                elif kind == "picture_count_mcq":
                    cnt = int(item.get("count", 0))
                    grp = (
                        _custom_picture_group_html(
                            custom_uris,
                            cnt,
                            cols=5,
                            size=38,
                            ink_saver_bw=ink_saver_bw,
                            seed_offset=i,
                        )
                        if use_custom_visuals
                        else _picture_group_html(
                            item.get("icon", "apple"), cnt, primary, cols=5, size=36
                        )
                    )
                    body = f"{grp}{_opts_html(item.get('options', []), ans, ans_color)}"
                elif kind == "picture_count_tf":
                    cnt = int(item.get("count", 0))
                    grp = (
                        _custom_picture_group_html(
                            custom_uris,
                            cnt,
                            cols=5,
                            size=38,
                            ink_saver_bw=ink_saver_bw,
                            seed_offset=i,
                        )
                        if use_custom_visuals
                        else _picture_group_html(
                            item.get("icon", "apple"), cnt, primary, cols=5, size=36
                        )
                    )
                    body = (
                        f"{grp}<div class='q-sub'>Shown: {item.get('shown', 0)}</div>"
                        f"{_tf_html(ans, ans_color)}"
                    )
                elif kind == "picture_compare":
                    lc = int(item.get("left_count", 0))
                    rc = int(item.get("right_count", 0))
                    if use_custom_visuals:
                        grp_idx = i * 2
                        l_grp = _custom_picture_group_html(
                            custom_uris,
                            lc,
                            cols=3,
                            size=34,
                            ink_saver_bw=ink_saver_bw,
                            seed_offset=grp_idx,
                        )
                        r_grp = _custom_picture_group_html(
                            custom_uris,
                            rc,
                            cols=3,
                            size=34,
                            ink_saver_bw=ink_saver_bw,
                            seed_offset=grp_idx,
                        )
                    else:
                        icon = item.get("icon", "star")
                        l_grp = _picture_group_html(icon, lc, primary, cols=3, size=32)
                        r_grp = _picture_group_html(icon, rc, primary, cols=3, size=32)
                    body = (
                        f"<table class='inner'><tr>"
                        f"<td style='width:41%;vertical-align:middle;'>{l_grp}</td>"
                        f"<td style='width:18%;text-align:center;vertical-align:middle;'>{_box_html(primary, '44px', '32px', ans, ans_color)}</td>"
                        f"<td style='width:41%;vertical-align:middle;'>{r_grp}</td>"
                        f"</tr></table>"
                    )
                elif kind == "picture_math":
                    lc = int(item.get("left_count", 0))
                    rc = int(item.get("right_count", 0))
                    op = item.get("op", "+")
                    use_custom_math = use_custom_visuals and op == "+"
                    if use_custom_math:
                        grp_idx = i * 2
                        l_grp = _custom_picture_group_html(
                            custom_uris,
                            lc,
                            cols=3,
                            size=30,
                            ink_saver_bw=ink_saver_bw,
                            seed_offset=grp_idx,
                        )
                        r_grp = _custom_picture_group_html(
                            custom_uris,
                            rc,
                            cols=3,
                            size=30,
                            ink_saver_bw=ink_saver_bw,
                            seed_offset=grp_idx + 1,
                        )
                    else:
                        icon = item.get("icon", "apple")
                        l_grp = _picture_group_html(icon, lc, primary, cols=3, size=28)
                        r_grp = _picture_group_html(icon, rc, primary, cols=3, size=28)
                    body = (
                        f"<table class='inner'><tr>"
                        f"<td style='width:34%;vertical-align:middle;'>{l_grp}</td>"
                        f"<td style='width:8%;text-align:center;font-weight:800;'>{op}</td>"
                        f"<td style='width:34%;vertical-align:middle;'>{r_grp}</td>"
                        f"<td style='width:8%;text-align:center;font-weight:800;'>=</td>"
                        f"<td style='width:16%;text-align:center;'>{_box_html(primary, '46px', '30px', ans, ans_color)}</td>"
                        f"</tr></table>"
                    )
                elif kind == "shape_mcq":
                    body = (
                        f"<div style='text-align:center;'>{_single_icon_svg(item.get('icon', 'circle'), primary, 42)}</div>"
                        f"<div class='q-sub'>{item.get('prompt', 'Shape?')}</div>"
                        f"{_opts_html(item.get('options', []), ans, ans_color)}"
                    )
                elif kind == "shape_tf":
                    body = (
                        f"<div style='text-align:center;'>{_single_icon_svg(item.get('icon', 'circle'), primary, 42)}</div>"
                        f"<div class='q-sub'>Shown: {item.get('shown_name', '')}</div>"
                        f"{_tf_html(ans, ans_color)}"
                    )
                elif kind == "pattern_mcq":
                    seq_html = "".join(
                        _single_icon_svg(ic, primary, 28) for ic in item.get("seq", [])
                    )
                    ans_ic = str(item.get("answer_icon", ans)) if answer_mode else ""
                    body = (
                        f"<div class='cmp-row'>{seq_html} {_box_html(primary, '38px', '30px', '', ans_color)}</div>"
                        f"{_icon_opts_html(item.get('options', []), ans_ic, primary, ans_color)}"
                    )
                elif kind == "pattern_tf":
                    seq_html = "".join(
                        _single_icon_svg(ic, primary, 28) for ic in item.get("seq", [])
                    )
                    shown_svg = _single_icon_svg(
                        str(item.get("shown_icon", "circle")), primary, 28
                    )
                    body = (
                        f"<div class='cmp-row'>{seq_html}</div>"
                        f"<div class='q-sub' style='display:flex;align-items:center;justify-content:center;gap:6px;'>"
                        f"<span>Next:</span>{shown_svg}</div>"
                        f"{_tf_html(ans, ans_color)}"
                    )
                elif kind == "skip_count":
                    seq_txt = ", ".join(str(x) for x in item.get("seq", []))
                    body = (
                        f"<div class='q-main'>{seq_txt}, "
                        f"{_box_html(primary, '58px', '28px', ans, ans_color)}</div>"
                    )
                elif kind == "place_value":
                    body = (
                        f"<div class='q-word'>{item.get('prompt', '')}</div>"
                        f"<div class='bottom-row'>Tens: {_box_html(primary, '54px', '28px', ans, ans_color)}</div>"
                    )
                elif kind in ("missing_eq", "order_ops"):
                    body = (
                        f"<div class='q-main'>{item.get('expr', '')}</div>"
                        f"<div class='bottom-row'>Ans: {_box_html(primary, '62px', '28px', ans, ans_color)}</div>"
                    )
                elif kind in ("rounding", "geo_measure"):
                    body = (
                        f"<div class='q-word'>{item.get('prompt', '')}</div>"
                        f"<div class='bottom-row'>{_box_html(primary, '68px', '28px', ans, ans_color)}</div>"
                    )
                elif kind == "ten_frame":
                    body = (
                        f"{_ten_frame_svg(item['count'], primary)}"
                        f"<div class='bottom-row'>Count: {_box_html(primary, '60px', '28px', ans, ans_color)}</div>"
                    )
                elif kind == "ten_frame_mcq":
                    body = (
                        f"{_ten_frame_svg(item['count'], primary, 185, 62)}"
                        f"{_opts_html(item['options'], ans, ans_color)}"
                    )
                elif kind == "ten_frame_tf":
                    body = (
                        f"{_ten_frame_svg(item['count'], primary, 185, 62)}"
                        f"<div class='q-sub'>Shown: {item['shown']}</div>"
                        f"{_tf_html(ans, ans_color)}"
                    )
                elif kind == "fraction":
                    body = (
                        f"{_fraction_svg(item['den'], item['shaded'], primary)}"
                        f"<div class='bottom-row'>Fraction: {_box_html(primary, '64px', '28px', ans, ans_color)}</div>"
                    )
                elif kind == "fraction_mcq":
                    body = (
                        f"{_fraction_svg(item['den'], item['shaded'], primary)}"
                        f"{_opts_html(item['options'], ans, ans_color)}"
                    )
                elif kind == "fraction_tf":
                    body = (
                        f"{_fraction_svg(item['den'], item['shaded'], primary)}"
                        f"<div class='q-sub'>Shown: {item['shown']}</div>"
                        f"{_tf_html(ans, ans_color)}"
                    )
                elif kind == "number_line":
                    start_v, end_v = _parse_nl_jump(item)
                    svg_nl = _number_line_svg(
                        int(item["max_nl"]), primary, start_v=start_v, end_v=end_v
                    )
                    body = (
                        f"<div class='q-main'>{item['expr']} = "
                        f"{_box_html(primary, '56px', '28px', ans, ans_color)}</div>{svg_nl}"
                    )
                elif kind == "mcq":
                    body = (
                        f"<div class='q-main'>{item['question']}</div>"
                        f"{_opts_html(item['options'], ans, ans_color)}"
                    )
                elif kind == "tf":
                    body = (
                        f"<div class='q-main'>{item['question']}</div>"
                        f"{_tf_html(ans, ans_color)}"
                    )
                elif kind == "cmp":
                    body = (
                        f"<div class='cmp-row'><span>{item['left']}</span> "
                        f"{_box_html(primary, '50px', '34px', ans, ans_color)} "
                        f"<span>{item['right']}</span></div>"
                    )
                elif kind == "word":
                    body = (
                        f"<div class='q-word'>{item['question']}</div>"
                        f"<div class='bottom-row'>Answer: {_box_html(primary, '66px', '28px', ans, ans_color)}</div>"
                    )
                else:
                    left = (
                        _box_html(
                            primary,
                            "56px",
                            "28px",
                            ans if item.get("left") == "box" else "",
                            ans_color,
                        )
                        if item.get("left") == "box"
                        else item.get("left", "")
                    )
                    right = (
                        _box_html(
                            primary,
                            "56px",
                            "28px",
                            ans if item.get("right") == "box" else "",
                            ans_color,
                        )
                        if item.get("right") == "box"
                        else item.get("right", "")
                    )
                    eq = (
                        _box_html(
                            primary,
                            "56px",
                            "28px",
                            ans if item.get("eq") == "box" else "",
                            ans_color,
                        )
                        if item.get("eq") == "box"
                        else item.get("eq", "")
                    )
                    op = "" if item.get("op") == "box" else item.get("op", "+")
                    body = f"<div class='cmp-row'>{left} {op} {right} = {eq}</div>"

                q_pt = (
                    max(18, int(p["question_pt"]))
                    if p["grade"] == "K"
                    else int(p["question_pt"])
                )
                tds.append(
                    f"<td class='cell' style='height:{row_h}px;'>"
                    f"<table class='card-layout'><tr>"
                    f"<td class='q-num-col'>{item['num']}.</td>"
                    f"<td class='q-body-col' style='font-size:{q_pt}pt;'>{body}</td>"
                    f"</tr></table>"
                    f"</td>"
                )
            tr_rows.append(f"<tr>{''.join(tds)}</tr>")

        title_html, t_pt = _format_title_html(str(p["topic"]), str(p["grade"]))
        dir_pt = (
            max(14, int(p["question_pt"]) - 3)
            if p["grade"] == "K"
            else max(12, int(p["question_pt"]) - 2)
        )
        mode_badge = " · ANSWER KEY" if answer_mode else ""
        hdr_border = ans_color if answer_mode else primary
        sheets.append(
            f"""
            <section class="sheet">
              <table class="hdr" style="border-bottom-color:{hdr_border};">
                <tr>
                  <td class="hdr-left">
                    <div class="title" style="font-size:{t_pt}pt;">{title_html}{mode_badge}</div>
                    <div class="sub">Grade {p['grade']} · Set {p['page_num']}</div>
                  </td>
                  <td class="score">Score: {_box_html(primary, '44px', '24px', f"{len(probs)}" if answer_mode else "", ans_color)} / {len(probs)}</td>
                </tr>
              </table>
              <table class="meta">
                <tr>
                  <td>Name: ___________________________</td>
                  <td style="text-align:right;">Date: ____________</td>
                </tr>
              </table>
              <div class="directions" style="font-size:{dir_pt}pt;">{dir_text}</div>
              <table class="grid" style="height:{grid_h}px;">{''.join(tr_rows)}</table>
              <div class="foot">
                <span style="float:left;">{store_name}</span>
                <span style="float:right;">Page {p['page_num']} of {len(pages)}</span>
              </div>
            </section>
            """
        )

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><style>
  {font_css}
  *, *::before, *::after {{ box-sizing: border-box; }}
  @page {{ size: 8.5in 11in; margin: 0.24in; }}
  body {{ margin: 0; font-family: "{font_family}", "Comic Neue", Arial, sans-serif; color: {primary}; background: #ffffff; }}
  .sheet {{ width: 8.02in; height: 10.52in; border: {bcfg['width']} {bcfg['style']} {primary}; border-radius: {bcfg['radius']}; padding: 10px 12px 26px 12px; overflow: hidden; page-break-after: always; position: relative; }}
  .sheet:last-child {{ page-break-after: auto; }}
  .hdr {{ width: 100%; border-bottom: 2px solid {primary}; padding-bottom: 6px; margin-bottom: 8px; table-layout: fixed; }}
  .hdr-left {{ width: 72%; text-align: left; vertical-align: middle; }}
  .title {{ font-weight: 800; line-height: 1.12; word-break: normal; overflow-wrap: normal; }}
  .sub {{ font-size: 9.5pt; color: {muted}; margin-top: 2px; }}
  .score {{ width: 28%; text-align: right; vertical-align: middle; font-weight: 700; font-size: 10.5pt; white-space: nowrap; }}
  .meta {{ width: 100%; font-size: 10pt; margin-bottom: 7px; }}
  .directions {{ font-weight: 700; border-left: 4px solid {primary}; padding: 4px 10px; margin-bottom: 9px; line-height: 1.2; background: #ffffff; }}
  .grid {{ width: 100%; border-collapse: separate; border-spacing: 7px 7px; table-layout: fixed; }}
  .cell {{ width: 50%; vertical-align: middle; border: 1.6px solid {primary}; border-radius: 7px; padding: 6px 8px; background: #ffffff; overflow: hidden; }}
  .card-layout {{ width: 100%; height: 100%; border-collapse: collapse; table-layout: fixed; }}
  .q-num-col {{ width: 32px; vertical-align: top; font-size: 12pt; font-weight: 800; color: {muted}; padding-top: 2px; padding-right: 4px; }}
  .q-body-col {{ vertical-align: middle; }}
  .inner {{ width: 100%; border-collapse: collapse; table-layout: fixed; }}
  .clock-col {{ width: 132px; min-width: 132px; vertical-align: middle; text-align: center; }}
  .info-col {{ vertical-align: middle; padding-left: 8px; text-align: center; }}
  .q-main {{ font-weight: 800; line-height: 1.15; }}
  .q-sub {{ font-size: 10pt; text-align: center; font-weight: 700; }}
  .q-word {{ font-size: 11pt; font-weight: 700; line-height: 1.2; }}
  .cmp-row {{ font-weight: 700; text-align: center; }}
  .bottom-row {{ margin-top: 7px; font-size: 10.5pt; font-weight: 700; text-align: center; }}
  .ampm-tag {{ font-size: 9.5pt; font-weight: 800; margin-left: 4px; }}
  .opt-box, .tf-box {{ display: inline-block; border: 1.4px solid {primary}; border-radius: 5px; padding: 2px 7px; margin: 0 3px; background: #ffffff; }}
  .foot {{ position: absolute; left: 12px; right: 12px; bottom: 7px; border-top: 1px solid {muted}; padding-top: 3px; font-size: 8.5pt; color: {muted}; overflow: hidden; }}
</style></head><body>{''.join(sheets)}</body></html>"""


def _build_tpt_cover_png(
    grade: str,
    title: str,
    pages_count: int,
    store_name: str = "Happy Paws Learning",
    size: int = 1200,
) -> bytes:
    img = Image.new("RGB", (size, size), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    pad = 48
    draw.rectangle((pad, pad, size - pad, size - pad), outline=(0, 0, 0), width=8)
    draw.rectangle(
        (pad + 18, pad + 18, size - pad - 18, size - pad - 18),
        outline=(0, 0, 0),
        width=3,
    )

    f_badge = _load_clock_font(34)
    f_title = _load_clock_font(62)
    f_sub = _load_clock_font(36)

    draw.text((110, 125), "NO PREP PRINTABLE", fill=(0, 0, 0), font=f_badge)
    draw.text((110, 230), f"Grade {grade} Math", fill=(0, 0, 0), font=f_title)

    y_t = 340
    for line in _split_title_two_lines(title, max_chars_per_line=22):
        draw.text((110, y_t), line, fill=(0, 0, 0), font=f_title)
        y_t += 82

    clock_uri = _clock_png_data_uri(10, 30, "#000000", draw_hands=True)
    raw_clock = base64.b64decode(clock_uri.split(",", 1)[1])
    c_img = Image.open(io.BytesIO(raw_clock)).convert("RGB").resize((360, 360))
    img.paste(c_img, ((size - 360) // 2, 545))

    draw.text(
        (110, 960),
        f"{pages_count} Worksheets + {pages_count} Answer Keys",
        fill=(0, 0, 0),
        font=f_sub,
    )
    draw.text((110, 1025), store_name, fill=(0, 0, 0), font=f_sub)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _merge_pdfs(pdf_list: List[bytes]) -> bytes:
    out = _pdfmod.open()
    try:
        for data in pdf_list:
            src = _pdfmod.open(stream=data, filetype="pdf")
            try:
                out.insert_pdf(src)
            finally:
                src.close()
        return out.tobytes()
    finally:
        out.close()


def _split_pdf_pages(pdf_bytes: bytes) -> List[bytes]:
    src = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
    out_pages: List[bytes] = []
    try:
        for i in range(len(src)):
            single = _pdfmod.open()
            try:
                single.insert_pdf(src, from_page=i, to_page=i)
                out_pages.append(single.tobytes())
            finally:
                single.close()
        return out_pages
    finally:
        src.close()


def _pdf_pages_png(pdf_bytes: bytes, dpi: int = 125) -> List[bytes]:
    doc = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
    try:
        return [page.get_pixmap(dpi=dpi).tobytes("png") for page in doc]
    finally:
        doc.close()


@st.cache_data(show_spinner=False)
def _cached_preview_png(
    grade: str,
    plan_key: Tuple[Tuple[str, int], ...],
    subformats_key: Tuple[str, ...],
    seed: int,
    store_name: str,
    font_family: str,
    border_name: str,
    ink_saver_bw: bool,
    answer_mode: bool,
    custom_uris_key: Tuple[str, ...],
    clock_mode: str,
    clock_draw_hands: bool,
) -> bytes:
    first_plan = plan_key[:1] if plan_key else ((get_grade_topics(grade)[0], 1),)
    pages = _attach_periods_and_answers(
        _generate_planned_pages(grade, list(first_plan), list(subformats_key), seed),
        grade,
        seed,
        clock_mode=clock_mode,
        clock_draw_hands=clock_draw_hands,
    )
    html = _build_worksheet_html(
        pages,
        store_name,
        font_family,
        border_name,
        ink_saver_bw,
        answer_mode=answer_mode,
        custom_visual_uris=list(custom_uris_key),
    )
    pdf_bytes = HTML(string=html, base_url=".").write_pdf()
    imgs = _pdf_pages_png(pdf_bytes, dpi=125)
    return imgs[0] if imgs else b""


def _page_to_context(
    page: Dict[str, Any], store_name: str, font_family: str, ink_saver_bw: bool
) -> WorksheetContext:
    probs = [
        ProblemItem(
            number=int(pr.get("num", idx + 1)),
            question=str(
                pr.get("question")
                or pr.get("expr")
                or pr.get("prompt")
                or pr.get("kind", "")
            ),
            answer=str(pr.get("answer", "")),
            skill_tag=str(pr.get("kind", "core")),
        )
        for idx, pr in enumerate(page.get("problems", []))
    ]
    return WorksheetContext(
        problems=probs,
        theme=ThemeConfig(
            primary="#000000" if ink_saver_bw else "#2c5aa0",
            accent_bg="#f8fafc" if ink_saver_bw else "#e8f0fb",
            text="#000000" if ink_saver_bw else "#1a1a1a",
            font_family=font_family,
        ),
        layout=LayoutConfig(columns=2, show_visual=True),
        meta=MetaConfig(
            title=str(page.get("topic", "Worksheet")),
            badge=f"Grade {page.get('grade', '')}",
            footer_left=f"© {store_name}",
        ),
    )


def _build_zip_from_pages(
    pages_data: List[Dict[str, Any]],
    ws_pdf: bytes,
    key_pdf: bytes,
    cover_png: bytes,
    store_name: str,
    grade: str,
    active_topics: List[str],
    probs_per_page: int,
    ink_saver_bw: bool,
    font_family: str,
) -> bytes:
    ws_pages = _split_pdf_pages(ws_pdf)
    key_pages = _split_pdf_pages(key_pdf)

    items: List[Dict[str, Any]] = []
    for idx, page in enumerate(pages_data):
        ctx = _page_to_context(page, store_name, font_family, ink_saver_bw)
        items.append(
            {"topic": str(page.get("topic", "Math")), "variant": idx + 1, "ctx": ctx}
        )

    def _render_pdf(template_name: str, ctx_json: str) -> bytes:
        if template_name == "worksheet.html":
            payload = json.loads(ctx_json)
            title = payload.get("meta", {}).get("title", "")
            match_idx = next(
                (i for i, p in enumerate(pages_data) if str(p.get("topic")) == title), 0
            )
            return ws_pages[min(match_idx, len(ws_pages) - 1)] if ws_pages else b""
        if template_name == "answer_key.html":
            payload = json.loads(ctx_json)
            title = payload.get("meta", {}).get("title", "")
            match_idx = next(
                (i for i, p in enumerate(pages_data) if str(p.get("topic")) == title), 0
            )
            return key_pages[min(match_idx, len(key_pages) - 1)] if key_pages else b""
        if template_name == "cover_1x1.html":
            c_doc = _pdfmod.open()
            try:
                img_page = c_doc.new_page(width=540, height=540)
                img_page.insert_image(img_page.rect, stream=cover_png)
                return c_doc.tobytes()
            finally:
                c_doc.close()
        return ws_pdf

    def _pdf_to_png(pdf_bytes: bytes, dpi: int = 130) -> List[bytes]:
        return _pdf_pages_png(pdf_bytes, dpi=dpi)

    log_file = os.environ.get(
        "HAPPY_PAWS_LOG_PATH", "/tmp/happy_paws_product_log.csv"
    )
    return build_tpt_pack_zip(
        items=items,
        render_pdf_fn=_render_pdf,
        pdf_to_png_fn=_pdf_to_png,
        store_name=store_name,
        grade=grade,
        difficulty="Standard",
        topics=active_topics,
        variants_per_topic=1,
        problems_per_sheet=probs_per_page,
        log_path=log_file,
        has_visuals=True,
    )


st.set_page_config(page_title="Happy Paws Learning — Worksheet Factory", layout="wide")
st.markdown(
    """
    <style>
      .block-container { padding-top: 0.72rem; padding-bottom: 0.65rem; max-width: 1440px; }
      div[data-testid="stVerticalBlock"] > div { gap: 0.35rem; }
      .stButton > button { padding-top: 0.38rem; padding-bottom: 0.38rem; font-weight: 700; border-radius: 8px; }
      .hp-head {
        display: flex; align-items: baseline; justify-content: space-between;
        border-bottom: 2px solid #0f172a; padding-bottom: 0.3rem; margin-bottom: 0.45rem;
      }
      .hp-title { font-size: 1.28rem; font-weight: 800; color: #0f172a; margin: 0; }
      .hp-sub { font-size: 0.82rem; color: #475569; }
      .plan-pill {
        background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 7px;
        padding: 0.34rem 0.55rem; font-size: 0.76rem; color: #1e293b;
        white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
      }
      .preview-frame {
        border: 1px solid #cbd5e1; border-radius: 10px; padding: 0.4rem; background: #ffffff;
      }
    </style>
    """,
    unsafe_allow_html=True,
)
st.markdown(
    "<div class='hp-head'>"
    "<h1 class='hp-title'>Happy Paws Learning — Worksheet Factory</h1>"
    "<span class='hp-sub'>Single-Page Lock · In-Box Answer Key · TPT Ready</span>"
    "</div>",
    unsafe_allow_html=True,
)

app_mode = st.radio(
    "Mode",
    ["Worksheet Factory", "AI Worksheet Studio"],
    horizontal=True,
    label_visibility="collapsed",
)
if app_mode == "AI Worksheet Studio":
    render_clone_studio_page()
    st.stop()

col_ctrl, col_prev = st.columns([0.96, 1.44], gap="medium")

with col_ctrl:
    r1, r2, r3 = st.columns([0.85, 1.0, 1.15], gap="small")
    with r1:
        grade = st.selectbox(
            "Grade",
            ["Pre-K", "K", "1", "2", "3", "4", "5"],
            index=2,
            label_visibility="collapsed",
        )
    with r2:
        total_pages = st.selectbox(
            "Pages",
            list(range(10, 101, 10)),
            index=2,
            format_func=lambda x: f"{x} Pages",
            label_visibility="collapsed",
        )
    with r3:
        topic_mode = st.radio(
            "Topics", ["All 10", "Pick"], horizontal=True, label_visibility="collapsed"
        )

    spec = get_grade_spec(grade)
    probs_per_page = int(_spec_value(spec, "problems_per_page", 10))
    topics_all = get_grade_topics(grade)

    order_key = f"hp_order_{grade}"
    if order_key not in st.session_state:
        st.session_state[order_key] = list(topics_all)

    if topic_mode == "All 10":
        base_topics = topics_all
    else:
        base_topics = (
            st.multiselect(
                "Select Topics",
                topics_all,
                default=topics_all[:3],
                label_visibility="collapsed",
            )
            or topics_all
        )

    ordered_topics = [t for t in st.session_state[order_key] if t in base_topics] + [
        t for t in base_topics if t not in st.session_state[order_key]
    ]
    st.session_state[order_key] = ordered_topics

    has_clock_topic = any(
        ("time" in t.lower() or "clock" in t.lower()) for t in ordered_topics
    )

    tab_plan, tab_media, tab_style = st.tabs(["1. Pacing", "2. Clock & Pics", "3. Style"])

    with tab_plan:
        valid_sfs = allowed_subformats(ordered_topics[0])
        p1, p2 = st.columns([0.9, 1.5], gap="small")
        with p1:
            max_sf_count = st.slider(
                "Max Sub", 1, max(1, len(valid_sfs)), len(valid_sfs)
            )
        with p2:
            picked_sfs = st.multiselect(
                "Sub-formats", valid_sfs, default=valid_sfs[:max_sf_count]
            )
        selected_sfs = (picked_sfs or valid_sfs)[:max_sf_count]

        o_col, u_col, d_col = st.columns([2.2, 0.4, 0.4], gap="small")
        with o_col:
            focus_topic = st.selectbox(
                "Order Focus", ordered_topics, label_visibility="collapsed"
            )
        with u_col:
            if st.button("↑", use_container_width=True, help="Move topic up"):
                idx = ordered_topics.index(focus_topic)
                if idx > 0:
                    ordered_topics[idx - 1], ordered_topics[idx] = (
                        ordered_topics[idx],
                        ordered_topics[idx - 1],
                    )
                    st.session_state[order_key] = ordered_topics
                    st.rerun()
        with d_col:
            if st.button("↓", use_container_width=True, help="Move topic down"):
                idx = ordered_topics.index(focus_topic)
                if idx < len(ordered_topics) - 1:
                    ordered_topics[idx + 1], ordered_topics[idx] = (
                        ordered_topics[idx],
                        ordered_topics[idx + 1],
                    )
                    st.session_state[order_key] = ordered_topics
                    st.rerun()

        pacing_mode = st.radio(
            "Split",
            ["Auto Split", "Custom Pages"],
            horizontal=True,
            label_visibility="collapsed",
        )
        custom_counts: Dict[str, int] = {}
        if pacing_mode == "Custom Pages":
            default_eq = max(1, int(total_pages) // max(1, len(ordered_topics)))
            df_plan = pd.DataFrame(
                [{"Topic": t, "Pages": default_eq} for t in ordered_topics]
            )
            edited_plan = st.data_editor(
                df_plan,
                hide_index=True,
                use_container_width=True,
                height=145,
                column_config={
                    "Topic": st.column_config.TextColumn(disabled=True),
                    "Pages": st.column_config.NumberColumn(
                        min_value=0, max_value=100, step=1
                    ),
                },
            )
            custom_counts = {
                str(r["Topic"]): int(r["Pages"]) for _, r in edited_plan.iterrows()
            }

        topic_plan = _allocate_topic_pages(
            ordered_topics=ordered_topics,
            total_pages=int(total_pages),
            custom_counts=custom_counts if pacing_mode == "Custom Pages" else None,
            pacing_mode="Custom Pages per Topic"
            if pacing_mode == "Custom Pages"
            else "Auto Split (Equal)",
        )
        plan_text = " · ".join(f"{t} ({c}p)" for t, c in topic_plan)
        st.markdown(
            f"<div class='plan-pill' title='{plan_text}'>Plan: {plan_text}</div>",
            unsafe_allow_html=True,
        )

    with tab_media:
        if has_clock_topic:
            c_m1, c_m2 = st.columns([1.45, 0.95], gap="small")
            with c_m1:
                clock_mode = st.selectbox(
                    "Clock Mode",
                    [
                        "Auto by Topic / Stage",
                        "Hour (:00)",
                        "Half Hour (:30)",
                        "5-Minute Intervals",
                    ],
                    index=0,
                    label_visibility="collapsed",
                )
            with c_m2:
                clock_draw_hands = st.checkbox("Blank Draw", value=False)
        else:
            clock_mode = "Auto by Topic / Stage"
            clock_draw_hands = False

        visual_source = st.radio(
            "Visuals",
            ["System", "Uploaded"],
            horizontal=True,
            label_visibility="collapsed",
        )
        uploaded_visual_files = st.file_uploader(
            "Custom Images",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            disabled=(visual_source != "Uploaded"),
            label_visibility="collapsed",
        )
        if visual_source == "Uploaded" and uploaded_visual_files:
            st.session_state["custom_visual_uris"] = _uploaded_images_to_uris(
                uploaded_visual_files
            )
        custom_uris: List[str] = (
            st.session_state.get("custom_visual_uris", [])
            if visual_source == "Uploaded"
            else []
        )

    with tab_style:
        s1, s2 = st.columns([1, 1], gap="small")
        with s1:
            font_family = st.selectbox(
                "Font", FONT_OPTIONS, index=0, label_visibility="collapsed"
            )
        with s2:
            border_name = st.selectbox(
                "Border", list(BORDER_STYLES.keys()), index=0, label_visibility="collapsed"
            )

        s3, s4 = st.columns([1.25, 0.95], gap="small")
        with s3:
            store_name = st.text_input(
                "Store", value="Happy Paws Learning", label_visibility="collapsed"
            )
        with s4:
            seed = st.number_input(
                "Seed", min_value=1, value=20261221, step=1, label_visibility="collapsed"
            )

        s5, s6 = st.columns([1, 1], gap="small")
        with s5:
            ink_saver_bw = st.checkbox("Ink-Saver B&W", value=True)
        with s6:
            show_key_preview = st.checkbox("Preview Key", value=False)

    gen_btn = st.button(
        f"Generate {total_pages} Pages + Key",
        type="primary",
        use_container_width=True,
    )

with col_prev:
    prev_png = _cached_preview_png(
        grade=grade,
        plan_key=tuple(topic_plan),
        subformats_key=tuple(selected_sfs),
        seed=int(seed),
        store_name=store_name,
        font_family=font_family,
        border_name=border_name,
        ink_saver_bw=ink_saver_bw,
        answer_mode=show_key_preview,
        custom_uris_key=tuple(custom_uris),
        clock_mode=clock_mode,
        clock_draw_hands=clock_draw_hands,
    )
    if prev_png:
        st.markdown("<div class='preview-frame'>", unsafe_allow_html=True)
        st.image(prev_png, use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)

if gen_btn:
    with st.spinner(
        f"Generating {total_pages} single-page sheets + In-Box Answer Key..."
    ):
        pages_data = _attach_periods_and_answers(
            _generate_planned_pages(grade, topic_plan, selected_sfs, int(seed)),
            grade,
            int(seed),
            clock_mode=clock_mode,
            clock_draw_hands=clock_draw_hands,
        )
        qa_v6 = verify_v6_pages(pages_data, expected_per_page=probs_per_page)
        ws_pdf = HTML(
            string=_build_worksheet_html(
                pages_data,
                store_name,
                font_family,
                border_name,
                ink_saver_bw,
                answer_mode=False,
                custom_visual_uris=custom_uris,
            ),
            base_url=".",
        ).write_pdf()
        key_pdf = HTML(
            string=_build_worksheet_html(
                pages_data,
                store_name,
                font_family,
                border_name,
                ink_saver_bw,
                answer_mode=True,
                custom_visual_uris=custom_uris,
            ),
            base_url=".",
        ).write_pdf()
        tpt_pack_pdf = _merge_pdfs([ws_pdf, key_pdf])
        cover_topic = topic_plan[0][0] if topic_plan else ordered_topics[0]
        cover_png = _build_tpt_cover_png(
            grade, cover_topic, int(total_pages), store_name=store_name
        )
        zip_pack = _build_zip_from_pages(
            pages_data=pages_data,
            ws_pdf=ws_pdf,
            key_pdf=key_pdf,
            cover_png=cover_png,
            store_name=store_name,
            grade=grade,
            active_topics=[t for t, _ in topic_plan],
            probs_per_page=probs_per_page,
            ink_saver_bw=ink_saver_bw,
            font_family=font_family,
        )
        st.session_state["last_pack"] = {
            "grade": grade,
            "total_pages": len(pages_data),
            "seed": int(seed),
            "qa": qa_v6,
            "tpt_pack_pdf": tpt_pack_pdf,
            "ws_pdf": ws_pdf,
            "key_pdf": key_pdf,
            "cover_png": cover_png,
            "zip_pack": zip_pack,
        }

pack = st.session_state.get("last_pack")
if pack:
    qa = pack["qa"]
    if qa["passed"]:
        st.success(
            f"Ready: {pack['total_pages']} worksheets + {pack['total_pages']} in-box answer key pages "
            f"(QA passed · {qa['warning_count']} warnings)."
        )
    else:
        st.warning(
            f"QA found {qa['error_count']} error(s) — review before listing on TPT."
        )

    c1, c2, c3, c4, c5 = st.columns(5)
    g_slug = pack["grade"].lower()
    p_cnt = pack["total_pages"]
    s_val = pack["seed"]
    with c1:
        st.download_button(
            "TPT ZIP Pack",
            data=pack["zip_pack"],
            file_name=f"happy_paws_g{g_slug}_{p_cnt}p_seed{s_val}.zip",
            mime="application/zip",
            use_container_width=True,
        )
    with c2:
        st.download_button(
            "TPT Pack PDF",
            data=pack["tpt_pack_pdf"],
            file_name=f"happy_paws_g{g_slug}_{p_cnt}p_pack_seed{s_val}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    with c3:
        st.download_button(
            "Worksheets Only",
            data=pack["ws_pdf"],
            file_name=f"happy_paws_g{g_slug}_{p_cnt}p_seed{s_val}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    with c4:
        st.download_button(
            "Answer Key",
            data=pack["key_pdf"],
            file_name=f"happy_paws_g{g_slug}_{p_cnt}p_answer_key.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    with c5:
        st.download_button(
            "TPT Cover 1:1",
            data=pack["cover_png"],
            file_name=f"happy_paws_g{g_slug}_cover_1x1.png",
            mime="image/png",
            use_container_width=True,
        )
