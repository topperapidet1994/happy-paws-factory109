"""
app.py
Happy Paws Learning — Unified Worksheet Factory (Single-App Edition)
รวม Batch 10-100 Studio, พรีวิวสด, เฉลยท้ายเล่ม และ TPT Pack ZIP ไว้ในหน้าเดียว
"""
from pathlib import Path
from typing import List
import streamlit as st
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

from batch_100_engine import generate_batch_pages
from grade_curriculum import get_sub_formats, get_topics, get_typography

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod

try:
    from models import LayoutConfig, MetaConfig, ThemeConfig, WorksheetContext
    from pack_exporter import build_tpt_pack_zip
    import generators as _legacy_generators

    _HAS_LEGACY_PACK = True
except Exception:
    _HAS_LEGACY_PACK = False


def _render_batch_pdf(
    pages_data: List[dict],
    grade: str,
    store_name: str,
    include_answer_key: bool,
) -> bytes:
    template_dir = Path("templates")
    env = Environment(loader=FileSystemLoader(str(template_dir)))
    tmpl = env.get_template("worksheet_pro.html")
    html_str = tmpl.render(
        pages=pages_data,
        grade=grade,
        store_name=store_name,
        include_answer_key=include_answer_key,
    )
    return HTML(string=html_str, base_url=".").write_pdf()


def _pdf_page1_png(pdf_bytes: bytes, dpi: int = 120) -> bytes:
    doc = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
    try:
        pix = doc[0].get_pixmap(dpi=dpi)
        return pix.tobytes("png")
    finally:
        doc.close()


def _legacy_render_pdf(template_name: str, ctx_json: str) -> bytes:
    env = Environment(loader=FileSystemLoader(str(Path("templates"))))
    tmpl = env.get_template(template_name)
    data = WorksheetContext.model_validate_json(ctx_json)
    html_str = tmpl.render(ctx=data, **data.model_dump())
    return HTML(string=html_str, base_url=".").write_pdf()


def _legacy_pdf_to_png(pdf_bytes: bytes, dpi: int = 130) -> List[bytes]:
    doc = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
    try:
        return [page.get_pixmap(dpi=dpi).tobytes("png") for page in doc]
    finally:
        doc.close()


st.set_page_config(
    page_title="Happy Paws Learning — Worksheet Factory",
    layout="wide",
)

st.title("Happy Paws Learning — Worksheet Factory")

tab_batch, tab_pack = st.tabs(["Batch 10–100 Studio", "TPT Complete Pack ZIP"])

