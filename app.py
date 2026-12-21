"""
app.py
Happy Paws Learning — Worksheet Factory (Full-Page + Overlay Answer Key)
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
from engine_v3 import generate_full_pages

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def _ans_box(color: str, width: str = "58px", height: str = "30px") -> str:
    return (
        f"<span style='display:inline-block;min-width:{width};height:{height};"
        f"border:2px solid {color};border-radius:6px;vertical-align:middle;background:#ffffff;'></span>"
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
        rows = (len(probs) + 1) // 2
        row_h_px = int(740 / max(1, rows))
        row_h_px = max(84, min(175, row_h_px))

        tr_html: List[str] = []
        for i in range(0, len(probs), 2):
            pair = [probs[i], probs[i + 1] if i + 1 < len(probs) else None]
            tds: List[str] = []
            for item in pair:
                if item is None:
                    tds.append("<td class='cell' style='visibility:hidden;'></td>")
                    continue

                kind = item["kind"]
                if kind == "mcq":
                    opts = "".join(
                        f"<span class='opt-box'><strong>{o['letter']})</strong> {o['val']}</span>"
                        for o in item.get("options", [])
                    )
                    body = (
                        f"<div class='q-main'>{item['question']}</div>"
                        f"<div class='bottom-choices'>{opts}</div>"
                    )
                elif kind == "tf":
                    body = (
                        f"<div class='q-main'>{item['question']}</div>"
                        f"<div class='bottom-choices'>"
                        f"<span class='tf-box'>&#9744; True</span>"
                        f"<span class='tf-box'>&#9744; False</span>"
                        f"</div>"
                    )
                elif kind == "cmp":
                    body = (
                        f"<div class='cmp-row'>"
                        f"<span>{item['left']}</span>"
                        f"{_ans_box(primary, width='44px', height='34px')}"
                        f"<span>{item['right']}</span>"
                        f"</div>"
                    )
                elif kind == "number_line":
                    max_nl = int(item.get("max_nl", 10))
                    ticks = "".join(f"<td>{k}</td>" for k in range(max_nl + 1))
                    body = (
                        f"<div class='q-main'>{item['question']} = {_ans_box(primary)}</div>"
                        f"<div class='nl-line'></div>"
                        f"<table class='nl-ticks'><tr>{ticks}</tr></table>"
                    )
                elif kind == "ten_frame":
                    cnt = int(item.get("count", 1))
                    cells = "".join(
                        f"<td>{'&#9679;' if k < cnt else ''}</td>"
                        for k in range(10)
                    )
                    body = (
                        f"<div class='q-sub'>{item['question']}</div>"
                        f"<table class='tf-grid'><tr>{cells[:len(cells)//2]}</tr><tr>{cells[len(cells)//2:]}</tr></table>"
                        f"<div class='tf-ans'>Answer: {_ans_box(primary, width='52px', height='26px')}</div>"
                    )
                elif kind == "word":
                    body = (
                        f"<div class='q-word'>{item['question']}</div>"
                        f"<div class='tf-ans'>Answer: {_ans_box(primary, width='58px', height='28px')}</div>"
                    )
                else:
                    left = _ans_box(primary) if item.get("left") == "box" else item.get("left", "")
                    right = _ans_box(primary) if item.get("right") == "box" else item.get("right", "")
                    eq = _ans_box(primary) if item.get("eq") == "box" else item.get("eq", "")
                    body = (
                        f"<div class='q-main'>{left} {item.get('op','+')} {right} = {eq}</div>"
                    )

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
                  <td class="score">Score: {_ans_box(primary, width='44px', height='24px')} / {len(probs)}</td>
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
  @page {{ size: 8.5in 11in; margin: 0.32in; }}
  body {{
    margin: 0;
    font-family: "{font_family}", "Comic Neue", Arial, sans-serif;
    color: {primary};
    background: #ffffff;
  }}
  .page {{
    width: 7.86in;
    height: 10.36in;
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
  .q-sub {{ font-size: 9.5pt; color: {muted}; margin-bottom: 3px; }}
  .q-word {{ font-size: 10.5pt; font-weight: 700; line-height: 1.25; }}
  .cmp-row {{ font-weight: 700; margin-top: 10px; }}
  .bottom-choices {{ margin-top: 10px; font-size: 10.5pt; font-weight: 700; }}
  .opt-box, .tf-box {{
    display: inline-block;
    border: 1.5px solid {primary};
    border-radius: 6px;
    padding: 2px 8px;
    margin-right: 6px;
    background: #ffffff;
  }}
  .nl-line {{ border-top: 2px solid {primary}; margin-top: 10px; }}
  .nl-ticks {{ width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 7.5pt; text-align: center; }}
  .tf-grid {{ border-collapse: collapse; margin: 3px auto; }}
  .tf-grid td {{ width: 22px; height: 22px; border: 1.5px solid {primary}; text-align: center; font-size: 11pt; }}
  .tf-ans {{ margin-top: 4px; font-size: 10.5pt; font-weight: 700; }}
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
