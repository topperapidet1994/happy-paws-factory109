"""
pages/1_Batch_100_Studio.py
หน้า Streamlit แยกสำหรับสร้างใบงาน 10-100 หน้าแบบแยกหลักสูตร K-5
วางไว้ในโฟลเดอร์ pages/ ของ repo happy-paws-factory109
"""
from pathlib import Path
import streamlit as st
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

from batch_100_engine import generate_batch_pages
from grade_curriculum import get_sub_formats, get_topics, get_typography

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def _render_pdf(pages_data, grade: str, store_name: str, include_answer_key: bool) -> bytes:
    env = Environment(loader=FileSystemLoader(str(Path("templates"))))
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


st.set_page_config(page_title="Batch 10-100 Studio", layout="wide")
st.title("Batch 10–100 Worksheet Studio")

col_ctrl, col_prev = st.columns([1.05, 1.35], gap="large")

with col_ctrl:
    grade = st.selectbox("Grade Level", ["Pre-K", "K", "1", "2", "3", "4", "5"], index=1)
    typo = get_typography(grade)
    st.caption(
        f"Auto Typography: Title **{typo.title_pt}pt** · Question **{typo.question_pt}pt** · "
        f"**{typo.problems_per_page} problems/page** (2 columns)"
    )

    all_topics = get_topics(grade)
    topic_mode = st.radio("Topic Mode", ["All 10 Topics", "Select Specific"], horizontal=True)
    if topic_mode == "All 10 Topics":
        selected_topics = all_topics
    else:
        selected_topics = st.multiselect("Pick Topics", all_topics, default=all_topics[:2])

    all_sfs = get_sub_formats()
    sf_labels = {s["id"]: f"{s['id'].upper()}: {s['name']} ({s['desc']})" for s in all_sfs}
    selected_sfs = st.multiselect(
        "Sub-formats (10 Distinct Styles)",
        options=list(sf_labels.keys()),
        default=list(sf_labels.keys()),
        format_func=lambda k: sf_labels[k],
    )

    total_pages = st.selectbox("Total Pages (Batch)", list(range(10, 101, 10)), index=0)
    seed = st.number_input("Seed (Change for brand-new sets)", min_value=1, value=20261221, step=1)
    store_name = st.text_input("Store Footer Name", value="Happy Paws Learning")
    include_ak = st.checkbox("Append Answer Key at End (Numbered from 1)", value=True)

    build_btn = st.button(f"Generate {total_pages}-Page PDF", type="primary", use_container_width=True)

with col_prev:
    st.subheader("Live Preview (Page 1)")
    prev_pages = generate_batch_pages(
        grade=grade,
        selected_topics=selected_topics or all_topics,
        selected_subformat_ids=selected_sfs or [s["id"] for s in all_sfs],
        total_pages=1,
        seed=int(seed),
    )
    prev_pdf = _render_pdf(prev_pages, grade=grade, store_name=store_name, include_answer_key=False)
    st.image(_pdf_page1_png(prev_pdf, dpi=115), caption=f"Preview matches exported PDF (Grade {grade})")

if build_btn:
    with st.spinner(f"Building {total_pages} unique pages..."):
        batch_pages = generate_batch_pages(
            grade=grade,
            selected_topics=selected_topics or all_topics,
            selected_subformat_ids=selected_sfs or [s["id"] for s in all_sfs],
            total_pages=int(total_pages),
            seed=int(seed),
        )
        full_pdf = _render_pdf(
            batch_pages,
            grade=grade,
            store_name=store_name,
            include_answer_key=include_ak,
        )
    st.success(f"Ready: {total_pages} unique worksheets" + (" + Answer Key" if include_ak else ""))
    st.download_button(
        label=f"Download {total_pages}-Page PDF (Grade {grade})",
        data=full_pdf,
        file_name=f"happy_paws_g{grade.lower()}_{total_pages}pages_seed{seed}.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
