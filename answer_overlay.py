"""
answer_overlay.py
Happy Paws Learning — Overlay Answer Key Renderer (PyMuPDF)
"""
from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def _find_answer_target_rect(
    page: Any,
    card_rect: Tuple[float, float, float, float],
    problem: Dict[str, Any],
) -> Tuple[float, float, float, float]:
    """หาตำแหน่งกรอบคำตอบจริงภายในแต่ละการ์ด (รองรับ clock, picture_compare และโจทย์ทั่วไป)"""
    cx0, cy0, cx1, cy1 = card_rect
    kind = str(problem.get("kind", ""))
    clip = _pdfmod.Rect(cx0 + 4, cy0 + 4, cx1 - 4, cy1 - 4)

    if kind == "picture_compare":
        mid_x = (cx0 + cx1) * 0.5
        mid_y = (cy0 + cy1) * 0.5
        return (mid_x - 24.0, mid_y - 17.0, mid_x + 24.0, mid_y + 17.0)

    tokens = page.get_text("words", clip=clip) or []
    write_rects = [
        _pdfmod.Rect(w[0], w[1], w[2], w[3])
        for w in tokens
        if str(w[4]).strip().lower() in ("write", "time:", "answer:", "count:", "fraction:")
    ]

    if "clock_hour" in problem:
        if write_rects:
            wr = write_rects[-1]
            box_x0 = max(cx0 + 115.0, wr.x0 - 4.0)
            box_x1 = min(cx1 - 8.0, box_x0 + 128.0)
            box_y0 = min(cy1 - 38.0, max(cy0 + 10.0, wr.y1 + 6.0))
            box_y1 = min(cy1 - 8.0, box_y0 + 26.0)
            if box_x1 - box_x0 >= 65.0:
                return (box_x0, box_y0, box_x1, box_y1)

        box_x1 = cx1 - 10.0
        box_x0 = max(cx0 + 112.0, box_x1 - 126.0)
        box_y1 = cy1 - 10.0
        box_y0 = max(cy0 + 12.0, box_y1 - 28.0)
        return (box_x0, box_y0, box_x1, box_y1)

    box_x1 = cx1 - 10.0
    box_x0 = max(cx0 + 16.0, box_x1 - 130.0)
    box_y1 = cy1 - 10.0
    box_y0 = max(cy0 + 12.0, box_y1 - 28.0)
    return (box_x0, box_y0, box_x1, box_y1)


def _card_rects_for_page(page: Any, n_problems: int) -> List[Tuple[float, float, float, float]]:
    """คำนวณกรอบการ์ด 2 คอลัมน์แบบสัดส่วนตามพื้นที่หน้า PDF"""
    rect = page.rect
    left_x = rect.x0 + 24.0
    right_x = rect.x1 - 24.0
    top_y = rect.y0 + 148.0
    bottom_y = rect.y1 - 38.0

    rows = max(1, (n_problems + 1) // 2)
    col_w = (right_x - left_x - 8.0) / 2.0
    row_h = (bottom_y - top_y - (rows - 1) * 7.0) / rows

    cards: List[Tuple[float, float, float, float]] = []
    for idx in range(n_problems):
        r = idx // 2
        c = idx % 2
        x0 = left_x + c * (col_w + 8.0)
        y0 = top_y + r * (row_h + 7.0)
        cards.append((x0, y0, x0 + col_w, y0 + row_h))
    return cards


def render_overlay_answer_key_pdf(
    worksheet_pdf_bytes: bytes,
    pages_problems: Sequence[Sequence[Dict[str, Any]]],
    ink_color: Tuple[float, float, float] = (0.78, 0.08, 0.08),
) -> bytes:
    """สร้าง PDF เฉลยเขียนทับทับหน้าใบงานต้นฉบับทีละหน้า"""
    doc = _pdfmod.open(stream=worksheet_pdf_bytes, filetype="pdf")
    try:
        for p_idx in range(len(doc)):
            page = doc[p_idx]
            probs = list(pages_problems[p_idx]) if p_idx < len(pages_problems) else []
            cards = _card_rects_for_page(page, len(probs))

            for pr, card in zip(probs, cards):
                ans = str(pr.get("answer", "")).strip()
                if not ans:
                    continue
                x0, y0, x1, y1 = _find_answer_target_rect(page, card, pr)
                target = _pdfmod.Rect(x0, y0, x1, y1)
                page.draw_rect(target, color=ink_color, fill=(1.0, 1.0, 1.0), width=0.8)
                fontsize = 11.0 if len(ans) <= 3 else 9.0
                page.insert_textbox(
                    target,
                    ans,
                    fontsize=fontsize,
                    fontname="helv",
                    color=ink_color,
                    align=_pdfmod.TEXT_ALIGN_CENTER,
                )
        return doc.tobytes()
    finally:
        doc.close()
