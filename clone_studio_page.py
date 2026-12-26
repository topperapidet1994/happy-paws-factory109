from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
import random
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont
import streamlit as st

from card_pipeline import (
    QuestionCard,
    analyze_worksheet_image,
    build_pack_zip,
    render_overlay_debug_image,
    validate_cards_qa,
)
from gemini_vision_analyzer import MODEL_CANDIDATES, analyze_with_gemini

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
    "อัตโนมัติ (สวยสุดที่มี)": [
        "KGPrimaryPenmanship.ttf",
        "NotoSansThai-Bold.ttf",
        "Sarabun-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "KG Primary Penmanship (ลายมือเด็ก)": [
        "KGPrimaryPenmanship.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "Noto Sans Thai (สะอาดคมชัด)": [
        "NotoSansThai-Bold.ttf",
        "NotoSansThai-Regular.ttf",
        "DejaVuSans-Bold.ttf",
    ],
    "Sarabun (ทางการ/อ่านง่าย)": [
        "Sarabun-Bold.ttf",
        "Sarabun-Regular.ttf",
        "NotoSansThai-Bold.ttf",
    ],
}


@dataclass
class LayoutBlueprint:
    cols: int
    rows: int
    card_count: int
    dominant_kind: str
    card_kinds: List[str]
    card_has_tf: List[bool]
    page_size: Tuple[int, int]


def _resolve_font_path(font_choice: str) -> Optional[str]:
    names = _FONT_PRESETS.get(font_choice, _FONT_PRESETS["อัตโนมัติ (สวยสุดที่มี)"])
    for name in names:
        for base in _FONT_DIRS:
            candidate = os.path.join(base, name)
            if os.path.isfile(candidate):
                return candidate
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


def _editor_to_rows(edited: Any) -> List[Dict[str, Any]]:
    if isinstance(edited, list):
        return edited
    if hasattr(edited, "to_dict"):
        return list(edited.to_dict(orient="records"))
    return []


