"""
app.py
Happy Paws Learning — Worksheet Factory (Single-Page Lock + Topic-Matched Subformats)
"""
from typing import Any, Dict, List
import streamlit as st
from weasyprint import HTML

from answer_overlay import render_overlay_answer_key_pdf
from curriculum_us_v6 import (
    BORDER_STYLES,
    FONT_OPTIONS,
    allowed_subformats,
    get_grade_spec,
    get_grade_topics,
)
from engine_v6 import generate_pages_v6

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def _box_html(color: str, w: str = "48px", h: str = "24px") -> str:
    return (
        f"<span style='display:inline-block;min-width:{w};height:{h};"
        f"border:1.8px solid {color};border-radius:5px;vertical-align:middle;background:#ffffff;'></span>"
    )


def _clock_svg(hour: int, minute: int, color: str, size: int = 64) -> str:
    ha = (hour % 12) * 30 + minute * 0.5
    ma = minute * 6
    return (
        f"<svg width='{size}' height='{size}' viewBox='0 0 100 100' style='display:block;margin:2px auto;'>"
        f"<circle cx='50' cy='50' r='44' fill='#ffffff' stroke='{color}' stroke-width='3.2'/>"
        f"<circle cx='50' cy='50' r='3.5' fill='{color}'/>"
        f"<line x1='50' y1='50' x2='50' y2='25' stroke='{color}' stroke-width='3.6' stroke-linecap='round' transform='rotate({ha:.1f} 50 50)'/>"
        f"<line x1='50' y1='50' x2='50' y2='14' stroke='{color}' stroke-width='2.2' stroke-linecap='round' transform='rotate({ma:.1f} 50 50)'/>"
        "</svg>"
    )


def _ten_frame_svg(count: int, color: str, w: int = 165, h: int = 58) -> str:
    cw, ch = w / 5.0, h / 2.0
    parts = [
        f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' style='display:block;margin:2px auto;'>",
        f"<rect x='1' y='1' width='{w-2}' height='{h-2}' fill='#ffffff' stroke='{color}' stroke-width='1.8'/>",
    ]
    for c in range(1, 5):
        parts.append(f"<line x1='{c*cw:.1f}' y1='0' x2='{c*cw:.1f}' y2='{h}' stroke='{color}' stroke-width='1.3'/>")
    parts.append(f"<line x1='0' y1='{ch:.1f}' x2='{w}' y2='{ch:.1f}' stroke='{color}' stroke-width='1.3'/>")
    r_dot = min(cw, ch) * 0.28
    for idx in range(min(count, 10)):
        parts.append(f"<circle cx='{(idx%5+0.5)*cw:.1f}' cy='{(idx//5+0.5)*ch:.1f}' r='{r_dot:.1f}' fill='{color}'/>")
    parts.append("</svg>")
    return "".join(parts)


