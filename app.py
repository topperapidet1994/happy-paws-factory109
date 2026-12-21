"""
app.py
Happy Paws Learning — Worksheet Factory (Classic Template + Full-Page Engine)
- เต็มหน้า 8.5x11 นิ้ว ไม่มีที่ว่างโล่ง
- Grade K: หัวข้อ 20pt, โจทย์ 18pt, ภาพใหญ่สมวัย
- 10 Topics/ชั้น x 10 Sub-formats/Topic
- Dropdown 10-100 หน้า (ห้ามซ้ำในหน้าเดียวกันเด็ดขาด)
- เลือกกรอบ + ฟอนต์แบบเรียลไทม์
- โหมดประหยัดหมึก (Ink-Saver B&W)
"""
from pathlib import Path
from typing import Any, Dict, List
import streamlit as st
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

from curriculum_v2 import (
    BORDER_STYLES,
    FONT_OPTIONS,
    SUBFORMATS,
    get_grade_spec,
    get_grade_topics,
)
from engine_v2 import generate_full_pages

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


def _build_full_sheet_html(
    pages: List[Dict[str, Any]],
    store_name: str,
    font_family: str,
    border_name: str,
    ink_saver_bw: bool,
    include_ak: bool,
) -> str:
    bcfg = BORDER_STYLES.get(border_name, BORDER_STYLES["Classic Double"])
    primary = "#000000" if ink_saver_bw else "#1e3a8a"
    accent = "#000000" if ink_saver_bw else "#334155"
    card_bg = "#ffffff" if ink_saver_bw else "#f8fafc"
    dot_fill = "#000000" if ink_saver_bw else "#1e3a8a"

    page_blocks: List[str] = []
    for p in pages:
        probs = p["problems"]
        rows_html: List[str] = []
        for i in range(0, len(probs), 2):
            pair = [probs[i], probs[i + 1] if i + 1 < len(probs) else None]
            tds: List[str] = []
            for item in pair:
                if item is None:
                    tds.append("<td class='cell empty'></td>")
                    continue
                kind = item["kind"]
                if kind == "ten_frame":
                    scale = float(item.get("scale", 1.0))
                    cell_px = int(20 * scale)
                    dot_px = int(13 * scale)
                    cnt = int(item["count"])
                    frames_html = ""
                    for f in range(int(item.get("frames", 1))):
                        trs = ""
                        for r in range(2):
                            cells = ""
                            for c in range(5):
                                idx = f * 10 + r * 5 + c
                                dot = (
                                    f"<span style='display:inline-block;width:{dot_px}px;height:{dot_px}px;"
                                    f"border-radius:50%;background:{dot_fill};'></span>"
                                    if idx < cnt else ""
                                )
                                cells += (
                                    f"<td style='width:{cell_px}px;height:{cell_px}px;"
                                    f"border:1.5px solid {primary};text-align:center;'>{dot}</td>"
                                )
                            trs += f"<tr>{cells}</tr>"
                        frames_html += f"<table style='border-collapse:collapse;margin:4px auto;'>{trs}</table>"
                    body_html = f"{frames_html}<div style='text-align:center;margin-top:4px;'>Answer: ______</div>"
                elif kind == "number_line":
                    max_nl = int(item.get("max_nl", 10))
                    ticks = "".join(f"<td>{k}</td>" for k in range(max_nl + 1))
                    body_html = (
                        f"<div style='font-weight:700;margin-bottom:6px;'>{item['question']}</div>"
                        f"<div style='border-top:2px solid {primary};margin-top:8px;'></div>"
                        f"<table style='width:100%;table-layout:fixed;border-collapse:collapse;"
                        f"font-size:8pt;text-align:center;color:{primary};'><tr>{ticks}</tr></table>"
                    )
                else:
                    body_html = f"<div style='font-weight:700;line-height:1.35;'>{item['question']}</div>"

                tds.append(
                    f"<td class='cell' style='height:{p['min_row_height_px']}px;background:{card_bg};'>"
                    f"<div class='qnum'>{item['num']}.</div>"
                    f"<div style='font-size:{p['question_pt']}pt;color:{primary};'>{body_html}</div>"
                    f"</td>"
                )
            rows_html.append(f"<tr>{''.join(tds)}</tr>")

        page_blocks.append(
            f"""
            <div class="sheet">
              <table class="hdr">
                <tr>
                  <td>
                    <div class="title" style="font-size:{p['title_pt']}pt;color:{primary};">{p['topic']}</div>
                    <div class="sub" style="color:{accent};">Grade {p['grade']} · Set {p['page_num']}</div>
                  </td>
                  <td class="score">Score: ____ / {len(probs)}</td>
                </tr>
              </table>
              <table class="meta">
                <tr>
                  <td>Name: ___________________________</td>
                  <td style="text-align:right;">Date: ____________</td>
                </tr>
              </table>
              <table class="grid">{''.join(rows_html)}</table>
              <table class="foot">
                <tr>
                  <td>{store_name}</td>
                  <td style="text-align:right;">Page {p['page_num']} of {len(pages)}</td>
                </tr>
              </table>
            </div>
            """
        )

    ak_html = ""
    if include_ak:
        ak_sections: List[str] = []
        for p in pages:
            cells = "".join(
                f"<td><strong>{pr['num']}.</strong> {pr['answer']}</td>"
                for pr in p["problems"]
            )
            ak_sections.append(
                f"<div style='font-weight:700;margin-top:8px;color:{primary};'>"
                f"Set {p['page_num']} — {p['topic']}</div>"
                f"<table class='ak'><tr>{cells}</tr></table>"
            )
        ak_html = (
            f"<div class='sheet' style='page-break-before:always;'>"
            f"<div class='title' style='font-size:20pt;color:{primary};'>Answer Key</div>"
            f"{''.join(ak_sections)}</div>"
        )

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><style>
  @page {{ size: 8.5in 11in; margin: 0.35in; }}
  body {{
    margin: 0;
    font-family: "{font_family}", "Comic Neue", Arial, sans-serif;
    color: {primary};
    background: #ffffff;
  }}
  .sheet {{
    width: 7.8in;
    height: 10.3in;
    border: {bcfg['width']} {bcfg['style']} {primary};
    border-radius: {bcfg['radius']};
    padding: 10px 12px;
    box-sizing: border-box;
    page-break-after: always;
    position: relative;
  }}
  .sheet:last-child {{ page-break-after: auto; }}
  .hdr {{ width: 100%; border-bottom: 2px solid {primary}; padding-bottom: 4px; margin-bottom: 6px; }}
  .title {{ font-weight: 800; line-height: 1.1; }}
  .sub {{ font-size: 9.5pt; }}
  .score {{ text-align: right; vertical-align: top; font-weight: 700; font-size: 10.5pt; }}
  .meta {{ width: 100%; font-size: 10pt; margin-bottom: 6px; }}
  .grid {{ width: 100%; border-collapse: separate; border-spacing: 8px 6px; }}
  .cell {{
    width: 50%;
    vertical-align: top;
    border: 1.4px solid {primary};
    border-radius: 8px;
    padding: 6px 9px;
    box-sizing: border-box;
  }}
  .qnum {{ font-size: 9.5pt; font-weight: 800; color: {accent}; margin-bottom: 2px; }}
  .foot {{
    position: absolute; left: 12px; right: 12px; bottom: 8px;
    width: calc(100% - 24px); border-top: 1px solid {accent};
    padding-top: 3px; font-size: 8.5pt; color: {accent};
  }}
  .ak td {{ border: 1px solid {accent}; padding: 3px 6px; font-size: 8.8pt; display: inline-block; margin: 2px; }}
