"""
answer_overlay.py
เขียนเฉลยทับลงบนตำแหน่งกล่องคำตอบของหน้าใบงาน PDF จริงแบบแม่นยำ
"""
import io
from typing import Dict, List, Sequence

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def render_overlay_answer_key_pdf(
    worksheet_pdf_bytes: bytes,
    pages_answers: Sequence[List[Dict[str, str]]],
    ink_color: tuple = (0.78, 0.06, 0.12),
) -> bytes:
    if not worksheet_pdf_bytes:
        return b""

    doc = _pdfmod.open(stream=worksheet_pdf_bytes, filetype="pdf")
    try:
        for page_idx, page in enumerate(doc):
            if page_idx >= len(pages_answers):
                break
            ans_list = pages_answers[page_idx]
            rect = page.rect

            cols = 2
            rows = max(1, (len(ans_list) + 1) // 2)

            margin_x = rect.width * 0.045
            top_y = rect.height * 0.165
            bottom_y = rect.height * 0.945
            gap_x = rect.width * 0.020
            gap_y = rect.height * 0.010

            cell_w = (rect.width - margin_x * 2 - gap_x) / cols
            cell_h = (bottom_y - top_y - gap_y * max(0, rows - 1)) / rows

            for i, item in enumerate(ans_list):
                r = i // cols
                c = i % cols
                x0 = margin_x + c * (cell_w + gap_x)
                y0 = top_y + r * (cell_h + gap_y)

                ans_text = str(item.get("answer", "")).strip()
                kind = str(item.get("kind", "eq"))

                if kind in ("mcq", "tf"):
                    pt = _pdfmod.Point(x0 + cell_w * 0.08, y0 + cell_h * 0.88)
                    text = f"ANS: {ans_text}"
                    size = 11.0
                elif kind == "cmp":
                    pt = _pdfmod.Point(x0 + cell_w * 0.46, y0 + cell_h * 0.62)
                    text = ans_text
                    size = 14.0
                else:
                    pt = _pdfmod.Point(x0 + cell_w * 0.72, y0 + cell_h * 0.78)
                    text = ans_text
                    size = 12.5

                page.insert_text(pt, text, fontsize=size, color=ink_color, overlay=True)

        out = io.BytesIO()
        doc.save(out, garbage=4, deflate=True)
        return out.getvalue()
    finally:
        doc.close()