# =====================================================================
# TAB 1: รวมทุกอย่างในหน้าเดียว (ตั้งค่า + พรีวิว + สร้าง 10-100 หน้า)
# =====================================================================
with tab_batch:
    col_ctrl, col_prev = st.columns([1.05, 1.35], gap="large")

    with col_ctrl:
        grade = st.selectbox(
            "Grade Level",
            ["Pre-K", "K", "1", "2", "3", "4", "5"],
            index=1,
            key="unified_grade",
        )
        typo = get_typography(grade)
        st.caption(
            f"Typography: Title **{typo.title_pt}pt** · Question **{typo.question_pt}pt** · "
            f"**{typo.problems_per_page} problems/page**"
        )

        all_topics = get_topics(grade)
        topic_mode = st.radio(
            "Topics",
            ["All 10 Topics", "Select Specific"],
            horizontal=True,
            key="unified_topic_mode",
        )
        if topic_mode == "All 10 Topics":
            selected_topics = all_topics
        else:
            selected_topics = st.multiselect(
                "Choose Topics",
                all_topics,
                default=all_topics[:2],
                key="unified_topics",
            )

        all_sfs = get_sub_formats()
        sf_labels = {s["id"]: f"{s['id'].upper()}: {s['name']} ({s['desc']})" for s in all_sfs}
        selected_sfs = st.multiselect(
            "Sub-formats (10 Distinct Styles)",
            options=list(sf_labels.keys()),
            default=list(sf_labels.keys()),
            format_func=lambda k: sf_labels[k],
            key="unified_sfs",
        )

        total_pages = st.selectbox(
            "Batch Pages",
            list(range(10, 101, 10)),
            index=0,
            key="unified_pages",
        )
        seed = st.number_input(
            "Seed (New seed = brand-new problems)",
            min_value=1,
            value=20261221,
            step=1,
            key="unified_seed",
        )
        store_name = st.text_input(
            "Store Name",
            value="Happy Paws Learning",
            key="unified_store",
        )
        include_ak = st.checkbox(
            "Include Answer Key at End (Numbered from 1)",
            value=True,
            key="unified_ak",
        )

        generate_clicked = st.button(
            f"Generate {total_pages}-Page PDF",
            type="primary",
            use_container_width=True,
            key="unified_generate_btn",
        )

    with col_prev:
        st.subheader("Live Preview (Page 1)")
        preview_pages = generate_batch_pages(
            grade=grade,
            selected_topics=selected_topics or all_topics,
            selected_subformat_ids=selected_sfs or [s["id"] for s in all_sfs],
            total_pages=1,
            seed=int(seed),
        )
        preview_pdf = _render_batch_pdf(
            pages_data=preview_pages,
            grade=grade,
            store_name=store_name,
            include_answer_key=False,
        )
        st.image(
            _pdf_page1_png(preview_pdf, dpi=115),
            caption=f"Grade {grade} · {preview_pages[0]['topic']}",
            use_container_width=True,
        )

    if generate_clicked:
        with st.spinner(f"Generating {total_pages} unique pages..."):
            batch_pages = generate_batch_pages(
                grade=grade,
                selected_topics=selected_topics or all_topics,
                selected_subformat_ids=selected_sfs or [s["id"] for s in all_sfs],
                total_pages=int(total_pages),
                seed=int(seed),
            )
            pdf_bytes = _render_batch_pdf(
                pages_data=batch_pages,
                grade=grade,
                store_name=store_name,
                include_answer_key=include_ak,
            )

        st.success(f"Ready: {total_pages} pages" + (" + Answer Key" if include_ak else ""))
        st.download_button(
            label=f"Download PDF ({total_pages} Pages)",
            data=pdf_bytes,
            file_name=f"happy_paws_g{grade.lower()}_{total_pages}p_seed{int(seed)}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

# =====================================================================
# TAB 2: แพ็กขาย TPT แบบ ZIP (รวมอยู่ในแอปเดียวกัน)
# =====================================================================
with tab_pack:
    if not _HAS_LEGACY_PACK:
        st.info("Legacy TPT ZIP exporter modules are not detected in this deployment.")
    else:
        pack_grade = st.selectbox("Pack Grade", ["K", "1", "2", "3", "4", "5"], index=2, key="pack_grade")
        pack_diff = st.selectbox("Difficulty", ["Mild", "Standard", "Challenge"], index=1, key="pack_diff")
        avail_topics = list(getattr(_legacy_generators, "GENERATOR_MAP", {}).keys()) or ["Addition"]
        pack_topics = st.multiselect("Topics for ZIP", avail_topics, default=avail_topics[:1], key="pack_topics")
        variants = st.slider("Variants per Topic", 1, 5, 2, key="pack_variants")
        n_probs = st.selectbox("Problems per Sheet", [10, 12, 16, 20], index=0, key="pack_n_probs")
        pack_store = st.text_input("Store Name", value="Happy Paws Learning", key="pack_store")

        if st.button("Build Complete TPT Pack ZIP", type="primary", key="pack_btn"):
            items = []
            chosen_topics = pack_topics or avail_topics[:1]
            for idx_t, t in enumerate(chosen_topics):
                for v in range(1, variants + 1):
                    probs = _legacy_generators.generate(
                        topic=t,
                        n=int(n_probs),
                        level=pack_grade,
                        use_visual=True,
                        difficulty=pack_diff,
                        seed=1000 + idx_t * 100 + v,
                    )
                    ctx = WorksheetContext(
                        problems=[p.__dict__ if hasattr(p, "__dict__") else p for p in probs],
                        theme=ThemeConfig(),
                        layout=LayoutConfig(),
                        meta=MetaConfig(title=t, badge=f"Grade {pack_grade}"),
                    )
                    items.append({"topic": t, "variant": v, "ctx": ctx})

            with st.spinner("Building TPT Pack ZIP..."):
                zip_bytes = build_tpt_pack_zip(
                    items=items,
                    render_pdf_fn=_legacy_render_pdf,
                    pdf_to_png_fn=_legacy_pdf_to_png,
                    store_name=pack_store,
                    grade=pack_grade,
                    difficulty=pack_diff,
                    topics=chosen_topics,
                    variants_per_topic=variants,
                    problems_per_sheet=int(n_probs),
                )

            st.success("TPT Pack ZIP is ready.")
            st.download_button(
                label="Download TPT Pack ZIP",
                data=zip_bytes,
                file_name=f"tpt_complete_pack_grade{pack_grade.lower()}.zip",
                mime="application/zip",
                use_container_width=True,
            )