def _fraction_svg(den: int, shaded: int, color: str) -> str:
    w, h = 180, 26
    cw = w / max(1, den)
    parts = [f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' style='display:block;margin:4px auto;'>"]
    for i in range(den):
        fill = color if i < shaded else "#ffffff"
        parts.append(f"<rect x='{i*cw:.1f}' y='1' width='{cw:.1f}' height='{h-2}' fill='{fill}' stroke='{color}' stroke-width='1.6'/>")
    parts.append("</svg>")
    return "".join(parts)


def _number_line_svg(max_nl: int, color: str) -> str:
    w, h = 240, 28
    left_x, right_x = 10, w - 10
    span = right_x - left_x
    parts = [
        f"<svg width='100%' height='{h}' viewBox='0 0 {w} {h}' style='display:block;margin-top:4px;'>",
        f"<line x1='{left_x}' y1='13' x2='{right_x}' y2='13' stroke='{color}' stroke-width='1.8'/>",
    ]
    for k in range(max_nl + 1):
        x = left_x + (k * span / max(1, max_nl))
        parts.append(f"<line x1='{x:.1f}' y1='9' x2='{x:.1f}' y2='17' stroke='{color}' stroke-width='1.2'/>")
        if max_nl <= 10 or k % 2 == 0:
            parts.append(f"<text x='{x:.1f}' y='26' text-anchor='middle' font-size='7.5' fill='{color}'>{k}</text>")
    parts.append("</svg>")
    return "".join(parts)


def _opts_html(options: List[Dict[str, str]], color: str) -> str:
    return "<div class='bottom-row'>" + "".join(
        f"<span class='opt-box'><strong>{o['letter']})</strong> {o['val']}</span>" for o in options
    ) + "</div>"


def _tf_html() -> str:
    return "<div class='bottom-row'><span class='tf-box'>[ ] True</span><span class='tf-box'>[ ] False</span></div>"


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

    sheets: List[str] = []
    for p in pages:
        probs = p["problems"]
        rows = max(1, (len(probs) + 1) // 2)
        row_h = int((p["grid_budget_px"] - (rows - 1) * 6) / rows)

        tr_rows: List[str] = []
        for i in range(0, len(probs), 2):
            pair = [probs[i], probs[i + 1] if i + 1 < len(probs) else None]
            tds: List[str] = []
            for item in pair:
                if item is None:
                    tds.append("<td class='cell' style='visibility:hidden;'></td>")
                    continue

                kind = item["kind"]
                if kind == "clock":
                    body = f"{_clock_svg(item['clock_hour'], item['clock_minute'], primary)}<div class='bottom-row'>Time: {_box_html(primary, '62px', '24px')}</div>"
                elif kind == "clock_mcq":
                    body = f"{_clock_svg(item['clock_hour'], item['clock_minute'], primary, 56)}{_opts_html(item['options'], primary)}"
                elif kind == "clock_tf":
                    body = f"{_clock_svg(item['clock_hour'], item['clock_minute'], primary, 56)}<div class='q-sub'>Shown: {item['shown_time']}</div>{_tf_html()}"
                elif kind == "ten_frame":
                    body = f"{_ten_frame_svg(item['count'], primary)}<div class='bottom-row'>Count: {_box_html(primary, '52px', '24px')}</div>"
                elif kind == "ten_frame_mcq":
                    body = f"{_ten_frame_svg(item['count'], primary, 160, 50)}{_opts_html(item['options'], primary)}"
                elif kind == "ten_frame_tf":
                    body = f"{_ten_frame_svg(item['count'], primary, 160, 50)}<div class='q-sub'>Shown: {item['shown']}</div>{_tf_html()}"
                elif kind == "fraction":
                    body = f"{_fraction_svg(item['den'], item['shaded'], primary)}<div class='bottom-row'>Fraction: {_box_html(primary, '56px', '24px')}</div>"
                elif kind == "fraction_mcq":
                    body = f"{_fraction_svg(item['den'], item['shaded'], primary)}{_opts_html(item['options'], primary)}"
                elif kind == "fraction_tf":
                    body = f"{_fraction_svg(item['den'], item['shaded'], primary)}<div class='q-sub'>Shown: {item['shown']}</div>{_tf_html()}"
                elif kind == "number_line":
                    body = f"<div class='q-main'>{item['expr']} = {_box_html(primary)}</div>{_number_line_svg(item['max_nl'], primary)}"
                elif kind == "mcq":
                    body = f"<div class='q-main'>{item['question']}</div>{_opts_html(item['options'], primary)}"
                elif kind == "tf":
                    body = f"<div class='q-main'>{item['question']}</div>{_tf_html()}"
                elif kind == "cmp":
                    body = f"<div class='cmp-row'><span>{item['left']}</span>{_box_html(primary, '42px', '30px')}<span>{item['right']}</span></div>"
                elif kind == "word":
                    body = f"<div class='q-word'>{item['question']}</div><div class='bottom-row'>Answer: {_box_html(primary, '56px', '24px')}</div>"
                else:
                    left = _box_html(primary) if item.get("left") == "box" else item.get("left", "")
                    right = _box_html(primary) if item.get("right") == "box" else item.get("right", "")
                    eq = _box_html(primary) if item.get("eq") == "box" else item.get("eq", "")
                    op = "" if item.get("op") == "box" else item.get("op", "+")
                    body = f"<div class='cmp-row'>{left} {op} {right} = {eq}</div>"

                tds.append(
                    f"<td class='cell' style='height:{row_h}px;'>"
                    f"<div class='q-num'>{item['num']}.</div>"
                    f"<div class='q-body' style='font-size:{p['question_pt']}pt;'>{body}</div>"
                    f"</td>"
                )
            tr_rows.append(f"<tr>{''.join(tds)}</tr>")

        sheets.append(
            f"""
            <section class="sheet">
              <table class="hdr">
                <tr>
                  <td>
                    <div class="title" style="font-size:{p['title_pt']}pt;">{p['topic']}</div>
                    <div class="sub">Grade {p['grade']} · Set {p['page_num']}</div>
                  </td>
                  <td class="score">Score: {_box_html(primary, '40px', '22px')} / {len(probs)}</td>
                </tr>
              </table>
              <table class="meta">
                <tr>
                  <td>Name: ___________________________</td>
                  <td style="text-align:right;">Date: ____________</td>
                </tr>
              </table>
              <div class="directions">{p['directions']}</div>
              <table class="grid">{''.join(tr_rows)}</table>
              <div class="foot">
                <span style="float:left;">{store_name}</span>
                <span style="float:right;">Page {p['page_num']} of {len(pages)}</span>
              </div>
            </section>
            """
        )

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><style>
  @page {{ size: 8.5in 11in; margin: 0.3in; }}
  body {{
    margin: 0;
    font-family: "{font_family}", "Comic Neue", Arial, sans-serif;
    color: {primary};
    background: #ffffff;
  }}
  .sheet {{
    width: 7.9in;
    height: 10.35in;
    border: {bcfg['width']} {bcfg['style']} {primary};
    border-radius: {bcfg['radius']};
    padding: 8px 10px 24px 10px;
    box-sizing: border-box;
    overflow: hidden;
    page-break-after: always;
    position: relative;
  }}
  .sheet:last-child {{ page-break-after: auto; }}
  .hdr {{ width: 100%; border-bottom: 1.8px solid {primary}; padding-bottom: 3px; margin-bottom: 4px; }}
  .title {{ font-weight: 800; line-height: 1.05; }}
  .sub {{ font-size: 9pt; color: {muted}; }}
  .score {{ text-align: right; vertical-align: middle; font-weight: 700; font-size: 9.5pt; }}
  .meta {{ width: 100%; font-size: 9.5pt; margin-bottom: 3px; }}
  .directions {{
    font-size: 8.8pt;
    font-weight: 700;
    border-left: 3px solid {primary};
    padding: 2px 7px;
    margin-bottom: 5px;
    line-height: 1.25;
  }}
  .grid {{ width: 100%; border-collapse: separate; border-spacing: 6px 6px; }}
  .cell {{
    width: 50%;
    vertical-align: top;
    border: 1.5px solid {primary};
    border-radius: 7px;
    padding: 4px 7px;
    box-sizing: border-box;
    background: #ffffff;
  }}
  .q-num {{ font-size: 8.8pt; font-weight: 800; color: {muted}; line-height: 1; }}
  .q-main {{ font-weight: 700; margin-top: 2px; }}
  .q-sub {{ font-size: 8.8pt; text-align: center; font-weight: 700; }}
  .q-word {{ font-size: 9.8pt; font-weight: 700; line-height: 1.2; }}
  .cmp-row {{ font-weight: 700; margin-top: 8px; text-align: center; }}
  .bottom-row {{ margin-top: 4px; font-size: 9.2pt; font-weight: 700; text-align: center; }}
  .opt-box, .tf-box {{
    display: inline-block;
    border: 1.3px solid {primary};
    border-radius: 5px;
    padding: 1px 6px;
    margin: 0 3px;
    background: #ffffff;
  }}
  .foot {{
    position: absolute;
    left: 10px;
    right: 10px;
    bottom: 6px;
    border-top: 1px solid {muted};
    padding-top: 2px;
    font-size: 8pt;
    color: {muted};
    overflow: hidden;
  }}
</style></head><body>{''.join(sheets)}</body></html>"""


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
    topics_all = get_grade_topics(grade)

    topic_mode = st.radio("Topics", ["All 10 Topics", "Pick Specific"], horizontal=True)
    selected_topics = topics_all if topic_mode == "All 10 Topics" else st.multiselect("Select Topics", topics_all, default=topics_all[-1:])

    active_topics = selected_topics or topics_all
    valid_sfs = allowed_subformats(active_topics[0])
    selected_sfs = st.multiselect(
        f"Sub-formats for '{active_topics[0]}' (matched to topic)",
        options=valid_sfs,
        default=valid_sfs,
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
    prev_pages = generate_pages_v6(grade, active_topics, selected_sfs, 1, int(seed))
    prev_pdf = HTML(string=_build_worksheet_html(prev_pages, store_name, font_family, border_name, ink_saver_bw), base_url=".").write_pdf()
    st.image(_pdf_page1_png(prev_pdf, dpi=125), use_container_width=True)

if gen_btn:
    with st.spinner(f"Generating {total_pages} single-page sheets..."):
        pages_data = generate_pages_v6(grade, active_topics, selected_sfs, int(total_pages), int(seed))
        ws_pdf = HTML(string=_build_worksheet_html(pages_data, store_name, font_family, border_name, ink_saver_bw), base_url=".").write_pdf()
        overlay_pdf = render_overlay_answer_key_pdf(ws_pdf, [p["problems"] for p in pages_data])

    st.success(f"Ready: {total_pages} pages (exact 1:1 lock) + {total_pages} overlay answer key pages.")
    c1, c2 = st.columns(2)
    with c1:
        st.download_button("Download Worksheets PDF", data=ws_pdf, file_name=f"happy_paws_g{grade.lower()}_{total_pages}p_seed{int(seed)}.pdf", mime="application/pdf", use_container_width=True)
    with c2:
        st.download_button("Download Overlay Answer Key PDF", data=overlay_pdf, file_name=f"happy_paws_g{grade.lower()}_{total_pages}p_overlay_key.pdf", mime="application/pdf", use_container_width=True)
