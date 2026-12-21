"""
app.py — Worksheet Factory (Apex Complete Studio)
Controls on top + Live QA Verifier + GitHub Stickers + One-Click TPT Pack ZIP (PDF + Cover 1:1 + Listing).
"""
import base64
import hashlib
import io
import json
import zipfile
from typing import List, Optional

import streamlit as st
from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod

import generators
from github_storage import GitHubStorage, url_to_data_uri
from models import LayoutConfig, MetaConfig, ThemeConfig, WorksheetContext
from pack_exporter import build_tpt_pack_zip
from qa_verifier import verify_problems
from tpt_copywriter import build_tpt_listing

st.set_page_config(page_title="📝 Worksheet Factory — Apex Studio", page_icon="📝", layout="wide")

THEMES = {
    "Classic Blue":  ThemeConfig(primary="#2c5aa0", accent_bg="#e8f0fb", text="#1a1a1a", font_family="Nunito"),
    "Forest Green":  ThemeConfig(primary="#2e7d4f", accent_bg="#e8f5ec", text="#1a1a1a", font_family="Nunito"),
    "Sunny Orange":  ThemeConfig(primary="#d97706", accent_bg="#fff4e6", text="#1a1a1a", font_family="Nunito"),
    "Berry Pink":    ThemeConfig(primary="#be185d", accent_bg="#fce7f3", text="#1a1a1a", font_family="Nunito"),
    "Royal Purple":  ThemeConfig(primary="#6d28d9", accent_bg="#ede9fe", text="#1a1a1a", font_family="Nunito"),
    "Comic Fun":     ThemeConfig(primary="#e11d48", accent_bg="#fff1f2", text="#1a1a1a", font_family="Comic Neue"),
    "Black & White": ThemeConfig(primary="#000000", accent_bg="#f4f4f4", text="#000000", font_family="Nunito"),
}

LAYOUTS = {
    "2 Columns (Recommended)": LayoutConfig(columns=2, gap=22, row_gap=16, font_size=12, work_space=0, show_visual=True, visual_align="left", max_svg_height=90, ak_columns=3),
    "3 Columns (Compact)":     LayoutConfig(columns=3, gap=18, row_gap=12, font_size=11, work_space=0, show_visual=True, visual_align="left", max_svg_height=75, ak_columns=4),
    "1 Column (Spacious)":     LayoutConfig(columns=1, gap=0, row_gap=26, font_size=13, work_space=20, show_visual=True, visual_align="center", max_svg_height=120, ak_columns=2),
}

GRADES = ["K", "1", "2", "3", "4", "5"]
DIFFICULTIES = ["Mild", "Standard", "Challenge"]
TOPICS = list(generators.GENERATOR_MAP.keys())

DIRECTIONS = {
    "Addition":         "Add to find the sum. Write your answer on the blank.",
    "Subtraction":      "Subtract to find the difference. Write your answer on the blank.",
    "Multiplication":   "Find each product. Write your answer on the blank.",
    "Division":         "Find each quotient. Write your answer on the blank.",
    "Mixed Operations": "Solve each problem. Write your answer on the blank.",
    "Missing Addends":  "Find the missing number to make each equation true.",
    "Word Problems":    "Read each problem carefully. Show your work and write your answer.",
    "Fractions":        "Identify, compare, or add the fractions shown.",
    "Decimals":         "Add or subtract the decimals. Line up the decimal points carefully.",
    "Percentages":      "Find each percentage shown.",
    "Area & Perimeter": "Find the area or perimeter of each rectangle.",
    "Telling Time":     "Look at each clock. Write the time shown.",
    "Place Value":      "Count the base-ten blocks. Write the number shown.",
}

env = Environment(loader=FileSystemLoader("templates"), autoescape=select_autoescape(["html", "xml"]))


@st.cache_data(show_spinner=False)
def render_pdf(template_name: str, ctx_json: str) -> bytes:
    ctx = json.loads(ctx_json)
    html = env.get_template(template_name).render(**ctx)
    return HTML(string=html, base_url=".").write_pdf()


def pdf_all_pages_png(pdf_bytes: bytes, dpi: int = 110) -> List[bytes]:
    doc = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
    try:
        return [page.get_pixmap(dpi=dpi).tobytes("png") for page in doc]
    finally:
        doc.close()


def pdf_page_count(pdf_bytes: bytes) -> int:
    doc = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
    try:
        return doc.page_count
    finally:
        doc.close()


