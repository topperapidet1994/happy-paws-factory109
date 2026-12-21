"""
app.py — Worksheet Factory (Streamlit UI)
Controls on top of main (no sidebar).
"""
import hashlib
import io
import json
import zipfile
from typing import List

import streamlit as st
from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod

import generators

st.set_page_config(page_title="📝 Worksheet Factory", page_icon="📝", layout="wide")

THEMES = {
    "Classic Blue":  {"primary": "#2c5aa0", "accent_bg": "#e8f0fb", "text": "#1a1a1a", "font_family": "Nunito"},
    "Forest Green":  {"primary": "#2e7d4f", "accent_bg": "#e8f5ec", "text": "#1a1a1a", "font_family": "Nunito"},
    "Sunny Orange":  {"primary": "#d97706", "accent_bg": "#fff4e6", "text": "#1a1a1a", "font_family": "Nunito"},
    "Berry Pink":    {"primary": "#be185d", "accent_bg": "#fce7f3", "text": "#1a1a1a", "font_family": "Nunito"},
    "Royal Purple":  {"primary": "#6d28d9", "accent_bg": "#ede9fe", "text": "#1a1a1a", "font_family": "Nunito"},
    "Comic Fun":     {"primary": "#e11d48", "accent_bg": "#fff1f2", "text": "#1a1a1a", "font_family": "Comic Neue"},
    "Black & White": {"primary": "#000000", "accent_bg": "#f4f4f4", "text": "#000000", "font_family": "Nunito"},
}

LAYOUTS = {
    "2 Columns (Recommended)": {
        "columns": 2, "gap": 22, "row_gap": 16, "font_size": 12,
        "work_space": 0, "show_visual": True, "visual_align": "left",
        "max_svg_height": 90, "ak_columns": 3,
    },
    "3 Columns (Compact)": {
        "columns": 3, "gap": 18, "row_gap": 12, "font_size": 11,
        "work_space": 0, "show_visual": True, "visual_align": "left",
        "max_svg_height": 75, "ak_columns": 4,
    },
    "1 Column (Spacious)": {
        "columns": 1, "gap": 0, "row_gap": 26, "font_size": 13,
        "work_space": 20, "show_visual": True, "visual_align": "center",
        "max_svg_height": 120, "ak_columns": 2,
    },
}

GRADES = ["K", "1", "2", "3", "4", "5"]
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
    "Telling Time":     "Look at each clock. Write the time shown.",
    "Place Value":      "Count the base-ten blocks. Write the number shown.",
}

env = Environment(
    loader=FileSystemLoader("templates"),
    autoescape=select_autoescape(["html", "xml"]),
)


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


st.title("📝 Worksheet Factory")
st.caption("Generate K–5 worksheets + answer keys with deduplicated seeds and multi-page previews.")

st.markdown("##### ⚙️ Settings")
c1, c2, c3, c4, c5, c6 = st.columns([2.2, 1, 1.6, 1.9, 1.2, 1])

with c1:
    topic = st.selectbox("📚 Topic", TOPICS, key="topic")
with c2:
    grade = st.selectbox("🎓 Grade", GRADES, index=2, key="grade")
with c3:
    theme_name = st.selectbox("🎨 Theme", list(THEMES.keys()), key="theme")
with c4:
    layout_name = st.selectbox("📐 Layout", list(LAYOUTS.keys()), key="layout")
with c5:
    n_problems = st.number_input("🔢 Problems", min_value=5, max_value=40, value=20, step=1, key="n_problems")
with c6:
    use_visual = st.checkbox("🖼️ Visuals", value=True, key="use_visual")

st.session_state.setdefault("variant", 1)


def _bump_variant():
    st.session_state.variant = st.session_state.variant + 1


d1, d2, d3 = st.columns([1.2, 1.2, 4])
with d1:
    st.button("🎲 New Problems", on_click=_bump_variant, use_container_width=True)
with d2:
    st.number_input("Variant #", min_value=1, max_value=9999, step=1, key="variant")
with d3:
    st.caption(f"Variant **#{st.session_state.variant}** — changing Theme or Layout keeps the same questions.")

seed_str = f"{topic}|{grade}|{st.session_state.variant}|{n_problems}"
seed = int(hashlib.md5(seed_str.encode()).hexdigest()[:8], 16)

with st.spinner("Generating worksheet…"):
    problems = generators.generate(topic, int(n_problems), grade, use_visual, seed=seed)
    theme = THEMES[theme_name]
    layout = LAYOUTS[layout_name]

    ctx = {
        "problems": [p.__dict__ for p in problems],
        "theme": theme,
        "layout": layout,
        "meta": {
            "title": topic,
            "subtitle": f"Grade {grade} · Math Practice",
            "badge": f"Grade {grade}",
            "directions": DIRECTIONS.get(topic, "Solve each problem."),
            "footer_left": "© Your Store · Personal & Classroom Use Only",
            "footer_right": "worksheet-factory.streamlit.app",
            "show_student_info": True,
        },
    }

    ctx_json = json.dumps(ctx, ensure_ascii=False)
    worksheet_pdf = render_pdf("worksheet.html", ctx_json)
    answer_pdf = render_pdf("answer_key.html", ctx_json)

n_pages = pdf_page_count(worksheet_pdf)
if n_pages > 1:
    st.warning(f"Worksheet spans **{n_pages} pages**. Consider reducing problems, switching to 3 Columns, or lowering SVG height.")

st.info(f"**{topic}** · Grade **{grade}** · **{len(problems)}** problems · **{n_pages}** page(s) · Theme: **{theme_name}** · Layout: **{layout_name}**")

left, right = st.columns([2.2, 1])

with left:
    st.subheader("👁️ Preview")
    try:
        pages_png = pdf_all_pages_png(worksheet_pdf, dpi=110)
        selected_page = st.selectbox("Page", list(range(1, len(pages_png) + 1)), format_func=lambda x: f"Page {x}")
        st.image(pages_png[selected_page - 1], use_container_width=True)
    except Exception as e:
        st.warning(f"Preview unavailable: {e}")

with right:
    st.subheader("⬇️ Downloads")
    safe_topic = topic.lower().replace(" ", "_")
    base = f"{safe_topic}_grade{grade}_v{st.session_state.variant:02d}"

    st.download_button("📄 Worksheet PDF", data=worksheet_pdf, file_name=f"{base}_worksheet.pdf", mime="application/pdf", use_container_width=True)
    st.download_button("🔑 Answer Key PDF", data=answer_pdf, file_name=f"{base}_answer_key.pdf", mime="application/pdf", use_container_width=True)

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{base}_worksheet.pdf", worksheet_pdf)
        zf.writestr(f"{base}_answer_key.pdf", answer_pdf)
    st.download_button("📦 Both (ZIP)", data=zip_buf.getvalue(), file_name=f"{base}_bundle.zip", mime="application/zip", use_container_width=True)
    st.caption(f"Worksheet: {len(worksheet_pdf)//1024} KB · Answer key: {len(answer_pdf)//1024} KB")
