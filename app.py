"""
app.py
Happy Paws Learning — Worksheet Factory (Classic Template Edition)
กลับไปใช้เทมเพลตเดิม (worksheet.html / answer_key.html / cover_1x1.html)
โดยไม่พึ่ง templates/worksheet_pro.html หรือ batch_100_engine.py
"""
from pathlib import Path
from typing import List
import streamlit as st
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

from models import LayoutConfig, MetaConfig, ThemeConfig, WorksheetContext
from pack_exporter import build_tpt_pack_zip
import generators

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def _template_env() -> Environment:
    return Environment(loader=FileSystemLoader(str(Path("templates"))))


def render_pdf(template_name: str, ctx_json: str) -> bytes:
    env = _template_env()
    tmpl = env.get_template(template_name)
    data = WorksheetContext.model_validate_json(ctx_json)
    html_str = tmpl.render(ctx=data, **data.model_dump())
    return HTML(string=html_str, base_url=".").write_pdf()


def pdf_to_png(pdf_bytes: bytes, dpi: int = 130) -> List[bytes]:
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

avail_topics = list(getattr(generators, "GENERATOR_MAP", {}).keys()) or ["Addition"]

col_ctrl, col_prev = st.columns([1.0, 1.35], gap="large")

with col_ctrl:
    store_name = st.text_input("Store Name", value="Happy Paws Learning")
    grade = st.selectbox("Grade Level", ["K", "1", "2", "3", "4", "5"], index=1)
    difficulty = st.selectbox("Difficulty", ["Mild", "Standard", "Challenge"], index=1)
    topics = st.multiselect("Topics", avail_topics, default=avail_topics[:1])
    variants = st.slider("Variants per Topic", 1, 5, 2)
    n_problems = st.selectbox("Problems per Sheet", [10, 12, 16, 20], index=0)
    use_visual = st.checkbox("Include Visuals", value=True)
    seed_base = st.number_input("Base Seed", min_value=1, value=20261221, step=1)

    preview_btn = st.button("Refresh Preview", use_container_width=True)
    build_btn = st.button("Build Complete TPT Pack ZIP", type="primary", use_container_width=True)

chosen_topics = topics or [avail_topics[0]]
preview_topic = chosen_topics[0]
preview_probs = generators.generate(
    topic=preview_topic,
    n=int(n_problems),
    level=grade,
    use_visual=use_visual,
    difficulty=difficulty,
    seed=int(seed_base),
)
preview_ctx = WorksheetContext(
    problems=[p.__dict__ if hasattr(p, "__dict__") else p for p in preview_probs],
    theme=ThemeConfig(),
    layout=LayoutConfig(),
    meta=MetaConfig(title=preview_topic, badge=f"Grade {grade}"),
)

with col_prev:
    st.subheader("Live Preview (Classic Template)")
    if preview_btn or True:
        prev_pdf = render_pdf("worksheet.html", preview_ctx.model_dump_json())
        prev_imgs = pdf_to_png(prev_pdf, dpi=125)
        if prev_imgs:
            st.image(prev_imgs[0], caption=f"{preview_topic} · Grade {grade}", use_container_width=True)

if build_btn:
    items = []
    for idx_t, t in enumerate(chosen_topics):
        for v in range(1, variants + 1):
            probs = generators.generate(
                topic=t,
                n=int(n_problems),
                level=grade,
                use_visual=use_visual,
                difficulty=difficulty,
                seed=int(seed_base) + idx_t * 100 + v,
            )
            ctx = WorksheetContext(
                problems=[p.__dict__ if hasattr(p, "__dict__") else p for p in probs],
                theme=ThemeConfig(),
                layout=LayoutConfig(),
                meta=MetaConfig(title=t, badge=f"Grade {grade}"),
            )
            items.append({"topic": t, "variant": v, "ctx": ctx})

    with st.spinner("Building Complete TPT Pack ZIP..."):
        zip_bytes = build_tpt_pack_zip(
            items=items,
            render_pdf_fn=render_pdf,
            pdf_to_png_fn=pdf_to_png,
            store_name=store_name,
            grade=grade,
            difficulty=difficulty,
            topics=chosen_topics,
            variants_per_topic=variants,
            problems_per_sheet=int(n_problems),
        )

    st.success("TPT Pack ZIP is ready.")
    st.download_button(
        label="Download Complete TPT Pack ZIP",
        data=zip_bytes,
        file_name=f"tpt_complete_pack_grade{grade.lower()}.zip",
        mime="application/zip",
        use_container_width=True,
    )
