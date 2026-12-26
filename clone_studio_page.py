from __future__ import annotations

import hashlib
from typing import Any, Dict, List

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


def render_clone_studio_page() -> None:
    st.subheader("Clone Studio (Gemini Vision + Instant Preset Fallback)")
    st.caption(
        "ใช้ Gemini Vision (ฟรี/auto-discover โมเดล) วิเคราะห์ใบงานก่อน "
        "หากไม่สำเร็จจะสลับไป Local/Preset อัตโนมัติ"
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
                st.error("QA Gate: " + " | ".join(qa_issues))
                st.info(
                    "สามารถกดปุ่มด้านล่างเพื่อซ่อมการ์ดอัตโนมัติ (Fallback Local) แล้วสร้างแพ็ก ZIP ต่อได้ทันที"
                )
                if st.button("ซ่อมการ์ดอัตโนมัติ & สร้างแพ็ก ZIP", type="primary", key="clone_fix_build_zip"):
                    cards_fixed = _preset_cards(
                        preset if preset != "ไม่ทับ" else "Math Grid (10 ข้อ)",
                        max(2, min(20, int(preset_count))),
                    )
                    st.session_state["clone_cards"] = cards_fixed
                    st.session_state["clone_status"] = "Auto-repaired Local Preset"
                    st.session_state.pop("clone_zip_bytes", None)
                    st.rerun()
                return

            preview_cards = generate_regenerated_cards(cards, seed=int(seed))
            preview_page = render_clean_page_image(
                preview_cards,
                title=title,
                subtitle=subtitle,
                page_num=1,
                is_answer_key=False,
            )
            st.image(
                preview_page,
                caption="ตัวอย่างหน้า 1 (สะอาด ไม่มีป้าย debug)",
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
                        p_cards = generate_regenerated_cards(cards, seed=int(seed) + p)
                        work_pages.append(
                            render_clean_page_image(
                                p_cards,
                                title=title,
                                subtitle=subtitle,
                                page_num=p,
                                is_answer_key=False,
                            )
                        )
                        ans_pages.append(
                            render_clean_page_image(
                                p_cards,
                                title=title,
                                subtitle=subtitle,
                                page_num=p,
                                is_answer_key=True,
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
