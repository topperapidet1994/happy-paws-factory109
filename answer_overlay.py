"""
answer_overlay.py
สร้างเฉลยแบบเขียนทับลงบนตำแหน่งคำตอบของหน้าใบงาน PDF จริง (Overlay Answer Key)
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
    ink_color: tuple = (0.82, 0.08, 0.12),
) -> bytes:
    """
    เขียนคำตอบทับลงบนแต่ละหน้าของ PDF ใบงานจริง
    pages_answers: list ต่อหน้า -> list ของ dict {"num": "1", "answer": "7", "kind": "eq|mcq|tf|cmp|nl|tf_frame"}
    """
    if not worksheet_pdf_bytes:
        return b""

    doc = _pdfmod.open(stream=worksheet_pdf_bytes, filetype="pdf")
    try:
        for page_idx, page in enumerate(doc):
            if page_idx >= len(pages_answers):
                break
            ans_list = pages_answers[page_idx]
            rect = page.rect

            # คำนวณตำแหน่งกริด 2 คอลัมน์ x 5 แถว (ปรับอัตโนมัติตามจำนวนข้อ)
            n_items = max(1, len(ans_list))
            cols = 2
            rows = (n_items + 1) // 2

            margin_x = rect.width * 0.055
            top_y = rect.height * 0.195
            bottom_y = rect.height * 0.935
            gap_x = rect.width * 0.025
            gap_y = rect.height * 0.012

            cell_w = (rect.width - margin_x * 2 - gap_x) / cols
            cell_h = (bottom_y - top_y - gap_y * max(0, rows - 1)) / rows

            for i, item in enumerate(ans_list):
                r = i // cols
                c = i % cols
                x0 = margin_x + c * (cell_w + gap_x)
                y0 = top_y + r * (cell_h + gap_y)

                ans_text = str(item.get("answer", "")).strip()
                kind = str(item.get("kind", "eq"))

                # ตำแหน่งกล่องคำตอบมุมขวาบน/ล่างของการ์ดแต่ละข้อ
                if kind == "mcq":
                    target_pt = _pdfmod.Point(x0 + cell_w * 0.12, y0 + cell_h * 0.84)
                    label = f"ANS: {ans_text}"
                elif kind == "tf":
                    target_pt = _pdfmod.Point(x0 + cell_w * 0.12, y0 + cell_h * 0.84)
                    label = f"KEY: {ans_text}"
                else:
                    target_pt = _pdfmod.Point(x0 + cell_w * 0.74, y0 + cell_h * 0.36)
                    label = ans_text

                page.insert_text(
                    target_pt,
                    label,
                    fontsize=13.5,
                    color=ink_color,
                    overlay=True,
                )

        out = io.BytesIO()
        doc.save(out, garbage=4, deflate=True)
        return out.getvalue()
    finally:
        doc.close()
