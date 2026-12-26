from __future__ import annotations

import hashlib
import io
import os
import random
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont
import streamlit as st

from card_pipeline import (
    QuestionCard,
    analyze_worksheet_image,
    build_pack_zip,
    generate_regenerated_cards,
    render_clean_page_image,
    render_overlay_debug_image,
    validate_cards_qa,
)
from gemini_vision_analyzer import MODEL_CANDIDATES, analyze_with_gemini

_FONT_CANDIDATES = [
    "assets/fonts/NotoSansThai-Bold.ttf",
    "assets/fonts/Sarabun-Bold.ttf",
    "fonts/NotoSansThai-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansThai-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _load_font(size: int) -> ImageFont.ImageFont:
    for p in _FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _editor_to_rows(edited: Any) -> List[Dict[str, Any]]:
    if isinstance(edited, list):
        return edited
    if hasattr(edited, "to_dict"):
        return list(edited.to_dict(orient="records"))
    return []


def _preset_cards(preset: str, count: int = 10) -> List[QuestionCard]:
    cols = 2
    rows = max(1, (count + 1) // cols)
    cards: List[QuestionCard] = []
    for i in range(count):
        r, c = divmod(i, cols)
        x0 = 0.05 + c * 0.475
        y0 = 0.18 + r * (0.76 / rows)
        bbox = (x0, y0, x0 + 0.455, y0 + (0.74 / rows))
        if preset == "Ten Frame (True/False)":
            kind, ans, dots, shown, has_tf = "ten_frame_tf", "True", 5, 5, True
        elif preset == "Clock Read":
            kind, ans, dots, shown, has_tf = "clock_read", "3:00", 0, 0, False
        elif preset == "Picture Count":
            kind, ans, dots, shown, has_tf = "picture_count", "5", 5, 5, False
        else:
            kind, ans, dots, shown, has_tf = "math_card", "", 0, 0, False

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


def _regenerate_faithful_cards(
    base_cards: List[QuestionCard],
    seed: int,
    page_num: int = 1,
) -> List[QuestionCard]:
    """สร้างโจทย์ใหม่ตั้งแต่หน้า 1 โดยคงตำแหน่งกรอบและชนิดข้อเดิม."""
    rng = random.Random(int(seed) * 1009 + int(page_num) * 97)
    try:
        regen = generate_regenerated_cards(base_cards, seed=int(seed) + int(page_num) * 100)
    except Exception:
        regen = base_cards

    out: List[QuestionCard] = []
    for i, orig in enumerate(base_cards):
        src = regen[i] if i < len(regen) else orig
        kind = (orig.kind or "math_card").strip()
        has_tf = bool(orig.has_tf or kind.endswith("_tf"))

        dots = int(getattr(src, "dots_count", orig.dots_count) or 0)
        shown = int(getattr(src, "shown_value", orig.shown_value) or 0)
        answer = str(getattr(src, "answer", orig.answer) or "").strip()
        detected_text = str(getattr(src, "detected_text", orig.detected_text) or "").strip()

        if kind in ("ten_frame", "ten_frame_tf", "picture_count"):
            dots = rng.randint(1, 10)
            if has_tf:
                is_true = rng.choice([True, False])
                shown = dots if is_true else rng.choice([n for n in range(1, 11) if n != dots])
                answer = "True" if is_true else "False"
            else:
                shown = dots
                answer = str(dots)
        elif kind in ("clock_read", "clock_draw"):
            hr = rng.randint(1, 12)
            mn = rng.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55])
            answer = f"{hr}:{mn:02d}"
            detected_text = f"Clock {answer}"
        else:
            # สุ่มโจทย์คูณ 2 หลัก x 1 หลัก ให้เข้ากับใบงานแบบฝึกคูณ และไม่ซ้ำชุดเดิม
            a = rng.randint(12, 99)
            b = rng.randint(2, 9)
            detected_text = f"{a} x {b}"
            answer = str(a * b)

        out.append(
            QuestionCard(
                qid=orig.qid,
                card_bbox=orig.card_bbox,
                kind=kind,
                visual_bbox=orig.visual_bbox or orig.card_bbox,
                dots_count=max(0, min(20, dots)),
                shown_value=max(0, min(20, shown)),
                detected_text=detected_text,
                has_tf=has_tf,
                options=["True", "False"] if has_tf else orig.options,
                answer=answer,
                confidence=orig.confidence,
                debug_label=f"#{orig.qid} {kind}",
            )
        )
    return out


