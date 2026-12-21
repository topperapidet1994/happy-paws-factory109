"""
app.py
Happy Paws Learning — Worksheet Factory (Single-Page Lock + Zero Overlap + Jump Number Lines + v3 Clocks/Overlay)
"""
import math
import random
import re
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


def _box_html(color: str, w: str = "56px", h: str = "28px") -> str:
    return (
        f"<span style='display:inline-block;min-width:{w};height:{h};"
        f"border:1.8px solid {color};border-radius:5px;vertical-align:middle;background:#ffffff;'></span>"
    )


def _split_title_two_lines(topic: str, max_chars_per_line: int = 26) -> List[str]:
    """ตัดหัวข้อสูงสุด 2 บรรทัด โดยไม่ตัดกลางคำและไม่แยกวงเล็บออกจากคำด้านหน้า"""
    clean = re.sub(r"\s+", " ", topic.strip())
    if len(clean) <= max_chars_per_line:
        return [clean]

    # รวม token ที่เป็น "คำ (วงเล็บ)" หรือ "คำ/คำ" เข้าด้วยกันเพื่อไม่ให้วงเล็บหลุดไปอยู่คนเดียว
    raw_tokens = clean.split(" ")
    tokens: List[str] = []
    for tok in raw_tokens:
        if tokens and re.fullmatch(r"\([^)]*\)", tok):
            tokens[-1] = f"{tokens[-1]} {tok}"
        elif tokens and tokens[-1].endswith("/"):
            tokens[-1] = f"{tokens[-1]}{tok}"
        else:
            tokens.append(tok)

    lines: List[str] = []
    current = ""
    for tok in tokens:
        candidate = tok if not current else f"{current} {tok}"
        if len(candidate) <= max_chars_per_line or not current:
            current = candidate
        else:
            lines.append(current)
            current = tok
            if len(lines) == 1:
                # เก็บส่วนที่เหลือทั้งหมดไว้ในบรรทัดที่ 2 แล้วค่อยย่อฟอนต์ตามความยาวถ้าจำเป็น
                rest = tokens[tokens.index(tok) + 1 :] if tok in tokens else []
                current = " ".join([current] + rest).strip()
                break

    if current:
        lines.append(current)
    return lines[:2]


def _format_title_html(topic: str, grade: str) -> tuple[str, int]:
    lines = _split_title_two_lines(topic, max_chars_per_line=26 if grade == "K" else 30)
    longest = max(len(x) for x in lines)
    base_pt = 20 if grade == "K" else 18
    if len(lines) == 2:
        pt = min(base_pt, 16 if longest <= 26 else 14)
    else:
        pt = base_pt if longest <= 22 else min(base_pt, 17)
    joined = "<br>".join(lines)
    return joined, pt


def _clock_svg(hour: int, minute: int, color: str = "#000000", size: int = 128) -> str:
    cx, cy, r = 64, 64, 56
    parts = [
        f"<svg width='{size}' height='{size}' viewBox='0 0 128 128' style='display:block;margin:0 auto;'>",
        f"<circle cx='{cx}' cy='{cy}' r='{r}' fill='#ffffff' stroke='{color}' stroke-width='3.2'/>",
    ]
    for m in range(60):
        ang = math.radians(m * 6 - 90)
        r_out = r - 1.5
        r_in = r - (9.5 if m % 5 == 0 else 4.5)
        sw = 2.4 if m % 5 == 0 else 1.1
        x1, y1 = cx + r_in * math.cos(ang), cy + r_in * math.sin(ang)
        x2, y2 = cx + r_out * math.cos(ang), cy + r_out * math.sin(ang)
        parts.append(
            f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' "
            f"stroke='{color}' stroke-width='{sw}'/>"
        )
    for h in range(1, 13):
        ang = math.radians(h * 30 - 90)
        rx = cx + (r - 19) * math.cos(ang)
        ry = cy + (r - 19) * math.sin(ang)
        parts.append(
            f"<text x='{rx:.1f}' y='{ry + 4:.1f}' text-anchor='middle' "
            f"font-size='11.5' font-weight='800' fill='{color}'>{h}</text>"
        )
    h_ang = math.radians((hour % 12) * 30 + minute * 0.5 - 90)
    hx, hy = cx + 25 * math.cos(h_ang), cy + 25 * math.sin(h_ang)
    parts.append(
        f"<line x1='{cx}' y1='{cy}' x2='{hx:.1f}' y2='{hy:.1f}' "
        f"stroke='{color}' stroke-width='4.8' stroke-linecap='round'/>"
    )
    m_ang = math.radians(minute * 6 - 90)
    mx, my = cx + 38 * math.cos(m_ang), cy + 38 * math.sin(m_ang)
    parts.append(
        f"<line x1='{cx}' y1='{cy}' x2='{mx:.1f}' y2='{my:.1f}' "
        f"stroke='{color}' stroke-width='2.4' stroke-linecap='round'/>"
    )
    parts.append(f"<circle cx='{cx}' cy='{cy}' r='4.2' fill='{color}'/>")
    parts.append("</svg>")
    return "".join(parts)


