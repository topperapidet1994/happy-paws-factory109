"""
clock_overlay_v3.py
วาดหน้าปัดนาฬิกาแบบมีขีด 60 นาที, ตัวเลข 1-12, เข็มสั้นหนา/เข็มยาวบาง
และสร้าง Overlay Answer Key แบบระบุ AM/PM ชัดเจน
"""
import io
import math
from typing import Dict, List, Sequence

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def clock_svg_v3(hour: int, minute: int, color: str = "#000000", size: int = 128) -> str:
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


def render_overlay_answer_key_v3(
    worksheet_pdf_bytes: bytes,
    pages_answers: Sequence[List[Dict[str, str]]],
    ink_color: tuple = (0.72, 0.11, 0.11),
) -> bytes:
    if not worksheet_pdf_bytes:
        return b""
    doc = _pdfmod.open(stream=worksheet_pdf_bytes, filetype="pdf")
    try:
        cols = 2
        for page_idx, page in enumerate(doc):
            if page_idx >= len(pages_answers):
                break
            ans_list = pages_answers[page_idx]
            rows = max(1, (len(ans_list) + 1) // 2)
            rect = page.rect

            margin_x = rect.width * 0.042
            top_y = rect.height * 0.178
            bottom_y = rect.height * 0.942
            gap_x = rect.width * 0.018
            gap_y = rect.height * 0.010

            cell_w = (rect.width - margin_x * 2 - gap_x) / cols
            cell_h = (bottom_y - top_y - gap_y * max(0, rows - 1)) / rows

            for i, item in enumerate(ans_list):
                r, c = divmod(i, cols)
                x0 = margin_x + c * (cell_w + gap_x)
                y0 = top_y + r * (cell_h + gap_y)

                ans = str(item.get("answer", "")).strip()
                period = str(item.get("period", "")).strip()
                label = f"KEY: {ans} {period}".strip() if period and period not in ans else f"KEY: {ans}"

                page.insert_text(
                    _pdfmod.Point(x0 + cell_w * 0.44, y0 + 17),
                    label,
                    fontsize=9.5,
                    color=ink_color,
                    overlay=True,
                )

        buf = io.BytesIO()
        doc.save(buf, garbage=4, deflate=True)
        return buf.getvalue()
    finally:
        doc.close()
