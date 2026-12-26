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


def _editor_to_rows(edited: Any) -> List[Dict[str, Any]]:
    if isinstance(edited, list):
        return edited
    if hasattr(edited, "to_dict"):
        return list(edited.to_dict(orient="records"))
    return []


def render_clone_studio_page() -> None:
    st.subheader("Clone Studio (Card-First, No-Overlay-Leak)")
    st.caption("แยกการตรวจจับ การแก้รายข้อ และหน้าส่งออก US Letter ออกจากกัน (ไม่ใช้ Gemini)")

    col_ctrl, col_main = st.columns([1, 2.2], gap="large")

    with col_ctrl:
        uploaded = st.file_uploader("อัปโหลดภาพใบงานต้นฉบับ", type=["png", "jpg", "jpeg"])
        title = st.text_input("หัวข้อใบงาน", value="Ten Frames (1-10)")
        subtitle = st.text_input("คำสั่ง", value="Directions: Count the dots in each ten frame.")
        num_pages = st.slider("จำนวนหน้า (สูงสุด 100)", min_value=1, max_value=100, value=5)
        seed = st.number_input("Seed สุ่มโจทย์", min_value=1, max_value=999999, value=42)
        show_debug = st.checkbox("แสดง Detection Overlay (Debug เท่านั้น)", value=False)
        run_detect = st.button("1. วิเคราะห์โครงสร้าง", type="primary", use_container_width=True)

    if uploaded is None:
        st.info("อัปโหลดภาพใบงานต้นฉบับเพื่อเริ่มตรวจจับการ์ด")
        return

    raw_bytes = uploaded.getvalue()
    file_sig = hashlib.md5(raw_bytes).hexdigest()

    if run_detect or st.session_state.get("clone_file_sig") != file_sig or "clone_cards" not in st.session_state:
        det = analyze_worksheet_image(raw_bytes, default_kind="ten_frame_tf")
        st.session_state["clone_file_sig"] = file_sig
        st.session_state["clone_cards"] = det.cards
        st.session_state["clone_warnings"] = det.warnings
        st.session_state.pop("clone_zip_bytes", None)

    cards: List[QuestionCard] = st.session_state["clone_cards"]
    for w in st.session_state.get("clone_warnings", []):
        st.warning(w)

    with col_main:
        tab_verify, tab_inspect, tab_export = st.tabs(
            ["Verify Detection", "Card Inspector", "Clean Preview & Export"]
        )

        with tab_verify:
            if show_debug:
                overlay_img = render_overlay_debug_image(raw_bytes, cards)
                st.image(overlay_img, caption="Debug Overlay (แสดงเฉพาะตอนเปิด)", use_container_width=True)
            else:
                st.image(raw_bytes, caption="ภาพต้นฉบับ (ปิด Overlay เพื่อไม่ให้ป้ายบัง)", use_container_width=True)

        with tab_inspect:
            rows = [
                {
                    "qid": c.qid,
                    "kind": c.kind,
                    "dots": c.dots_count,
                    "shown": c.shown_value,
                    "answer": c.answer,
                }
                for c in cards
            ]
            edited = st.data_editor(
                rows,
                num_rows="dynamic",
                use_container_width=True,
                key=f"card_editor_{file_sig[:8]}",
            )
            if st.button("บันทึกการแก้รายข้อ"):
                rec_rows = _editor_to_rows(edited)
                updated: List[QuestionCard] = []
                for i, r in enumerate(rec_rows):
                    orig = cards[i] if i < len(cards) else cards[-1]
                    dots = max(0, min(10, int(r.get("dots", orig.dots_count))))
                    shown = max(0, min(10, int(r.get("shown", orig.shown_value))))
                    ans = "True" if dots == shown else str(r.get("answer", orig.answer))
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
                            options=["True", "False"],
                            answer=ans,
                            debug_label=f"#{qid} {kind}",
                        )
                    )
                if updated:
                    st.session_state["clone_cards"] = updated
                    st.session_state.pop("clone_zip_bytes", None)
                    cards = updated
                    st.success("อัปเดตการ์ดเรียบร้อย")

        with tab_export:
            qa_issues = validate_cards_qa(cards, expected_count=len(cards))
            if qa_issues:
                st.error("QA Gate พบจุดที่ต้องแก้: " + " | ".join(qa_issues))
                return

            preview_cards = generate_regenerated_cards(cards, seed=int(seed))
            preview_page = render_clean_page_image(
                preview_cards,
                title=title,
                subtitle=subtitle,
                page_num=1,
                is_answer_key=False,
            )
            st.image(preview_page, caption="ตัวอย่างหน้า 1 (สะอาด ตรงตามโครงสร้าง)", use_container_width=True)

            if st.button("2. สร้างแพ็ก ZIP (สูงสุด 100 หน้า)", type="primary"):
                with st.spinner("กำลังสร้าง PDF ใบงาน + เฉลย..."):
                    work_pages = []
                    ans_pages = []
                    for p in range(1, int(num_pages) + 1):
                        p_cards = generate_regenerated_cards(cards, seed=int(seed) + p)
                        work_pages.append(
                            render_clean_page_image(
                                p_cards, title=title, subtitle=subtitle, page_num=p, is_answer_key=False
                            )
                        )
                        ans_pages.append(
                            render_clean_page_image(
                                p_cards, title=title, subtitle=subtitle, page_num=p, is_answer_key=True
                            )
                        )
                    st.session_state["clone_zip_bytes"] = build_pack_zip(
                        work_pages, ans_pages, base_name="happy_paws_ten_frames"
                    )

            if "clone_zip_bytes" in st.session_state:
                st.download_button(
                    label="ดาวน์โหลด ZIP แพ็กใบงาน",
                    data=st.session_state["clone_zip_bytes"],
                    file_name="happy_paws_ten_frames_pack.zip",
                    mime="application/zip",
                )