def build_context(topic: str, grade: str, difficulty: str, theme_name: str, layout_name: str, n_problems: int, use_visual: bool, variant: int, sticker_uri: Optional[str], store_name: str, preview_watermark: bool) -> WorksheetContext:
    seed_str = f"{topic}|{grade}|{difficulty}|{variant}|{n_problems}"
    seed = int(hashlib.md5(seed_str.encode()).hexdigest()[:8], 16)
    problems = generators.generate(topic, n_problems, grade, use_visual=use_visual, difficulty=difficulty, seed=seed)
    return WorksheetContext(
        problems=[p.__dict__ for p in problems],
        theme=THEMES[theme_name],
        layout=LAYOUTS[layout_name],
        meta=MetaConfig(
            title=topic,
            subtitle=f"Grade {grade} · Math Practice · Variant #{variant:02d}",
            badge=f"Grade {grade}",
            difficulty_label=difficulty,
            directions=DIRECTIONS.get(topic, "Solve each problem."),
            footer_left=f"© {store_name} · Personal & Classroom Use Only",
            footer_right="worksheet-factory.streamlit.app",
            show_student_info=True,
            header_sticker_uri=sticker_uri,
            watermark_text="PREVIEW SAMPLE" if preview_watermark else None,
        ),
    )


st.title("📝 Worksheet Factory — Apex Studio")
st.caption("K–5 Math Worksheet Generator with Automated QA Verifier, 1:1 TPT Cover & Ready-to-Sell Batch Packs.")

st.markdown("##### ⚙️ Settings")
c1, c2, c3, c4, c5, c6, c7 = st.columns([2.0, 0.9, 1.1, 1.4, 1.7, 1.0, 0.9])

with c1:
    topic = st.selectbox("📚 Topic", TOPICS, key="topic")
with c2:
    grade = st.selectbox("🎓 Grade", GRADES, index=2, key="grade")
with c3:
    difficulty = st.selectbox("⚡ Mode", DIFFICULTIES, index=1, key="difficulty")
with c4:
    theme_name = st.selectbox("🎨 Theme", list(THEMES.keys()), key="theme")
with c5:
    layout_name = st.selectbox("📐 Layout", list(LAYOUTS.keys()), key="layout")
with c6:
    n_problems = st.number_input("🔢 Items", min_value=5, max_value=40, value=20, step=1, key="n_problems")
with c7:
    use_visual = st.checkbox("🖼️ Visuals", value=True, key="use_visual")

st.session_state.setdefault("variant", 1)


def _bump_variant():
    st.session_state.variant += 1


d1, d2, d3, d4 = st.columns([1.1, 1.0, 1.5, 3.4])
with d1:
    st.button("🎲 New Set", on_click=_bump_variant, use_container_width=True)
with d2:
    st.number_input("Variant #", min_value=1, max_value=9999, step=1, key="variant")
with d3:
    store_name = st.text_input("🏷️ Store Name", value="Happy Paws Learning")
with d4:
    preview_watermark = st.checkbox("💧 Add 'PREVIEW SAMPLE' watermark to PDFs", value=False)

sticker_uri: Optional[str] = None
with st.expander("🧩 GitHub Sticker Asset (Optional)"):
    gh_token = st.secrets.get("GITHUB_TOKEN", "") if hasattr(st, "secrets") else ""
    gh_repo = st.secrets.get("GITHUB_REPO", "") if hasattr(st, "secrets") else ""
    if gh_token and gh_repo:
        storage = GitHubStorage(token=gh_token, repo=gh_repo)
        cats = storage.list_categories()
        if cats:
            sc1, sc2 = st.columns(2)
            cat = sc1.selectbox("Category", cats)
            imgs = storage.list_images(cat)
            if imgs:
                chosen = sc2.selectbox("Sticker", imgs, format_func=lambda x: x["name"])
                if chosen.get("download_url"):
                    sticker_uri = url_to_data_uri(chosen["download_url"])
    else:
        uploaded_sticker = st.file_uploader("Or upload local sticker (PNG/SVG/WEBP)", type=["png", "jpg", "jpeg", "svg", "webp"])
        if uploaded_sticker:
            mime = uploaded_sticker.type or "image/png"
            sticker_uri = f"data:{mime};base64,{base64.b64encode(uploaded_sticker.getvalue()).decode()}"

ctx = build_context(
    topic=topic, grade=grade, difficulty=difficulty, theme_name=theme_name,
    layout_name=layout_name, n_problems=int(n_problems), use_visual=use_visual,
    variant=int(st.session_state.variant), sticker_uri=sticker_uri,
    store_name=store_name.strip() or "Happy Paws Learning", preview_watermark=preview_watermark,
)

ctx_json = ctx.model_dump_json()
worksheet_pdf = render_pdf("worksheet.html", ctx_json)
answer_pdf = render_pdf("answer_key.html", ctx_json)