def _preset_cards(preset: str, count: int = 10) -> List[QuestionCard]:
    cols = 2 if count <= 12 else 4
    rows = max(1, (count + cols - 1) // cols)
    cards: List[QuestionCard] = []
    for i in range(count):
        r, c = divmod(i, cols)
        x0 = 0.05 + c * (0.90 / cols)
        y0 = 0.16 + r * (0.78 / rows)
        bbox = (x0, y0, x0 + (0.90 / cols) - 0.015, y0 + (0.78 / rows) - 0.015)
        if preset == "Ten Frame (True/False)":
            kind, ans, dots, shown, has_tf = "ten_frame_tf", "True", 5, 5, True
        elif preset == "Clock Read":
            kind, ans, dots, shown, has_tf = "clock_read", "3:00", 0, 0, False
        elif preset == "Picture Count":
            kind, ans, dots, shown, has_tf = "picture_count", "5", 5, 5, False
        else:
            kind, ans, dots, shown, has_tf = "vertical_mul", "", 0, 0, False

        cards.append(
            QuestionCard(
                qid=i + 1,
                card_bbox=bbox,
                kind=kind,
                visual_bbox=bbox,
                dots_count=dots,
                shown_value=shown,
                detected_text=f"Preset: {preset}",
                has_tf=has_tf,
                options=["True", "False"] if has_tf else [],
                answer=ans,
                confidence=1.0,
                debug_label=f"#{i + 1} {kind}",
            )
        )
    return cards


def _infer_grid_from_cards(cards: List[QuestionCard]) -> Tuple[int, int]:
    if not cards:
        return 4, 5

    def _cluster_count(vals: List[float], tol: float = 0.09) -> int:
        s = sorted(vals)
        clusters = [s[0]]
        for v in s[1:]:
            if abs(v - clusters[-1]) > tol:
                clusters.append(v)
        return max(1, len(clusters))

    centers_x = [((c.card_bbox[0] + c.card_bbox[2]) * 0.5) for c in cards]
    centers_y = [((c.card_bbox[1] + c.card_bbox[3]) * 0.5) for c in cards]
    cols = min(6, max(1, _cluster_count(centers_x, tol=0.11)))
    rows = max(1, (len(cards) + cols - 1) // cols)
    det_rows = min(10, max(1, _cluster_count(centers_y, tol=0.07)))
    if det_rows * cols >= len(cards):
        rows = det_rows
    return cols, rows


def _cards_to_blueprint(
    cards: List[QuestionCard],
    page_size: Tuple[int, int],
    override_cols: int = 0,
    override_rows: int = 0,
) -> LayoutBlueprint:
    cols, rows = _infer_grid_from_cards(cards)
    if override_cols > 0:
        cols = override_cols
    if override_rows > 0:
        rows = override_rows
    count = max(1, cols * rows)

    kinds: List[str] = []
    has_tfs: List[bool] = []
    for i in range(count):
        if i < len(cards):
            k = (cards[i].kind or "vertical_mul").strip()
            tf = bool(cards[i].has_tf or k.endswith("_tf"))
        else:
            k = kinds[-1] if kinds else "vertical_mul"
            tf = has_tfs[-1] if has_tfs else False
        kinds.append(k)
        has_tfs.append(tf)

    kind_counts: Dict[str, int] = {}
    for k in kinds:
        kind_counts[k] = kind_counts.get(k, 0) + 1
    dominant_kind = max(kind_counts.items(), key=lambda x: x[1])[0] if kind_counts else "vertical_mul"

    return LayoutBlueprint(
        cols=cols,
        rows=rows,
        card_count=count,
        dominant_kind=dominant_kind,
        card_kinds=kinds,
        card_has_tf=has_tfs,
        page_size=page_size,
    )


def _generate_problems_for_blueprint(
    bp: LayoutBlueprint,
    seed: int,
    page_num: int,
    math_style: str,
) -> List[QuestionCard]:
    rng = random.Random(int(seed) * 10007 + int(page_num) * 131)
    out: List[QuestionCard] = []
    for i in range(bp.card_count):
        kind = bp.card_kinds[i]
        has_tf = bp.card_has_tf[i]
        dots = 0
        shown = 0
        answer = ""
        text = ""

        if kind in ("ten_frame", "ten_frame_tf"):
            dots = rng.randint(1, 10)
            if has_tf or kind == "ten_frame_tf":
                is_true = rng.choice([True, False])
                shown = dots if is_true else rng.choice([n for n in range(1, 11) if n != dots])
                answer = "True" if is_true else "False"
                text = f"Shown: {shown}"
            else:
                answer = str(dots)
                text = "Count"
        elif kind in ("clock_read", "clock_draw"):
            hr = rng.randint(1, 12)
            mn = rng.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55])
            answer = f"{hr}:{mn:02d}"
            text = answer
        elif kind == "picture_count":
            dots = rng.randint(2, 12)
            answer = str(dots)
            text = "Count"
        else:
            if math_style == "คูณ 2 หลัก × 1 หลัก":
                a, b = rng.randint(12, 99), rng.randint(2, 9)
                op, ans_val = "×", a * b
            elif math_style == "บวก 2 หลัก":
                a, b = rng.randint(12, 85), rng.randint(10, 65)
                op, ans_val = "+", a + b
            elif math_style == "ลบ 2 หลัก":
                a = rng.randint(25, 99)
                b = rng.randint(11, a - 1)
                op, ans_val = "-", a - b
            else:
                a, b = rng.randint(2, 12), rng.randint(2, 12)
                op, ans_val = "×", a * b
            text = f"{a}|{op}|{b}"
            answer = str(ans_val)

        out.append(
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
                answer=answer,
                confidence=1.0,
                debug_label="",
            )
        )
    return out


def _draw_dashed_rect(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    fill: Tuple[int, int, int] = (35, 45, 60),
    width: int = 3,
    dash: int = 16,
    gap: int = 10,
) -> None:
    x0, y0, x1, y1 = box
    # Top & Bottom
    x = x0
    while x < x1:
        xe = min(x1, x + dash)
        draw.line([(x, y0), (xe, y0)], fill=fill, width=width)
        draw.line([(x, y1), (xe, y1)], fill=fill, width=width)
        x += dash + gap
    # Left & Right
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


