"""
app.py
Happy Paws Learning — Worksheet Factory (Clean Full-Page + Overlay Answer Key)
"""
from typing import Any, Dict, List
import streamlit as st
from weasyprint import HTML

from answer_overlay import render_overlay_answer_key_pdf
from curriculum_v2 import (
    BORDER_STYLES,
    FONT_OPTIONS,
    SUBFORMATS,
    get_grade_spec,
    get_grade_topics,
)
from engine_v4 import generate_full_pages

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def _box_html(color: str, w: str = "54px", h: str = "28px") -> str:
    return (
        f"<span style='display:inline-block;min-width:{w};height:{h};"
        f"border:2px solid {color};border-radius:6px;vertical-align:middle;background:#ffffff;'></span>"
    )


def _ten_frame_svg(count: int, color: str, scale: float = 1.0) -> str:
    w = int(210 * min(scale, 1.25))
    h = int(84 * min(scale, 1.25))
    cell_w = w / 5.0
    cell_h = h / 2.0
    parts = [
        f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' style='display:block;margin:4px auto;'>",
        f"<rect x='1' y='1' width='{w-2}' height='{h-2}' fill='#ffffff' stroke='{color}' stroke-width='2'/>",
    ]
    for c in range(1, 5):
        x = c * cell_w
        parts.append(f"<line x1='{x:.1f}' y1='0' x2='{x:.1f}' y2='{h}' stroke='{color}' stroke-width='1.5'/>")
    parts.append(f"<line x1='0' y1='{cell_h:.1f}' x2='{w}' y2='{cell_h:.1f}' stroke='{color}' stroke-width='1.5'/>")
    r_dot = min(cell_w, cell_h) * 0.28
    for idx in range(min(count, 10)):
        r = idx // 5
        c = idx % 5
        cx = (c + 0.5) * cell_w
        cy = (r + 0.5) * cell_h
        parts.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='{r_dot:.1f}' fill='{color}'/>")
    parts.append("</svg>")
    return "".join(parts)


def _clock_svg(hour: int, minute: int, color: str) -> str:
    h_angle = (hour % 12) * 30 + minute * 0.5
    m_angle = minute * 6
    return (
        "<svg width='88' height='88' viewBox='0 0 100 100' style='display:block;margin:4px auto;'>"
        f"<circle cx='50' cy='50' r='44' fill='#ffffff' stroke='{color}' stroke-width='3'/>"
        f"<circle cx='50' cy='50' r='3.5' fill='{color}'/>"
        f"<line x1='50' y1='50' x2='50' y2='24' stroke='{color}' stroke-width='3.5' stroke-linecap='round' transform='rotate({h_angle:.1f} 50 50)'/>"
        f"<line x1='50' y1='50' x2='50' y2='14' stroke='{color}' stroke-width='2.2' stroke-linecap='round' transform='rotate({m_angle:.1f} 50 50)'/>"
        "</svg>"
    )