def _render_visual_clone_page(
    raw_bytes: bytes,
    cards: List[QuestionCard],
    page_num: int,
    is_answer_key: bool,
    vertical_math: bool = True,
) -> Image.Image:
    """ใช้ภาพต้นฉบับเป็นฐาน รักษาขอบ/การ์ตูน/กรอบเดิม แล้วแทนที่เฉพาะตัวเลขในแต่ละการ์ด."""
    base = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    w, h = base.size
    canvas = base.copy()
    draw = ImageDraw.Draw(canvas)

    font_num = _load_font(max(22, int(w * 0.032)))
    font_op = _load_font(max(18, int(w * 0.024)))
    font_ans = _load_font(max(20, int(w * 0.028)))

    for c in cards:
        x0, y0, x1, y1 = c.card_bbox
        px0 = int(max(0.0, min(1.0, x0)) * w)
        py0 = int(max(0.0, min(1.0, y0)) * h)
        px1 = int(max(0.0, min(1.0, x1)) * w)
        py1 = int(max(0.0, min(1.0, y1)) * h)
        if px1 <= px0 + 24 or py1 <= py0 + 24:
            continue

        # ลบเฉพาะพื้นที่ตัวเลขด้านในกรอบ (เว้นขอบห่วง/กรอบการ์ด)
        pad_x = int((px1 - px0) * 0.16)
        pad_y = int((py1 - py0) * 0.10)
        ix0, iy0 = px0 + pad_x, py0 + pad_y
        ix1, iy1 = px1 - pad_x, py1 - pad_y
        if ix1 > ix0 and iy1 > iy0:
            draw.rectangle([ix0, iy0, ix1, iy1], fill=(255, 255, 255))

        txt = (c.detected_text or "").replace("×", "x")
        parts = [p.strip() for p in txt.split("x")] if "x" in txt else []
        if vertical_math and len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            top_n, bot_n = parts[0], parts[1]
            cx = (px0 + px1) // 2
            top_y = py0 + int((py1 - py0) * 0.14)
            bot_y = py0 + int((py1 - py0) * 0.44)
            line_y = py0 + int((py1 - py0) * 0.68)

            draw.text((cx + int((px1 - px0) * 0.05), top_y), top_n, fill=(15, 15, 15), font=font_num)
            draw.text((px0 + int((px1 - px0) * 0.58), bot_y), "×", fill=(15, 15, 15), font=font_op)
            draw.text((cx + int((px1 - px0) * 0.14), bot_y), bot_n, fill=(15, 15, 15), font=font_num)
            draw.line(
                [(px0 + int((px1 - px0) * 0.22), line_y), (px1 - int((px1 - px0) * 0.18), line_y)],
                fill=(25, 25, 25),
                width=3,
            )
            if is_answer_key and c.answer:
                draw.text(
                    (cx + int((px1 - px0) * 0.04), line_y + 8),
                    c.answer,
                    fill=(180, 25, 25),
                    font=font_ans,
                )
        else:
            draw.text((px0 + 18, py0 + 24), txt[:30], fill=(15, 15, 15), font=font_num)
            if is_answer_key and c.answer:
                draw.text((px0 + 18, py1 - 44), f"= {c.answer}", fill=(180, 25, 25), font=font_ans)

    # ป้ายชุด/หน้าเล็กๆ มุมบนขวาแบบไม่ทับหัวการ์ตูน
    badge = f"Key #{page_num}" if is_answer_key else f"#{page_num}"
    draw.text((w - 130, 18), badge, fill=(40, 40, 40), font=font_ans)
    return canvas


def _render_page(
    raw_bytes: bytes,
    cards: List[QuestionCard],
    title: str,
    subtitle: str,
    page_num: int,
    is_answer_key: bool,
    clone_mode: str,
    vertical_math: bool,
) -> Image.Image:
    if clone_mode == "Visual Clone (คงภาพต้นฉบับ)":
        return _render_visual_clone_page(
            raw_bytes=raw_bytes,
            cards=cards,
            page_num=page_num,
            is_answer_key=is_answer_key,
            vertical_math=vertical_math,
        )
    return render_clean_page_image(
        cards,
        title=title,
        subtitle=subtitle,
        page_num=page_num,
        is_answer_key=is_answer_key,
    )