layout_qa = generators.layout_qa_report([generators.Problem(**p.model_dump()) for p in ctx.problems], ctx.layout.columns)
math_qa = verify_problems([p.model_dump() for p in ctx.problems])
n_pages = pdf_page_count(worksheet_pdf)

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Pages", n_pages)
m2.metric("Layout Score", f"{layout_qa['score']}/100")
m3.metric("Density", layout_qa["status"])
m4.metric("Math QA", "PASS" if math_qa["passed"] else f"{math_qa['error_count']} ERR")
m5.metric("Problems", len(ctx.problems))

if not math_qa["passed"]:
    st.error(f"Math QA พบข้อผิดพลาด {math_qa['error_count']} จุด: {math_qa['errors']}")
elif math_qa["warning_count"] > 0:
    st.warning(f"Math QA คำเตือน {math_qa['warning_count']} จุด: {math_qa['warnings']}")

if layout_qa["status"] == "Dense / Overflow Risk" or n_pages > 1:
    st.warning(f"{layout_qa['note']} — แนะนำลดจำนวนข้อ, เปลี่ยนเป็น 3 Columns หรือลดขนาด SVG")

left, right = st.columns([2.2, 1])

with left:
    st.subheader("👁️ Multi-Page Preview")
    pages_png = pdf_all_pages_png(worksheet_pdf, dpi=115)
    selected_page = st.selectbox("Page", list(range(1, len(pages_png) + 1)), format_func=lambda x: f"Page {x}")
    st.image(pages_png[selected_page - 1], use_container_width=True)

with right:
    st.subheader("⬇️ Single Export")
    safe_topic = topic.lower().replace(" ", "_")
    base = f"{safe_topic}_grade{grade}_{difficulty.lower()}_v{st.session_state.variant:02d}"

    st.download_button("📄 Worksheet PDF", data=worksheet_pdf, file_name=f"{base}_worksheet.pdf", mime="application/pdf", use_container_width=True)
    st.download_button("🔑 Answer Key PDF", data=answer_pdf, file_name=f"{base}_answer_key.pdf", mime="application/pdf", use_container_width=True)

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"Worksheets/{base}_worksheet.pdf", worksheet_pdf)
        zf.writestr(f"Answer_Keys/{base}_answer_key.pdf", answer_pdf)
        zf.writestr("Thumbnails/page_1.png", pages_png[0])
    st.download_button("📦 Bundle (ZIP)", data=zip_buf.getvalue(), file_name=f"{base}_bundle.zip", mime="application/zip", use_container_width=True)

st.markdown("---")
st.subheader("🚀 TPT Complete Pack Studio (PDF + Answer Key + 1:1 Cover + QA + Listing)")
batch_topics = st.multiselect("Select topics for bundle", TOPICS, default=[topic])
batch_variants = st.slider("Variants per topic", min_value=1, max_value=5, value=2)

if batch_topics:
    with st.expander("📝 Preview TPT Listing Text"):
        st.text_area(
            "TPT Listing",
            value=build_tpt_listing(store_name.strip() or "Happy Paws Learning", grade, difficulty, batch_topics, batch_variants, int(n_problems)),
            height=220,
        )

if st.button("⚡ Build Complete TPT Pack ZIP", use_container_width=True) and batch_topics:
    items = []
    for t in batch_topics:
        for v in range(1, batch_variants + 1):
            b_ctx = build_context(
                topic=t, grade=grade, difficulty=difficulty, theme_name=theme_name,
                layout_name=layout_name, n_problems=int(n_problems), use_visual=use_visual,
                variant=v, sticker_uri=sticker_uri, store_name=store_name.strip() or "Happy Paws Learning",
                preview_watermark=preview_watermark,
            )
            items.append({"topic": t, "variant": v, "ctx": b_ctx})

    with st.spinner("Building PDFs, 1:1 Cover, QA Report & Listing..."):
        pack_zip = build_tpt_pack_zip(
            items=items,
            render_pdf_fn=render_pdf,
            pdf_to_png_fn=pdf_all_pages_png,
            store_name=store_name.strip() or "Happy Paws Learning",
            grade=grade,
            difficulty=difficulty,
            topics=batch_topics,
            variants_per_topic=batch_variants,
            problems_per_sheet=int(n_problems),
        )
    st.success(f"สร้างแพ็กสำเร็จ! รวม {len(items)} ชุด พร้อมปก 1:1, `qa_report.json` และ `TPT_Listing.txt`")
    st.download_button("📥 Download Complete TPT Pack (ZIP)", data=pack_zip, file_name=f"tpt_complete_pack_grade{grade}.zip", mime="application/zip", use_container_width=True)