def _hex_to_rgb(hex_str: str, fallback: Tuple[int, int, int] = (30, 58, 95)) -> Tuple[int, int, int]:
    s = (hex_str or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return tuple(int(s[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
        except Exception:
            pass
    return fallback


def _render_us_letter_page(
    bp: LayoutBlueprint,
    cards: List[QuestionCard],
    title: str,
    subtitle: str,
    page_num: int,
    total_pages: int,
    is_answer_key: bool,
    frame_style: str,
    card_style: str,
    accent_rgb: Tuple[int, int, int],
    font_path: Optional[str],
) -> Image.Image:
    w, h = bp.page_size  # 8.5 x 11 inches scaled by DPI
    img = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # ขอบหน้า 0.45 นิ้ว (เต็มกรอบเป๊ะ)
    outer_pad = int(min(w, h) * 0.045)
    inner_pad = int(outer_pad * 0.28)
    ox0, oy0 = outer_pad, outer_pad
    ox1, oy1 = w - outer_pad, h - outer_pad

    if frame_style == "กรอบคู่คลาสสิก":
        draw.rounded_rectangle([ox0, oy0, ox1, oy1], radius=24, outline=accent_rgb, width=6)
        draw.rounded_rectangle(
            [ox0 + inner_pad, oy0 + inner_pad, ox1 - inner_pad, oy1 - inner_pad],
            radius=18,
            outline=(150, 162, 178),
            width=2,
        )
    elif frame_style == "กรอบประน่ารัก":
        _draw_dashed_rect(draw, (ox0, oy0, ox1, oy1), fill=accent_rgb, width=5, dash=22, gap=14)
    else:
        draw.rounded_rectangle([ox0, oy0, ox1, oy1], radius=36, outline=accent_rgb, width=6)

    # แถบหัวข้อด้านบน
    pad_x = int(w * 0.075)
    top_y = int(h * 0.062)
    banner_h = int(h * 0.078)
    banner_fill = (244, 247, 251) if not is_answer_key else (254, 244, 244)
    banner_outline = accent_rgb if not is_answer_key else (185, 45, 45)
    draw.rounded_rectangle(
        [pad_x, top_y, w - pad_x, top_y + banner_h],
        radius=18,
        fill=banner_fill,
        outline=banner_outline,
        width=3,
    )

    heading = f"{title} — เฉลย (Answer Key)" if is_answer_key else title
    font_title = _fit_font(draw, heading, font_path, max_w=int((w - pad_x * 2) * 0.78), max_h=int(banner_h * 0.52), start_size=int(w * 0.028))
    font_sub = _load_font(max(16, int(w * 0.0145)), font_path)
    font_qid = _load_font(max(15, int(w * 0.013)), font_path)

    _, th = _text_size(draw, heading, font_title)
    draw.text(
        (pad_x + 26, top_y + (banner_h - th) // 2 - 2),
        heading,
        fill=banner_outline if is_answer_key else (20, 32, 48),
        font=font_title,
    )

    page_badge = f"ชุดที่ {page_num}/{total_pages}"
    bw, bh = _text_size(draw, page_badge, font_sub)
    draw.rounded_rectangle(
        [w - pad_x - bw - 36, top_y + (banner_h - bh) // 2 - 8, w - pad_x - 16, top_y + (banner_h + bh) // 2 + 8],
        radius=12,
        fill=banner_outline,
    )
    draw.text((w - pad_x - bw - 26, top_y + (banner_h - bh) // 2 - 2), page_badge, fill=(255, 255, 255), font=font_sub)

    # แถบชื่อ - วันที่
    meta_y = top_y + banner_h + int(h * 0.018)
    draw.text((pad_x, meta_y), f"ชื่อ - นามสกุล ____________________________________   วันที่ ____________   คะแนน _______", fill=(45, 55, 70), font=font_sub)
    draw.text((pad_x, meta_y + int(h * 0.027)), subtitle, fill=(85, 95, 110), font=font_sub)

    # พื้นที่กริดเต็มกรอบ
    grid_top = meta_y + int(h * 0.056)
    grid_bottom = h - int(h * 0.068)
    grid_w = (w - pad_x * 2)
    grid_h = grid_bottom - grid_top

    gap_x = max(12, int(grid_w * 0.022))
    gap_y = max(12, int(grid_h * 0.018))
    cell_w = (grid_w - gap_x * (bp.cols - 1)) / bp.cols
    cell_h = (grid_h - gap_y * (bp.rows - 1)) / bp.rows

    for idx, c in enumerate(cards):
        r, col = divmod(idx, bp.cols)
        x0 = int(pad_x + col * (cell_w + gap_x))
        y0 = int(grid_top + r * (cell_h + gap_y))
        x1 = int(x0 + cell_w)
        y1 = int(y0 + cell_h)

        if card_style == "การ์ดโค้ง":
            draw.rounded_rectangle([x0, y0, x1, y1], radius=16, outline=(55, 68, 86), width=3, fill=(255, 255, 255))
        elif card_style == "การ์ดประ":
            _draw_dashed_rect(draw, (x0, y0, x1, y1), fill=(80, 92, 110), width=2, dash=10, gap=6)
        else:
            draw.rectangle([x0, y0, x1, y1], outline=(110, 122, 138), width=2, fill=(255, 255, 255))

        draw.text((x0 + 12, y0 + 8), f"{c.qid}.", fill=accent_rgb, font=font_qid)

        if c.kind in ("ten_frame", "ten_frame_tf"):
            tf_w = min(int(cell_w * 0.86), int(cell_h * 0.56) * 2)
            tf_h = min(int(cell_h * 0.52), 170)
            tx0 = x0 + (int(cell_w) - tf_w) // 2
            ty0 = y0 + int(cell_h * 0.20)
            cw, ch = tf_w / 5.0, tf_h / 2.0
            for k in range(10):
                rr, cc = divmod(k, 5)
                cx0 = tx0 + cc * cw
                cy0 = ty0 + rr * ch
                draw.rectangle([cx0, cy0, cx0 + cw, cy0 + ch], outline=(40, 50, 65), width=2)
                if k < c.dots_count:
                    rad = min(cw, ch) * 0.30
                    cx, cy = cx0 + cw / 2.0, cy0 + ch / 2.0
                    draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=accent_rgb)
            if is_answer_key:
                f_ans = _load_font(max(18, int(cell_h * 0.14)), font_path)
                draw.text((x0 + 14, y1 - int(cell_h * 0.22)), f"เฉลย: {c.answer}", fill=(185, 30, 30), font=f_ans)
        elif "|" in c.detected_text:
            a_str, op, b_str = c.detected_text.split("|", 2)
            inner_h = (y1 - y0) - 24
            f_num = _fit_font(
                draw,
                "888",
                font_path,
                max_w=int(cell_w * 0.56),
                max_h=int(inner_h * 0.28),
                start_size=int(cell_h * 0.23),
                min_size=18,
            )
            f_op = _load_font(max(20, int(inner_h * 0.22)), font_path)
            f_ans = _fit_font(
                draw,
                c.answer or "8888",
                font_path,
                max_w=int(cell_w * 0.62),
                max_h=int(inner_h * 0.24),
                start_size=int(cell_h * 0.20),
                min_size=16,
            )

            right_x = x1 - int(cell_w * 0.14)
            y_top = y0 + int(cell_h * 0.12)
            y_bot = y0 + int(cell_h * 0.40)
            y_line = y0 + int(cell_h * 0.70)

            _draw_right_aligned(draw, a_str, right_x, y_top, f_num, (20, 26, 38))
            draw.text((x0 + int(cell_w * 0.16), y_bot + 2), op, fill=accent_rgb, font=f_op)
            _draw_right_aligned(draw, b_str, right_x, y_bot, f_num, (20, 26, 38))
            draw.line([(x0 + int(cell_w * 0.12), y_line), (x1 - int(cell_w * 0.08), y_line)], fill=(25, 32, 44), width=3)

            if is_answer_key and c.answer:
                _draw_right_aligned(draw, c.answer, right_x, y_line + 6, f_ans, (185, 28, 28))
        else:
            f_txt = _fit_font(draw, c.detected_text or "Solve", font_path, max_w=int(cell_w * 0.85), max_h=int(cell_h * 0.35), start_size=int(cell_h * 0.20))
            draw.text((x0 + 16, y0 + int(cell_h * 0.35)), c.detected_text, fill=(20, 26, 38), font=f_txt)
            if is_answer_key and c.answer:
                f_ans = _load_font(max(16, int(cell_h * 0.14)), font_path)
                draw.text((x0 + 16, y1 - int(cell_h * 0.22)), f"= {c.answer}", fill=(185, 28, 28), font=f_ans)

    # Footer
    footer_txt = "Happy Paws Learning  •  US Letter (8.5 × 11 in)"
    draw.text((pad_x, h - int(h * 0.044)), footer_txt, fill=(115, 125, 140), font=font_sub)

    return img


def render_clone_studio_page() -> None:
    st.subheader("Clone Studio (8.5×11\" Full-Frame Blueprint Generator)")
    st.caption(
        "วิเคราะห์โครงกริดจากภาพ แล้ววาดใหม่ทั้งหมดบนกระดาษ 8.5×11 นิ้ว เต็มกรอบ พร้อมกรอบและฟอนต์สวย"
    )

    col_ctrl, col_main = st.columns([1, 2.2], gap="large")

    with col_ctrl:
        uploaded = st.file_uploader("อัปโหลดภาพใบงานต้นฉบับ (ดูโครง)", type=["png", "jpg", "jpeg"])
        engine = st.radio("ตัววิเคราะห์โครง", ["Gemini Vision", "Local (No API)"], horizontal=True)
        model_name = st.selectbox("Gemini Model", MODEL_CANDIDATES, index=0, disabled=(engine != "Gemini Vision"))
        api_key_input = st.text_input("GEMINI_API_KEY (ถ้าไม่ตั้งใน Secrets)", type="password", disabled=(engine != "Gemini Vision"))

        title_default = st.session_state.get("clone_detected_title", "ชุดแบบฝึกคณิตศาสตร์")
        title = st.text_input("หัวข้อใบงาน", value=title_default, key="clone_title_input")
        subtitle = st.text_input("คำสั่ง", value="คำชี้แจง: จงหาผลลัพธ์ให้ถูกต้อง")

        st.markdown("---")
        dpi_choice = st.selectbox("ความละเอียด 8.5×11 นิ้ว", ["200 DPI (1700×2200)", "300 DPI (2550×3300)"], index=0)
        page_size = (2550, 3300) if "300 DPI" in dpi_choice else (1700, 2200)

        font_choice = st.selectbox("ฟอนต์", list(_FONT_PRESETS.keys()), index=0)
        frame_style = st.selectbox("กรอบหน้า", ["กรอบคู่คลาสสิก", "กรอบประน่ารัก", "กรอบมุมโค้ง"])
        card_style = st.selectbox("กรอบการ์ด", ["การ์ดโค้ง", "การ์ดประ", "สี่เหลี่ยมคม"])
        accent_hex = st.color_picker("สีธีมกรอบ/หัวข้อ", value="#1E3A5F")

        override_cols = st.selectbox("จำนวนคอลัมน์", [0, 1, 2, 3, 4, 5], format_func=lambda x: "อัตโนมัติตามภาพ" if x == 0 else f"{x} คอลัมน์")
        override_rows = st.selectbox("จำนวนแถว", [0, 2, 3, 4, 5, 6, 8], format_func=lambda x: "อัตโนมัติตามภาพ" if x == 0 else f"{x} แถว")
        math_style = st.selectbox("ชุดโจทย์ที่สร้าง", ["คูณ 2 หลัก × 1 หลัก", "บวก 2 หลัก", "ลบ 2 หลัก", "สูตรคูณ 2–12"])

        num_pages = st.slider("จำนวนหน้า (สูงสุด 100)", min_value=1, max_value=100, value=5)
        seed = st.number_input("Seed สุ่มโจทย์", min_value=1, max_value=999999, value=42)
        show_debug = st.checkbox("แสดงกรอบที่ตรวจพบ (แท็บ Verify)", value=True)
        run_detect = st.button("1. วิเคราะห์โครงภาพ", type="primary", use_container_width=True)

        st.markdown("---")
        preset = st.selectbox("Preset โครงด่วน", ["ไม่ทับ", "Ten Frame (True/False)", "Clock Read", "Picture Count", "Math Grid (10 ข้อ)"])
        preset_count = st.number_input("จำนวนข้อต่อหน้า", min_value=2, max_value=20, value=10)
        apply_preset = st.button("ใช้ Preset นี้แทน", use_container_width=True)

    if uploaded is None:
        st.info("อัปโหลดภาพใบงานต้นฉบับเพื่อดึงโครงสร้างก่อนครับ")
        return

    raw_bytes = uploaded.getvalue()
    file_sig = hashlib.md5(raw_bytes).hexdigest()

    if run_detect or st.session_state.get("clone_file_sig") != file_sig or "clone_cards" not in st.session_state:
        if engine == "Gemini Vision":
            with st.spinner("กำลังวิเคราะห์โครงใบงาน..."):
                det, status_msg = analyze_with_gemini(raw_bytes, api_key=api_key_input, preferred_model=model_name)
            if det is not None and det.cards:
                st.session_state["clone_status"] = status_msg
            else:
                det = analyze_worksheet_image(raw_bytes, default_kind="auto")
                st.session_state["clone_status"] = f"Fallback Local: {status_msg}"
        else:
            det = analyze_worksheet_image(raw_bytes, default_kind="auto")
            st.session_state["clone_status"] = "Local analyzer"

        st.session_state["clone_file_sig"] = file_sig
        st.session_state["clone_raw_bytes"] = raw_bytes
        st.session_state["clone_cards"] = det.cards
        st.session_state["clone_warnings"] = det.warnings
        st.session_state["clone_detected_title"] = det.detected_title
        st.session_state.pop("clone_zip_bytes", None)

    if apply_preset and preset != "ไม่ทับ":
        st.session_state["clone_cards"] = _preset_cards(preset, int(preset_count))
        st.session_state["clone_status"] = f"Preset: {preset}"
        st.session_state.pop("clone_zip_bytes", None)
        st.rerun()

    cards: List[QuestionCard] = st.session_state["clone_cards"]
    bp = _cards_to_blueprint(cards, page_size=page_size, override_cols=int(override_cols), override_rows=int(override_rows))
    font_path = _resolve_font_path(font_choice)
    accent_rgb = _hex_to_rgb(accent_hex)

    status_text = st.session_state.get("clone_status", "")
    if status_text:
        st.caption(f"สถานะ: {status_text}  |  ฟอนต์: {os.path.basename(font_path) if font_path else 'default'}")

    m1, m2, m3 = st.columns(3)
    m1.metric("โครงกริด", f"{bp.rows} × {bp.cols}")
    m2.metric("ขนาดหน้า", "8.5×11\"")
    m3.metric("จำนวนข้อ/หน้า", bp.card_count)

    with col_main:
        tab_verify, tab_inspect, tab_export = st.tabs(["Verify Detection", "Card Inspector", "Clean Preview & Export"])

        with tab_verify:
            if show_debug and cards:
                st.image(render_overlay_debug_image(raw_bytes, cards), caption="โครงกรอบที่ตรวจพบ", use_container_width=True)
            else:
                st.image(raw_bytes, caption="ภาพต้นฉบับ", use_container_width=True)

        with tab_inspect:
            rows = [{"qid": c.qid, "kind": c.kind, "has_tf": c.has_tf, "answer": c.answer} for c in cards]
            edited = st.data_editor(rows, num_rows="dynamic", use_container_width=True, key=f"card_editor_{file_sig[:8]}_{len(cards)}")
            if st.button("บันทึกการแก้รายข้อ"):
                rec_rows = _editor_to_rows(edited)
                updated: List[QuestionCard] = []
                for i, r in enumerate(rec_rows):
                    orig = cards[i] if i < len(cards) else cards[-1]
                    qid = int(r.get("qid", i + 1))
                    kind = str(r.get("kind", orig.kind))
                    has_tf = bool(r.get("has_tf", orig.has_tf))
                    updated.append(
                        QuestionCard(
                            qid=qid,
                            card_bbox=orig.card_bbox,
                            kind=kind,
                            visual_bbox=orig.visual_bbox,
                            dots_count=orig.dots_count,
                            shown_value=orig.shown_value,
                            detected_text=orig.detected_text,
                            has_tf=has_tf,
                            options=["True", "False"] if has_tf else [],
                            answer=str(r.get("answer", orig.answer)),
                            confidence=1.0,
                            debug_label="",
                        )
                    )
                if updated:
                    st.session_state["clone_cards"] = updated
                    st.session_state.pop("clone_zip_bytes", None)
                    st.success("บันทึกโครงแล้ว")
                    st.rerun()

        with tab_export:
            qa_issues = validate_cards_qa(cards, expected_count=len(cards))
            if qa_issues:
                st.caption("หมายเหตุโครง: " + " | ".join(qa_issues))

            p1_cards = _generate_problems_for_blueprint(bp, seed=int(seed), page_num=1, math_style=math_style)
            preview_page = _render_us_letter_page(
                bp=bp,
                cards=p1_cards,
                title=title,
                subtitle=subtitle,
                page_num=1,
                total_pages=int(num_pages),
                is_answer_key=False,
                frame_style=frame_style,
                card_style=card_style,
                accent_rgb=accent_rgb,
                font_path=font_path,
            )
            st.image(preview_page, caption="ตัวอย่างหน้า 1 (8.5×11\" เต็มกรอบ)", use_container_width=True)

            col_gen, col_dl = st.columns([1.4, 1.0])
            with col_gen:
                gen_clicked = st.button("2. สร้างแพ็ก ZIP (สูงสุด 100 หน้า)", type="primary", use_container_width=True, key="clone_build_zip_btn")
            if gen_clicked:
                with st.spinner("กำลังสร้างใบงาน + เฉลย 8.5×11\"..."):
                    work_pages, ans_pages = [], []
                    for p in range(1, int(num_pages) + 1):
                        p_cards = _generate_problems_for_blueprint(bp, seed=int(seed), page_num=p, math_style=math_style)
                        work_pages.append(
                            _render_us_letter_page(
                                bp=bp, cards=p_cards, title=title, subtitle=subtitle,
                                page_num=p, total_pages=int(num_pages), is_answer_key=False,
                                frame_style=frame_style, card_style=card_style, accent_rgb=accent_rgb, font_path=font_path,
                            )
                        )
                        ans_pages.append(
                            _render_us_letter_page(
                                bp=bp, cards=p_cards, title=title, subtitle=subtitle,
                                page_num=p, total_pages=int(num_pages), is_answer_key=True,
                                frame_style=frame_style, card_style=card_style, accent_rgb=accent_rgb, font_path=font_path,
                            )
                        )
                    st.session_state["clone_zip_bytes"] = build_pack_zip(work_pages, ans_pages, base_name="happy_paws_letter_pack")

            zip_bytes = st.session_state.get("clone_zip_bytes")
            with col_dl:
                if zip_bytes:
                    st.download_button("ดาวน์โหลด ZIP แพ็กใบงาน", data=zip_bytes, file_name="happy_paws_letter_pack.zip", mime="application/zip", use_container_width=True)
                else:
                    st.button("ดาวน์โหลด ZIP แพ็กใบงาน", disabled=True, use_container_width=True, key="clone_dl_disabled")