def render_clone_studio_page() -> None:
    st.subheader("Clone Studio (Gemini Vision + Instant Preset Fallback)")
    st.caption(
        "ใช้ Gemini Vision วิเคราะห์โครงใบงาน แล้วสร้างหน้าใหม่โดยคงภาพ/กรอบต้นฉบับ "
        "(ไม่พิมพ์ป้าย [math_card] ลงในใบงาน)"
    )

    col_ctrl, col_main = st.columns([1, 2.2], gap="large")

    with col_ctrl:
        uploaded = st.file_uploader("อัปโหลดภาพใบงานต้นฉบับ", type=["png", "jpg", "jpeg"])
        engine = st.radio("ตัววิเคราะห์", ["Gemini Vision", "Local (No API)"], horizontal=True)
        model_name = st.selectbox(
            "Gemini Model",
            MODEL_CANDIDATES,
            index=0,
            disabled=(engine != "Gemini Vision"),
        )
        api_key_input = st.text_input(
            "GEMINI_API_KEY (ถ้าไม่ตั้งใน Secrets)",
            type="password",
            disabled=(engine != "Gemini Vision"),
        )
        title_default = st.session_state.get("clone_detected_title", "Worksheet Pack")
        title = st.text_input("หัวข้อใบงาน", value=title_default, key="clone_title_input")
        subtitle = st.text_input("คำสั่ง", value="Directions: Complete each problem carefully.")
        clone_mode = st.radio(
            "โหมดสร้างหน้า",
            ["Visual Clone (คงภาพต้นฉบับ)", "Pipeline Clean"],
            index=0,
        )
        vertical_math = st.checkbox("จัดโจทย์คูณแบบตั้ง (แนวตั้ง)", value=True)
        num_pages = st.slider("จำนวนหน้า (สูงสุด 100)", min_value=1, max_value=100, value=5)
        seed = st.number_input("Seed สุ่มโจทย์", min_value=1, max_value=999999, value=42)
        show_debug = st.checkbox("แสดงกรอบที่ตรวจพบ (Debug)", value=True)
        run_detect = st.button("1. วิเคราะห์ภาพ", type="primary", use_container_width=True)

        st.markdown("---")
        preset = st.selectbox(
            "ล็อก Preset เอง (ทางลัด)",
            [
                "ไม่ทับ",
                "Ten Frame (True/False)",
                "Clock Read",
                "Picture Count",
                "Math Grid (10 ข้อ)",
            ],
        )
        preset_count = st.number_input("จำนวนข้อต่อหน้า", min_value=2, max_value=20, value=10)
        apply_preset = st.button("ใช้ Preset นี้แทน", use_container_width=True)

    if uploaded is None:
        st.info("อัปโหลดภาพใบงานต้นฉบับก่อนครับ")
        return

    raw_bytes = uploaded.getvalue()
    file_sig = hashlib.md5(raw_bytes).hexdigest()

    if run_detect or st.session_state.get("clone_file_sig") != file_sig or "clone_cards" not in st.session_state:
        if engine == "Gemini Vision":
            with st.spinner("กำลังให้ Gemini วิเคราะห์ใบงาน..."):
                det, status_msg = analyze_with_gemini(
                    raw_bytes,
                    api_key=api_key_input,
                    preferred_model=model_name,
                )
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
        st.session_state["clone_meta"] = {
            "size": f"{det.page_size[0]}x{det.page_size[1]}",
            "layout": det.detected_layout,
            "count": len(det.cards),
        }
        st.session_state.pop("clone_zip_bytes", None)

    if apply_preset and preset != "ไม่ทับ":
        cards_new = _preset_cards(preset, int(preset_count))
        st.session_state["clone_cards"] = cards_new
        st.session_state["clone_status"] = f"Preset: {preset}"
        st.session_state["clone_meta"] = {
            "size": st.session_state.get("clone_meta", {}).get("size", "-"),
            "layout": preset,
            "count": len(cards_new),
        }
        st.session_state.pop("clone_zip_bytes", None)
        st.rerun()

    cards: List[QuestionCard] = st.session_state["clone_cards"]
    meta = st.session_state.get("clone_meta", {})
    status_text = st.session_state.get("clone_status", "")
    if status_text:
        st.caption(f"สถานะ: {status_text}")

    m1, m2, m3 = st.columns(3)
    m1.metric("ขนาดภาพ", meta.get("size", "-"))
    m2.metric("โครงสร้าง", meta.get("layout", "-"))
    m3.metric("จำนวนการ์ด", len(cards))

    for w in st.session_state.get("clone_warnings", []):
        st.warning(w)

    with col_main:
        tab_verify, tab_inspect, tab_export = st.tabs(
            ["Verify Detection", "Card Inspector", "Clean Preview & Export"]
        )

        with tab_verify:
            if show_debug and cards:
                st.image(
                    render_overlay_debug_image(raw_bytes, cards),
                    caption="กรอบที่ตรวจพบ",
                    use_container_width=True,
                )
            else:
                st.image(raw_bytes, caption="ภาพต้นฉบับ", use_container_width=True)

        with tab_inspect:
            rows = [
                {
                    "qid": c.qid,
                    "kind": c.kind,
                    "detected": c.detected_text,
                    "dots": c.dots_count,
                    "shown": c.shown_value,
                    "has_tf": c.has_tf,
                    "answer": c.answer,
                }
                for c in cards
            ]
            edited = st.data_editor(
                rows,
                num_rows="dynamic",
                use_container_width=True,
                key=f"card_editor_{file_sig[:8]}_{len(cards)}",
            )
            if st.button("บันทึกการแก้รายข้อ"):
                rec_rows = _editor_to_rows(edited)
                updated: List[QuestionCard] = []
                for i, r in enumerate(rec_rows):
                    orig = cards[i] if i < len(cards) else cards[-1]
                    dots = max(0, min(20, int(r.get("dots", orig.dots_count))))
                    shown = max(0, min(20, int(r.get("shown", orig.shown_value))))
                    has_tf = bool(r.get("has_tf", orig.has_tf))
                    qid = int(r.get("qid", i + 1))
                    kind = str(r.get("kind", orig.kind))
                    updated.append(
                        QuestionCard(
                            qid=qid,
                            card_bbox=orig.card_bbox,
                            kind=kind,
                            visual_bbox=orig.visual_bbox,
                            dots_count=dots,
                            shown_value=shown,
                            detected_text=str(r.get("detected", orig.detected_text)),
                            has_tf=has_tf,
                            options=["True", "False"] if has_tf else [],
                            answer=str(r.get("answer", orig.answer)),
                            confidence=1.0,
                            debug_label=f"#{qid} {kind}",
                        )
                    )
                if updated:
                    st.session_state["clone_cards"] = updated
                    st.session_state.pop("clone_zip_bytes", None)
                    st.success("บันทึกการแก้ไขแล้ว")
                    st.rerun()

        with tab_export:
            qa_issues = validate_cards_qa(cards, expected_count=len(cards))
            if qa_issues:
                st.warning("QA Gate แจ้งเตือน (ยังคงสร้างต่อได้): " + " | ".join(qa_issues))

            preview_cards = _regenerate_faithful_cards(cards, seed=int(seed), page_num=1)
            preview_page = _render_page(
                raw_bytes=raw_bytes,
                cards=preview_cards,
                title=title,
                subtitle=subtitle,
                page_num=1,
                is_answer_key=False,
                clone_mode=clone_mode,
                vertical_math=vertical_math,
            )
            st.image(
                preview_page,
                caption="ตัวอย่างหน้า 1 (โคลนจากภาพต้นฉบับ ไม่มีป้าย debug)",
                use_container_width=True,
            )

            col_gen, col_dl = st.columns([1.4, 1.0])
            with col_gen:
                gen_clicked = st.button(
                    "2. สร้างแพ็ก ZIP (สูงสุด 100 หน้า)",
                    type="primary",
                    use_container_width=True,
                    key="clone_build_zip_btn",
                )
            if gen_clicked:
                with st.spinner("กำลังสร้าง PDF ใบงาน + เฉลย..."):
                    work_pages = []
                    ans_pages = []
                    for p in range(1, int(num_pages) + 1):
                        p_cards = _regenerate_faithful_cards(cards, seed=int(seed), page_num=p)
                        work_pages.append(
                            _render_page(
                                raw_bytes=raw_bytes,
                                cards=p_cards,
                                title=title,
                                subtitle=subtitle,
                                page_num=p,
                                is_answer_key=False,
                                clone_mode=clone_mode,
                                vertical_math=vertical_math,
                            )
                        )
                        ans_pages.append(
                            _render_page(
                                raw_bytes=raw_bytes,
                                cards=p_cards,
                                title=title,
                                subtitle=subtitle,
                                page_num=p,
                                is_answer_key=True,
                                clone_mode=clone_mode,
                                vertical_math=vertical_math,
                            )
                        )
                    st.session_state["clone_zip_bytes"] = build_pack_zip(
                        work_pages,
                        ans_pages,
                        base_name="happy_paws_cloned_pack",
                    )

            zip_bytes = st.session_state.get("clone_zip_bytes")
            with col_dl:
                if zip_bytes:
                    st.download_button(
                        label="ดาวน์โหลด ZIP แพ็กใบงาน",
                        data=zip_bytes,
                        file_name="happy_paws_cloned_pack.zip",
                        mime="application/zip",
                        use_container_width=True,
                    )
                else:
                    st.button(
                        "ดาวน์โหลด ZIP แพ็กใบงาน",
                        disabled=True,
                        use_container_width=True,
                        key="clone_dl_disabled",
                    )
