"""
preview_watermark.py
สร้างไฟล์ PDF ตัวอย่างติดลายน้ำสำหรับอัปโหลดขึ้นช่อง Preview ของ TPT
"""
import io

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


def make_watermarked_pdf(
    pdf_bytes: bytes,
    watermark_text: str = "HAPPY PAWS LEARNING · PREVIEW",
    opacity_rgb: tuple = (0.78, 0.82, 0.88),
    fontsize: float = 28.0,
    angle_deg: float = -32.0,
) -> bytes:
    """ใส่ลายน้ำทแยงมุมซ้ำเป็นตารางบนทุกหน้าของ PDF แล้วคืน bytes ใหม่"""
    if not pdf_bytes:
        return b""

    doc = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
    try:
        rot_matrix = _pdfmod.Matrix(angle_deg)

        for page in doc:
            rect = page.rect
            step_x = 290.0
            step_y = 185.0
            y = -rect.height * 0.25
            while y < rect.height * 1.35:
                x = -rect.width * 0.2
                while x < rect.width * 1.3:
                    anchor = _pdfmod.Point(x, y)
                    try:
                        page.insert_text(
                            anchor,
                            watermark_text,
                            fontsize=fontsize,
                            color=opacity_rgb,
                            morph=(anchor, rot_matrix),
                            overlay=True,
                        )
                    except ValueError:
                        page.insert_text(
                            anchor,
                            watermark_text,
                            fontsize=fontsize,
                            color=opacity_rgb,
                            overlay=True,
                        )
                    x += step_x
                y += step_y

        out = io.BytesIO()
        doc.save(out, garbage=4, deflate=True)
        return out.getvalue()
    finally:
        doc.close()