def _build_worksheet_html(
    pages: List[Dict[str, Any]],
    store_name: str,
    font_family: str,
    border_name: str,
    ink_saver_bw: bool,
) -> str:
    bcfg = BORDER_STYLES.get(border_name, BORDER_STYLES["Classic Double"])
    primary = "#000000" if ink_saver_bw else "#1e3a8a"
    muted = "#000000" if ink_saver_bw else "#475569"
    card_bg = "#ffffff" if ink_saver_bw else "#f8fafc"

    page_blocks: List[str] = []
    for p in pages:
        probs = p["problems"]
        rows = max(1, (len(probs) + 1) // 2)
        row_h_px = max(92, min(172, int(745 / rows)))

        tr_html: List[str] = []
        for i in range(0, len(probs), 2):
            pair = [probs[i], probs[i + 1] if i + 1 < len(probs) else None]
            tds: List[str] = []
            for item in pair:
                if item is None:
                    tds.append("<td class='cell' style='visibility:hidden;'></td>")
                    continue

                kind = item["kind"]
                if kind == "ten_frame":
                    svg = _ten_frame_svg(int(item.get("count", 1)), primary, float(item.get("scale", 1.0)))
                    body = (
                        f"<div class='q-sub'>{item['question']}</div>"
                        f"{svg}"
                        f"<div class='bottom-row'>Answer: {_box_html(primary, '54px', '26px')}</div>"
                    )
                elif kind == "clock":
                    svg = _clock_svg(int(item.get("clock_hour", 3)), int(item.get("clock_minute", 0)), primary)
                    body = (
                        f"<div class='q-sub'>{item['question']}</div>"
                        f"{svg}"
                        f"<div class='bottom-row'>Time: {_box_html(primary, '66px', '26px')}</div>"
                    )
                elif kind == "mcq":
                    opts = "".join(
                        f"<span class='opt-box'><strong>{o['letter']})</strong> {o['val']}</span>"
                        for o in item.get("options", [])
                    )
                    extra = ""
                    if "count" in item:
                        extra = _ten_frame_svg(int(item["count"]), primary, 0.85)
                    elif "clock_hour" in item:
                        extra = _clock_svg(int(item["clock_hour"]), int(item["clock_minute"]), primary)
                    body = (
                        f"<div class='q-main'>{item['question']}</div>"
                        f"{extra}"
                        f"<div class='bottom-row'>{opts}</div>"
                    )
                elif kind == "tf":
                    body = (
                        f"<div class='q-main'>{item['question']}</div>"
                        f"<div class='bottom-row'>"
                        f"<span class='tf-box'>[ ] True</span>"
                        f"<span class='tf-box'>[ ] False</span>"
                        f"</div>"
                    )
                elif kind == "cmp":
                    body = (
                        f"<div class='cmp-row'>"
                        f"<span>{item['left']}</span>"
                        f"{_box_html(primary, '44px', '34px')}"
                        f"<span>{item['right']}</span>"
                        f"</div>"
                    )
                elif kind == "word":
                    body = (
                        f"<div class='q-word'>{item['question']}</div>"
                        f"<div class='bottom-row'>Answer: {_box_html(primary, '60px', '28px')}</div>"
                    )
                else:
                    left = _box_html(primary) if item.get("left") == "box" else item.get("left", "")
                    right = _box_html(primary) if item.get("right") == "box" else item.get("right", "")
                    eq = _box_html(primary) if item.get("eq") == "box" else item.get("eq", "")
                    body = f"<div class='cmp-row'>{left} {item.get('op','+')} {right} = {eq}</div>"

                tds.append(
                    f"<td class='cell' style='height:{row_h_px}px;background:{card_bg};'>"
                    f"<div class='q-num'>{item['num']}.</div>"
                    f"<div class='q-body' style='font-size:{p['question_pt']}pt;'>{body}</div>"
                    f"</td>"
                )
            tr_html.append(f"<tr>{''.join(tds)}</tr>")

        page_blocks.append(
            f"""
            <section class="page">
              <table class="hdr">
                <tr>
                  <td>
                    <div class="title" style="font-size:{p['title_pt']}pt;">{p['topic']}</div>
                    <div class="sub">Grade {p['grade']} · Set {p['page_num']}</div>
                  </td>
                  <td class="score">Score: {_box_html(primary, '44px', '24px')} / {len(probs)}</td>
                </tr>
              </table>
              <table class="meta">
                <tr>
                  <td>Name: ____________________________</td>
                  <td style="text-align:right;">Date: _____________</td>
                </tr>
              </table>
              <table class="grid">{''.join(tr_html)}</table>
              <table class="foot">
                <tr>
                  <td>{store_name}</td>
                  <td style="text-align:right;">Page {p['page_num']} of {len(pages)}</td>
                </tr>
              </table>
            </section>
            """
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
  .page {{
    width: 7.8in;
    height: 10.3in;
    border: {bcfg['width']} {bcfg['style']} {primary};
    border-radius: {bcfg['radius']};
    padding: 10px 12px 26px 12px;
    box-sizing: border-box;
    page-break-after: always;
    position: relative;
  }}
  .page:last-child {{ page-break-after: auto; }}
  .hdr {{ width: 100%; border-bottom: 2px solid {primary}; padding-bottom: 4px; margin-bottom: 5px; }}
  .title {{ font-weight: 800; line-height: 1.1; }}
  .sub {{ font-size: 9.5pt; color: {muted}; }}
  .score {{ text-align: right; vertical-align: middle; font-weight: 700; font-size: 10pt; }}
  .meta {{ width: 100%; font-size: 10pt; margin-bottom: 6px; }}
  .grid {{ width: 100%; border-collapse: separate; border-spacing: 8px 6px; }}
  .cell {{
    width: 50%;
    vertical-align: top;
    border: 1.6px solid {primary};
    border-radius: 8px;
    padding: 6px 9px;
    box-sizing: border-box;
  }}
  .q-num {{ font-size: 9.5pt; font-weight: 800; color: {muted}; }}
  .q-main {{ font-weight: 700; margin-top: 2px; }}
  .q-sub {{ font-size: 9.5pt; color: {muted}; margin-bottom: 2px; }}
  .q-word {{ font-size: 10.5pt; font-weight: 700; line-height: 1.25; }}
  .cmp-row {{ font-weight: 700; margin-top: 8px; }}
  .bottom-row {{ margin-top: 8px; font-size: 10.5pt; font-weight: 700; }}
  .opt-box, .tf-box {{
    display: inline-block;
    border: 1.5px solid {primary};
    border-radius: 6px;
    padding: 2px 8px;
    margin-right: 6px;
    background: #ffffff;
  }}
  .foot {{
    position: absolute; left: 12px; right: 12px; bottom: 6px;
    width: calc(100% - 24px); border-top: 1px solid {muted};
    padding-top: 3px; font-size: 8.5pt; color: {muted};
  }}
</style></head><body>{''.join(page_blocks)}</body></html>"""


def _pdf_page1_png(pdf_bytes: bytes, dpi: int = 125) -> bytes:
    doc = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
    try:
        return doc[0].get_pixmap(dpi=dpi).tobytes("png")
    finally:
        doc.close()


st.set_page_config(page_title="Happy Paws Learning — Worksheet Factory", layout="wide")
st.title("Happy Paws Learning — Worksheet Factory")

col_ctrl, col_prev = st.columns([1.0, 1.35], gap="large")

with col_ctrl:
    grade = st.selectbox("Grade Level", ["Pre-K", "K", "1", "2", "3", "4", "5"], index=1)
    spec = get_grade_spec(grade)
    st.caption(
        f"Grade {grade}: Title **{spec.title_pt}pt** · Question **{spec.question_pt}pt** · "
        f"**{spec.problems_per_page} problems/page**"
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

    total_pages = st.selectbox("Pages (10 to 100, step 10)", list(range(10, 101, 10)), index=0)
    font_family = st.selectbox("Live Font", FONT_OPTIONS, index=0)
    border_name = st.selectbox("Page Border", list(BORDER_STYLES.keys()), index=0)
    ink_saver_bw = st.checkbox("Ink-Saver B&W Mode (All Black & White)", value=True)
    store_name = st.text_input("Store Name", value="Happy Paws Learning")
    seed = st.number_input("Seed", min_value=1, value=20261221, step=1)

    gen_btn = st.button(f"Generate {total_pages} Pages + Overlay Answer Key", type="primary", use_container_width=True)

with col_prev:
    st.subheader("Live Preview (Page 1)")
    prev_pages = generate_full_pages(
        grade=grade,
        topics=selected_topics or topics_all,
        subformats=selected_sfs or SUBFORMATS,
        total_pages=1,
        seed=int(seed),
    )
    prev_html = _build_worksheet_html(
        pages=prev_pages,
        store_name=store_name,
        font_family=font_family,
        border_name=border_name,
        ink_saver_bw=ink_saver_bw,
    )
    prev_pdf = HTML(string=prev_html, base_url=".").write_pdf()
    st.image(_pdf_page1_png(prev_pdf, dpi=125), use_container_width=True)

if gen_btn:
    with st.spinner(f"Generating {total_pages} full pages and overlay answer key..."):
        pages_data = generate_full_pages(
            grade=grade,
            topics=selected_topics or topics_all,
            subformats=selected_sfs or SUBFORMATS,
            total_pages=int(total_pages),
            seed=int(seed),
        )
        ws_html = _build_worksheet_html(
            pages=pages_data,
            store_name=store_name,
            font_family=font_family,
            border_name=border_name,
            ink_saver_bw=ink_saver_bw,
        )
        ws_pdf = HTML(string=ws_html, base_url=".").write_pdf()
        pages_ans = [p["problems"] for p in pages_data]
        overlay_pdf = render_overlay_answer_key_pdf(ws_pdf, pages_ans)

    st.success(f"Ready: {total_pages} worksheet pages + {total_pages} overlay answer key pages.")
    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            label="Download Worksheets PDF",
            data=ws_pdf,
            file_name=f"happy_paws_g{grade.lower()}_{total_pages}p_seed{int(seed)}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    with c2:
        st.download_button(
            label="Download Overlay Answer Key PDF",
            data=overlay_pdf,
            file_name=f"happy_paws_g{grade.lower()}_{total_pages}p_overlay_key.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