def _ten_frame_svg(count: int, color: str, w: int = 195, h: int = 72) -> str:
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
    w, h = 210, 34
    cw = w / max(1, den)
    parts = [f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' style='display:block;margin:4px auto;'>"]
    for i in range(den):
        fill = color if i < shaded else "#ffffff"
        parts.append(
            f"<rect x='{i*cw:.1f}' y='1' width='{cw:.1f}' height='{h-2}' "
            f"fill='{fill}' stroke='{color}' stroke-width='1.6'/>"
        )
    parts.append("</svg>")
    return "".join(parts)


def _number_line_svg(max_nl: int, color: str, start_v: int = 0, end_v: int | None = None) -> str:
    w, h = 290, 56
    left_x, right_x = 14, w - 14
    span = right_x - left_x
    base_y = 36
    parts = [
        f"<svg width='100%' height='{h}' viewBox='0 0 {w} {h}' style='display:block;margin-top:4px;'>",
        f"<line x1='{left_x}' y1='{base_y}' x2='{right_x}' y2='{base_y}' stroke='{color}' stroke-width='2'/>",
    ]
    for k in range(max_nl + 1):
        x = left_x + (k * span / max(1, max_nl))
        parts.append(f"<line x1='{x:.1f}' y1='{base_y-5}' x2='{x:.1f}' y2='{base_y+5}' stroke='{color}' stroke-width='1.3'/>")
        if max_nl <= 10 or k % 2 == 0:
            parts.append(f"<text x='{x:.1f}' y='{base_y+16}' text-anchor='middle' font-size='9' font-weight='700' fill='{color}'>{k}</text>")

    if end_v is not None and 0 <= start_v <= max_nl and 0 <= end_v <= max_nl and start_v != end_v:
        x1 = left_x + (start_v * span / max(1, max_nl))
        x2 = left_x + (end_v * span / max(1, max_nl))
        mid_x = (x1 + x2) / 2.0
        arc_h = max(14.0, min(28.0, abs(x2 - x1) * 0.35 + 10.0))
        ctrl_y = base_y - arc_h
        parts.append(f"<circle cx='{x1:.1f}' cy='{base_y}' r='3.2' fill='{color}'/>")
        parts.append(
            f"<path d='M {x1:.1f} {base_y-2} Q {mid_x:.1f} {ctrl_y:.1f} {x2:.1f} {base_y-2}' "
            f"fill='none' stroke='{color}' stroke-width='1.8' stroke-dasharray='4,2'/>"
        )
        dir_sign = 1.0 if x2 > x1 else -1.0
        parts.append(
            f"<polygon points='{x2:.1f},{base_y-1} {x2-5*dir_sign:.1f},{base_y-8} {x2-1*dir_sign:.1f},{base_y-10}' fill='{color}'/>"
        )
    parts.append("</svg>")
    return "".join(parts)


def _opts_html(options: List[Dict[str, str]]) -> str:
    return "<div class='bottom-row'>" + "".join(
        f"<span class='opt-box'><strong>{o['letter']})</strong> {o['val']}</span>" for o in options
    ) + "</div>"


def _tf_html() -> str:
    return "<div class='bottom-row'><span class='tf-box'>[ ] True</span><span class='tf-box'>[ ] False</span></div>"


def _short_directions(topic: str, kind_sample: str) -> str:
    t = topic.lower()
    if "time" in t or "clock" in t:
        return "Directions: Read each clock and circle A, B, or C." if "mcq" in kind_sample else "Directions: Read each clock and write the time (AM/PM)."
    if "ten frame" in t or "count" in t:
        return "Directions: Count the dots in each ten frame."
    if "compare" in t:
        return "Directions: Compare and write >, <, or = in the box."
    if "fraction" in t:
        return "Directions: Write the shaded fraction in the box."
    return "Directions: Solve each problem and write your answer."


def _attach_periods_and_answers(pages: List[Dict[str, Any]], seed: int) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    for p in pages:
        for pr in p["problems"]:
            if "clock_hour" in pr:
                period = pr.get("period") or rng.choice(["AM", "PM"])
                pr["period"] = period
                base_ans = str(pr.get("answer", "")).strip()
                if period not in base_ans:
                    pr["answer"] = f"{base_ans} {period}".strip()
    return pages


def _parse_nl_jump(item: Dict[str, Any]) -> tuple[int, int | None]:
    expr = str(item.get("expr", ""))
    ans_raw = str(item.get("answer", "")).strip()
    end_v = int(ans_raw) if ans_raw.isdigit() else None
    parts = expr.replace("−", "-").split()
    if len(parts) == 3 and parts[0].isdigit():
        return int(parts[0]), end_v
    return 0, end_v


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
        grid_h = 775
        row_h = int((grid_h - (rows - 1) * 7) / rows)
        dir_text = _short_directions(p["topic"], probs[0]["kind"] if probs else "")

        tr_rows: List[str] = []
        for i in range(0, len(probs), 2):
            pair = [probs[i], probs[i + 1] if i + 1 < len(probs) else None]
            tds: List[str] = []
            for item in pair:
                if item is None:
                    tds.append("<td class='cell' style='visibility:hidden;'></td>")
                    continue

                kind = item["kind"]
                if "clock_hour" in item:
                    per = item.get("period", "AM")
                    ctx = "Morning (AM)" if per == "AM" else "Evening (PM)"
                    svg = _clock_svg(int(item["clock_hour"]), int(item["clock_minute"]), primary, size=124)
                    if kind == "clock_mcq":
                        right_html = (
                            f"<div class='q-main'>Choose Time</div>"
                            f"<div class='q-ctx'>{ctx}</div>"
                            f"{_opts_html(item.get('options', []))}"
                        )
                    elif kind == "clock_tf":
                        shown = item.get("shown_time", f"{item['clock_hour']}:{item['clock_minute']:02d}")
                        right_html = (
                            f"<div class='q-main'>Shown: {shown} {per}</div>"
                            f"<div class='q-ctx'>{ctx}</div>"
                            f"{_tf_html()}"
                        )
                    else:
                        right_html = (
                            f"<div class='q-main'>Read Clock</div>"
                            f"<div class='q-ctx'>{ctx}</div>"
                            f"<div class='bottom-row'>Time: {_box_html(primary, '86px', '28px')} <span class='ampm-tag'>AM/PM</span></div>"
                        )
                    body = (
                        f"<table class='inner'><tr>"
                        f"<td class='clock-col'>{svg}</td>"
                        f"<td class='info-col'>{right_html}</td>"
                        f"</tr></table>"
                    )
                elif kind == "ten_frame":
                    body = f"{_ten_frame_svg(item['count'], primary)}<div class='bottom-row'>Count: {_box_html(primary, '60px', '28px')}</div>"
                elif kind == "ten_frame_mcq":
                    body = f"{_ten_frame_svg(item['count'], primary, 185, 62)}{_opts_html(item['options'])}"
                elif kind == "ten_frame_tf":
                    body = f"{_ten_frame_svg(item['count'], primary, 185, 62)}<div class='q-sub'>Shown: {item['shown']}</div>{_tf_html()}"
                elif kind == "fraction":
                    body = f"{_fraction_svg(item['den'], item['shaded'], primary)}<div class='bottom-row'>Fraction: {_box_html(primary, '64px', '28px')}</div>"
                elif kind == "fraction_mcq":
                    body = f"{_fraction_svg(item['den'], item['shaded'], primary)}{_opts_html(item['options'])}"
                elif kind == "fraction_tf":
                    body = f"{_fraction_svg(item['den'], item['shaded'], primary)}<div class='q-sub'>Shown: {item['shown']}</div>{_tf_html()}"
                elif kind == "number_line":
                    start_v, end_v = _parse_nl_jump(item)
                    svg_nl = _number_line_svg(int(item["max_nl"]), primary, start_v=start_v, end_v=end_v)
                    body = f"<div class='q-main'>{item['expr']} = {_box_html(primary)}</div>{svg_nl}"
                elif kind == "mcq":
                    body = f"<div class='q-main'>{item['question']}</div>{_opts_html(item['options'])}"
                elif kind == "tf":
                    body = f"<div class='q-main'>{item['question']}</div>{_tf_html()}"
                elif kind == "cmp":
                    body = f"<div class='cmp-row'><span>{item['left']}</span>{_box_html(primary, '50px', '34px')}<span>{item['right']}</span></div>"
                elif kind == "word":
                    body = f"<div class='q-word'>{item['question']}</div><div class='bottom-row'>Answer: {_box_html(primary, '66px', '28px')}</div>"
                else:
                    left = _box_html(primary) if item.get("left") == "box" else item.get("left", "")
                    right = _box_html(primary) if item.get("right") == "box" else item.get("right", "")
                    eq = _box_html(primary) if item.get("eq") == "box" else item.get("eq", "")
                    op = "" if item.get("op") == "box" else item.get("op", "+")
                    body = f"<div class='cmp-row'>{left} {op} {right} = {eq}</div>"

                q_pt = max(18, int(p["question_pt"])) if p["grade"] == "K" else int(p["question_pt"])
                tds.append(
                    f"<td class='cell' style='height:{row_h}px;'>"
                    f"<table class='card-layout'><tr>"
                    f"<td class='q-num-col'>{item['num']}.</td>"
                    f"<td class='q-body-col' style='font-size:{q_pt}pt;'>{body}</td>"
                    f"</tr></table>"
                    f"</td>"
                )
            tr_rows.append(f"<tr>{''.join(tds)}</tr>")

        title_html, t_pt = _format_title_html(str(p["topic"]), str(p["grade"]))
        dir_pt = max(14, int(p["question_pt"]) - 3) if p["grade"] == "K" else max(12, int(p["question_pt"]) - 2)
        sheets.append(
            f"""
            <section class="sheet">
              <table class="hdr">
                <tr>
                  <td class="hdr-spacer"></td>
                  <td class="hdr-center">
                    <div class="title" style="font-size:{t_pt}pt;">{title_html}</div>
                    <div class="sub">Grade {p['grade']} · Set {p['page_num']}</div>
                  </td>
                  <td class="score">Score: {_box_html(primary, '44px', '24px')} / {len(probs)}</td>
                </tr>
              </table>
              <table class="meta">
                <tr>
                  <td>Name: ___________________________</td>
                  <td style="text-align:right;">Date: ____________</td>
                </tr>
              </table>
              <div class="directions" style="font-size:{dir_pt}pt;">{dir_text}</div>
              <table class="grid" style="height:{grid_h}px;">{''.join(tr_rows)}</table>
              <div class="foot">
                <span style="float:left;">{store_name}</span>
                <span style="float:right;">Page {p['page_num']} of {len(pages)}</span>
              </div>
            </section>
            """
        )

    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  @page {{ size: 8.5in 11in; margin: 0.24in; }}
  body {{
    margin: 0;
    font-family: "{font_family}", "Comic Neue", Arial, sans-serif;
    color: {primary};
    background: #ffffff;
  }}
  .sheet {{
    width: 8.02in;
    height: 10.52in;
    border: {bcfg['width']} {bcfg['style']} {primary};
    border-radius: {bcfg['radius']};
    padding: 10px 12px 26px 12px;
    overflow: hidden;
    page-break-after: always;
    position: relative;
  }}
  .sheet:last-child {{ page-break-after: auto; }}
  .hdr {{
    width: 100%;
    border-bottom: 2px solid {primary};
    padding-bottom: 6px;
    margin-bottom: 8px;
    table-layout: fixed;
  }}
  .hdr-spacer {{ width: 12%; }}
  .hdr-center {{ width: 66%; text-align: center; vertical-align: middle; }}
  .title {{ font-weight: 800; line-height: 1.12; word-break: normal; overflow-wrap: normal; }}
  .sub {{ font-size: 9.5pt; color: {muted}; margin-top: 2px; }}
  .score {{ width: 22%; text-align: right; vertical-align: middle; font-weight: 700; font-size: 10.5pt; }}
  .meta {{ width: 100%; font-size: 10pt; margin-bottom: 7px; }}
  .directions {{
    font-weight: 700;
    border-left: 4px solid {primary};
    padding: 4px 10px;
    margin-bottom: 9px;
    line-height: 1.2;
    background: #ffffff;
  }}
  .grid {{ width: 100%; border-collapse: separate; border-spacing: 7px 7px; }}
  .cell {{
    width: 50%;
    vertical-align: middle;
    border: 1.6px solid {primary};
    border-radius: 7px;
    padding: 6px 8px;
    background: #ffffff;
  }}
  .card-layout {{ width: 100%; height: 100%; border-collapse: collapse; }}
  .q-num-col {{
    width: 34px;
    vertical-align: top;
    font-size: 12pt;
    font-weight: 800;
    color: {muted};
    padding-top: 2px;
    padding-right: 4px;
  }}
  .q-body-col {{ vertical-align: middle; }}
  .inner {{ width: 100%; border-collapse: collapse; }}
  .clock-col {{ width: 132px; vertical-align: middle; }}
  .info-col {{ vertical-align: middle; padding-left: 8px; }}
  .q-main {{ font-weight: 800; line-height: 1.15; }}
  .q-ctx {{ font-size: 10pt; color: {muted}; margin-top: 2px; }}
  .q-sub {{ font-size: 10pt; text-align: center; font-weight: 700; }}
  .q-word {{ font-size: 11pt; font-weight: 700; line-height: 1.2; }}
  .cmp-row {{ font-weight: 700; text-align: center; }}
  .bottom-row {{ margin-top: 7px; font-size: 10.5pt; font-weight: 700; text-align: center; }}
  .ampm-tag {{ font-size: 9pt; font-weight: 800; margin-left: 3px; }}
  .opt-box, .tf-box {{
    display: inline-block;
    border: 1.4px solid {primary};
    border-radius: 5px;
    padding: 2px 7px;
    margin: 0 3px;
    background: #ffffff;
  }}
  .foot {{
    position: absolute;
    left: 12px;
    right: 12px;
    bottom: 7px;
    border-top: 1px solid {muted};
    padding-top: 3px;
    font-size: 8.5pt;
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
    selected_topics = (
        topics_all
        if topic_mode == "All 10 Topics"
        else st.multiselect("Select Topics", topics_all, default=topics_all[-1:])
    )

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
    prev_pages = _attach_periods_and_answers(
        generate_pages_v6(grade, active_topics, selected_sfs, 1, int(seed)),
        int(seed),
    )
    prev_pdf = HTML(
        string=_build_worksheet_html(prev_pages, store_name, font_family, border_name, ink_saver_bw),
        base_url=".",
    ).write_pdf()
    st.image(_pdf_page1_png(prev_pdf, dpi=125), use_container_width=True)

if gen_btn:
    with st.spinner(f"Generating {total_pages} single-page sheets..."):
        pages_data = _attach_periods_and_answers(
            generate_pages_v6(grade, active_topics, selected_sfs, int(total_pages), int(seed)),
            int(seed),
        )
        ws_pdf = HTML(
            string=_build_worksheet_html(pages_data, store_name, font_family, border_name, ink_saver_bw),
            base_url=".",
        ).write_pdf()
        overlay_pdf = render_overlay_answer_key_pdf(ws_pdf, [p["problems"] for p in pages_data])

    st.success(f"Ready: {total_pages} pages (exact 1:1 lock) + {total_pages} overlay answer key pages.")
    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            "Download Worksheets PDF",
            data=ws_pdf,
            file_name=f"happy_paws_g{grade.lower()}_{total_pages}p_seed{int(seed)}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    with c2:
        st.download_button(
            "Download Overlay Answer Key PDF",
            data=overlay_pdf,
            file_name=f"happy_paws_g{grade.lower()}_{total_pages}p_overlay_key.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