</style></head><body>{''.join(page_blocks)}{ak_html}</body></html>"""


def _pdf_page1_png(pdf_bytes: bytes, dpi: int = 125) -> bytes:
    doc = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
    try:
        return doc[0].get_pixmap(dpi=dpi).tobytes("png")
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


st.set_page_config(page_title="Happy Paws Learning — Worksheet Factory", layout="wide")
st.title("Happy Paws Learning — Worksheet Factory")

tab_studio, tab_zip = st.tabs(["Full-Page Studio (10–100 Pages)", "TPT Complete Pack ZIP"])

with tab_studio:
    col_ctrl, col_prev = st.columns([1.0, 1.35], gap="large")

    with col_ctrl:
        grade = st.selectbox("Grade Level", ["Pre-K", "K", "1", "2", "3", "4", "5"], index=1)
        spec = get_grade_spec(grade)
        st.caption(
            f"Grade {grade}: Title **{spec.title_pt}pt** · Question **{spec.question_pt}pt** · "
            f"**{spec.problems_per_page} problems/page** · Visual Scale **{spec.visual_scale}x**"
        )

        topics_all = get_grade_topics(grade)
        topic_mode = st.radio("Topics", ["All 10 Topics", "Pick Specific"], horizontal=True)
        selected_topics = topics_all if topic_mode == "All 10 Topics" else st.multiselect(
            "Select Topics", topics_all, default=topics_all[:3]
        )

        selected_sfs = st.multiselect(
            "Sub-formats (10 Distinct Styles)",
            options=SUBFORMATS,
            default=SUBFORMATS,
        )

        total_pages = st.selectbox("Pages Dropdown", list(range(10, 101, 10)), index=0)
        font_family = st.selectbox("Live Font", FONT_OPTIONS, index=0)
        border_name = st.selectbox("Page Border", list(BORDER_STYLES.keys()), index=0)
        ink_saver_bw = st.checkbox("Ink-Saver B&W Mode (All Black & White)", value=True)
        include_ak = st.checkbox("Include Answer Key at End", value=True)
        store_name = st.text_input("Store Name", value="Happy Paws Learning")
        seed = st.number_input("Seed", min_value=1, value=20261221, step=1)

        build_pdf_btn = st.button(f"Generate {total_pages}-Page PDF", type="primary", use_container_width=True)

    with col_prev:
        st.subheader("Live Preview (Exact Export Match)")
        preview_pages = generate_full_pages(
            grade=grade,
            topics=selected_topics or topics_all,
            subformats=selected_sfs or SUBFORMATS,
            total_pages=1,
            seed=int(seed),
        )
        prev_html = _build_full_sheet_html(
            pages=preview_pages,
            store_name=store_name,
            font_family=font_family,
            border_name=border_name,
            ink_saver_bw=ink_saver_bw,
            include_ak=False,
        )
        prev_pdf = HTML(string=prev_html, base_url=".").write_pdf()
        st.image(_pdf_page1_png(prev_pdf, dpi=125), use_container_width=True)

    if build_pdf_btn:
        with st.spinner(f"Building {total_pages} unique full pages..."):
            pages_data = generate_full_pages(
                grade=grade,
                topics=selected_topics or topics_all,
                subformats=selected_sfs or SUBFORMATS,
                total_pages=int(total_pages),
                seed=int(seed),
            )
            full_html = _build_full_sheet_html(
                pages=pages_data,
                store_name=store_name,
                font_family=font_family,
                border_name=border_name,
                ink_saver_bw=ink_saver_bw,
                include_ak=include_ak,
            )
            full_pdf = HTML(string=full_html, base_url=".").write_pdf()

        st.success(f"Ready: {total_pages} pages")
        st.download_button(
            label=f"Download {total_pages}-Page PDF",
            data=full_pdf,
            file_name=f"happy_paws_g{grade.lower()}_{total_pages}p_seed{int(seed)}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

with tab_zip:
    if not _HAS_LEGACY_PACK:
        st.info("Legacy TPT ZIP exporter modules are not detected in this deployment.")
    else:
        pack_grade = st.selectbox("Pack Grade", ["K", "1", "2", "3", "4", "5"], index=1, key="z_grade")
        pack_diff = st.selectbox("Difficulty", ["Mild", "Standard", "Challenge"], index=1, key="z_diff")
        avail_topics = list(getattr(_legacy_generators, "GENERATOR_MAP", {}).keys()) or ["Addition"]
        pack_topics = st.multiselect("Topics", avail_topics, default=avail_topics[:1], key="z_topics")
        variants = st.slider("Variants per Topic", 1, 5, 2, key="z_var")
        n_probs = st.selectbox("Problems per Sheet", [10, 12, 16, 20], index=0, key="z_n")
        pack_store = st.text_input("Store Name", value="Happy Paws Learning", key="z_store")

        if st.button("Build Complete TPT Pack ZIP", type="primary", key="z_btn"):
            items = []
            chosen = pack_topics or avail_topics[:1]
            for idx_t, t in enumerate(chosen):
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

            with st.spinner("Building ZIP..."):
                zip_bytes = build_tpt_pack_zip(
                    items=items,
                    render_pdf_fn=_legacy_render_pdf,
                    pdf_to_png_fn=_legacy_pdf_to_png,
                    store_name=pack_store,
                    grade=pack_grade,
                    difficulty=pack_diff,
                    topics=chosen,
                    variants_per_topic=variants,
                    problems_per_sheet=int(n_probs),
                )

            st.success("ZIP Ready")
            st.download_button(
                label="Download TPT Pack ZIP",
                data=zip_bytes,
                file_name=f"tpt_complete_pack_grade{pack_grade.lower()}.zip",
                mime="application/zip",
                use_container_width=True,
            )
