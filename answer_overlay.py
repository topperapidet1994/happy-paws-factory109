"""
answer_overlay.py
Happy Paws Learning — Overlay Answer Key Renderer (Bounded Card Placement + Safe Fallback)
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def _card_rects_from_drawings(page: Any, expected_count: int) -> List[Tuple[float, float, float, float]]:
    """พยายามดึงกรอบการ์ดโจทย์จากเส้นวาดจริงใน PDF (เรียงตามแถวบน->ล่าง, ซ้าย->ขวา)"""
    page_rect = page.rect
    w, h = float(page_rect.width), float(page_rect.height)
    min_w, max_w = w * 0.34, w * 0.56
    min_h, max_h = h * 0.08, h * 0.26

    candidates: List[Tuple[float, float, float, float]] = []
    for d in page.get_drawings():
        r = d.get("rect")
        if r is None:
            continue
        x0, y0, x1, y1 = float(r.x0), float(r.y0), float(r.x1), float(r.y1)
        bw, bh = x1 - x0, y1 - y0
        if min_w <= bw <= max_w and min_h <= bh <= max_h:
            # ตัดส่วนหัวและส่วนท้ายออก
            if y0 > h * 0.16 and y1 < h * 0.95:
                candidates.append((round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)))

    # ลบกรอบซ้ำที่ใกล้กันมาก
    deduped: List[Tuple[float, float, float, float]] = []
    for rect in sorted(candidates, key=lambda c: (round(c[1] / 12.0), c[0])):
        if not any(
            abs(rect[0] - prev[0]) < 8
            and abs(rect[1] - prev[1]) < 8
            and abs(rect[2] - prev[2]) < 8
            and abs(rect[3] - prev[3]) < 8
            for prev in deduped
        ):
            deduped.append(rect)

    if len(deduped) >= expected_count:
        deduped = deduped[:expected_count]
        rows = max(1, (len(deduped) + 1) // 2)
        ordered: List[Tuple[float, float, float, float]] = []
        for r_idx in range(rows):
            pair = sorted(deduped[r_idx * 2 : r_idx * 2 + 2], key=lambda c: c[0])
            ordered.extend(pair)
        return ordered[:expected_count]

    return []


def _grid_fallback_rects(page: Any, count: int) -> List[Tuple[float, float, float, float]]:
    """Fallback 2 คอลัมน์ x N แถว อิงขอบเขตตารางโจทย์ของหน้า"""
    r = page.rect
    left = float(r.x0) + 34.0
    right = float(r.x1) - 34.0
    top = float(r.y0) + 152.0
    bottom = float(r.y1) - 42.0

    rows = max(1, (count + 1) // 2)
    gap_x = 10.0
    gap_y = 8.0
    col_w = (right - left - gap_x) / 2.0
    row_h = (bottom - top - gap_y * (rows - 1)) / rows

    rects: List[Tuple[float, float, float, float]] = []
    for idx in range(count):
        row = idx // 2
        col = idx % 2
        x0 = left + col * (col_w + gap_x)
        y0 = top + row * (row_h + gap_y)
        rects.append((x0, y0, x0 + col_w, y0 + row_h))
    return rects


def _clean_answer_text(problem: Dict[str, Any]) -> str:
    kind = str(problem.get("kind", ""))
    ans = str(problem.get("answer", "")).strip()
    if "clock_hour" in problem:
        h_val = int(problem["clock_hour"]) % 12
        h_disp = 12 if h_val == 0 else h_val
        m_val = int(problem.get("clock_minute", 0)) % 60
        if m_val == 60:
            m_val = 0
        period = str(problem.get("period", "AM")).strip().upper()
        if period not in ("AM", "PM"):
            period = "AM"
        return f"{h_disp}:{m_val:02d} {period}"
    if kind == "clock_tf" and not ans:
        return "True" if problem.get("is_true", True) else "False"
    return ans


def _find_answer_target_rect(
    page: Any,
    card_rect: Tuple[float, float, float, float],
    problem: Dict[str, Any],
) -> Tuple[float, float, float, float]:
    """หาตำแหน่งกรอบคำตอบจริงภายในแต่ละการ์ด (เช่น ช่องข้าง Write Time / กล่องคำตอบ)"""
    cx0, cy0, cx1, cy1 = card_rect
    clip = _pdfmod.Rect(cx0 + 4, cy0 + 4, cx1 - 4, cy1 - 4)

    # พยายามจับคำว่า 'Write Time' หรือ 'AM'/'PM' ภายในการ์ดก่อน
    tokens = page.get_text("words", clip=clip) or []
    write_rects = [
        _pdfmod.Rect(w[0], w[1], w[2], w[3])
        for w in tokens
        if str(w[4]).strip().lower() in ("write", "time:", "answer:", "count:", "fraction:")
    ]

    if "clock_hour" in problem:
        if write_rects:
            wr = write_rects[-1]
            # วางในโซนขวาของการ์ด ต่ำกว่าคำว่า Write Time เล็กน้อยและไม่ชนขอบการ์ด
            box_x0 = max(cx0 + 115.0, wr.x0 - 4.0)
            box_x1 = min(cx1 - 8.0, box_x0 + 128.0)
            box_y0 = min(cy1 - 38.0, max(cy0 + 10.0, wr.y1 + 6.0))
            box_y1 = min(cy1 - 8.0, box_y0 + 26.0)
            if box_x1 - box_x0 >= 65.0:
                return (box_x0, box_y0, box_x1, box_y1)

        # ตำแหน่งมาตรฐานของการ์ดนาฬิกา: มุมล่างขวาภายในกรอบ
        box_x1 = cx1 - 10.0
        box_x0 = max(cx0 + 112.0, box_x1 - 126.0)
        box_y1 = cy1 - 10.0
        box_y0 = max(cy0 + 12.0, box_y1 - 28.0)
        return (box_x0, box_y0, box_x1, box_y1)

    # สำหรับโจทย์ประเภทอื่น: กล่องคำตอบมุมล่างขวาภายในกรอบการ์ด
    box_x1 = cx1 - 10.0
    box_x0 = max(cx0 + 16.0, box_x1 - 130.0)
    box_y1 = cy1 - 10.0
    box_y0 = max(cy0 + 12.0, box_y1 - 28.0)
    return (box_x0, box_y0, box_x1, box_y1)


def render_overlay_answer_key_pdf(
    worksheet_pdf_bytes: bytes,
    pages_problems: List[List[Dict[str, Any]]],
    ink_color: Tuple[float, float, float] = (0.72, 0.11, 0.11),
) -> bytes:
    """
    สร้าง PDF เฉลยแบบเขียนทับ โดยอิงกรอบการ์ดจริงของแต่ละหน้าใน worksheet_pdf_bytes
    และวาดคำตอบสีแดงเข้ม (#b91c1c) ภายในกล่องที่กำหนด (ไม่ซ้ำเงา / ไม่หลุดนอกกรอบ)
    """
    doc = _pdfmod.open(stream=worksheet_pdf_bytes, filetype="pdf")
    try:
        for page_idx, page in enumerate(doc):
            problems = pages_problems[page_idx] if page_idx < len(pages_problems) else []
            if not problems:
                continue

            card_rects = _card_rects_from_drawings(page, len(problems))
            if len(card_rects) < len(problems):
                card_rects = _grid_fallback_rects(page, len(problems))

            for i, prob in enumerate(problems):
                ans_text = _clean_answer_text(prob)
                if not ans_text:
                    continue

                card_rect = card_rects[i]
                tx0, ty0, tx1, ty1 = _find_answer_target_rect(page, card_rect, prob)
                box_rect = _pdfmod.Rect(tx0, ty0, tx1, ty1)

                # ล้างพื้นหลังเฉพาะกล่องคำตอบให้ขาวทึบก่อนวาด เพื่อกันตัวอักษรซ้ำ/เงา OCR
                page.draw_rect(
                    box_rect,
                    color=ink_color,
                    fill=(1.0, 1.0, 1.0),
                    width=0.9,
                    overlay=True,
                )

                # ปรับขนาดฟอนต์ให้พอดีกล่องเสมอ
                font_size = 11.5 if len(ans_text) <= 8 else 10.0
                rc = page.insert_textbox(
                    box_rect,
                    ans_text,
                    fontsize=font_size,
                    fontname="helv",
                    color=ink_color,
                    align=_pdfmod.TEXT_ALIGN_CENTER,
                    overlay=True,
                )
                if rc < 0:
                    page.insert_textbox(
                        box_rect,
                        ans_text,
                        fontsize=8.5,
                        fontname="helv",
                        color=ink_color,
                        align=_pdfmod.TEXT_ALIGN_CENTER,
                        overlay=True,
                    )

        return doc.tobytes()
    finally:
        doc.close()
