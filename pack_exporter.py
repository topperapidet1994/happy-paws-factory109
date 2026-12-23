"""
pack_exporter.py
รวมไฟล์ PDF ใบงาน, เฉลย, Preview ลายน้ำ, Score Tracker, ปก 1:1,
รายงาน QA, คำอธิบาย TPT และบันทึกประวัติการผลิตเป็น ZIP เดียว
"""
import base64
import io
import json
import zipfile
from typing import Any, Callable, Dict, List, Optional

from weasyprint import HTML

from models import WorksheetContext
from preview_watermark import make_watermarked_pdf
from product_log import append_product_log
from qa_verifier import verify_problems
from score_tracker import build_score_tracker_html
from tpt_copywriter import build_tpt_listing


def _ctx_to_json(ctx: Any) -> str:
    if hasattr(ctx, "model_dump_json"):
        return ctx.model_dump_json()
    if isinstance(ctx, dict):
        return json.dumps(ctx, ensure_ascii=False)
    return json.dumps(getattr(ctx, "__dict__", {}), ensure_ascii=False, default=str)


def _problems_to_dicts(ctx: Any) -> List[Dict[str, Any]]:
    probs = getattr(ctx, "problems", None)
    if probs is None and isinstance(ctx, dict):
        probs = ctx.get("problems", [])
    out: List[Dict[str, Any]] = []
    for p in probs or []:
        if hasattr(p, "model_dump"):
            out.append(p.model_dump())
        elif isinstance(p, dict):
            out.append(p)
        else:
            out.append(dict(getattr(p, "__dict__", {})))
    return out


def build_tpt_pack_zip(
    items: List[Dict],
    render_pdf_fn: Callable[[str, str], bytes],
    pdf_to_png_fn: Callable[[bytes, int], List[bytes]],
    store_name: str,
    grade: str,
    difficulty: str,
    topics: List[str],
    variants_per_topic: int,
    problems_per_sheet: int,
    log_path: Optional[str] = "logs/product_log.csv",
    has_visuals: bool = True,
) -> bytes:
    """
    items: list of dict -> {topic, variant, ctx: WorksheetContext | dict}
    """
    buf = io.BytesIO()
    manifest: List[Dict] = []
    qa_summary: List[Dict] = []
    preview_pdfs: List[bytes] = []
    cover_ctx: Optional[WorksheetContext] = None
    first_thumb: Optional[bytes] = None
    all_qa_passed = True

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for it in items:
            topic = it["topic"]
            variant = it["variant"]
            ctx: Any = it["ctx"]
            ctx_json = _ctx_to_json(ctx)

            w_pdf = render_pdf_fn("worksheet.html", ctx_json)
            a_pdf = render_pdf_fn("answer_key.html", ctx_json)
            thumbs = pdf_to_png_fn(w_pdf, 130)
            thumb_png = thumbs[0] if thumbs else b""

            qa = verify_problems(_problems_to_dicts(ctx))
            if not qa["passed"]:
                all_qa_passed = False

            slug = f"{topic.lower().replace(' ', '_')}_g{grade}_{difficulty.lower()}_v{variant:02d}"

            zf.writestr(f"Worksheets/{slug}_worksheet.pdf", w_pdf)
            zf.writestr(f"Answer_Keys/{slug}_answer_key.pdf", a_pdf)
            preview_pdfs.append(w_pdf)

            if thumb_png:
                zf.writestr(f"Thumbnails/{slug}_page1.png", thumb_png)
                if first_thumb is None:
                    first_thumb = thumb_png
                    cover_ctx = ctx if isinstance(ctx, WorksheetContext) else None

            manifest.append(
                {
                    "topic": topic,
                    "grade": grade,
                    "difficulty": difficulty,
                    "variant": variant,
                    "slug": slug,
                    "qa_passed": qa["passed"],
                }
            )
            qa_summary.append({"slug": slug, **qa})

        if cover_ctx is not None and first_thumb:
            uri = "data:image/png;base64," + base64.b64encode(first_thumb).decode("ascii")
            grade_label = "Kindergarten" if grade == "K" else f"Grade {grade}"
            cover_json = json.dumps(
                {
                    "theme": cover_ctx.theme.model_dump(),
                    "store_name": store_name,
                    "grade_label": grade_label,
                    "difficulty": difficulty,
                    "topics_summary": ", ".join(topics[:3]) + ("..." if len(topics) > 3 else ""),
                    "total_sets": len(items),
                    "preview_data_uri": uri,
                },
                ensure_ascii=False,
            )
            cover_pdf = render_pdf_fn("cover_1x1.html", cover_json)
            cover_pngs = pdf_to_png_fn(cover_pdf, 160)
            if cover_pngs:
                zf.writestr("Cover_1x1_TPT.png", cover_pngs[0])

        # รวมหน้าใบงานตัวอย่างและติดลายน้ำสำหรับอัปโหลดขึ้นช่อง Preview ของ TPT
        if preview_pdfs:
            try:
                import pymupdf as _pdfmod
            except ImportError:
                import fitz as _pdfmod

            merged_doc = _pdfmod.open()
            try:
                for pdf_bytes in preview_pdfs:
                    src = _pdfmod.open(stream=pdf_bytes, filetype="pdf")
                    try:
                        merged_doc.insert_pdf(src)
                    finally:
                        src.close()
                merged_bytes = merged_doc.tobytes(garbage=4, deflate=True)
            finally:
                merged_doc.close()

            wm_pdf = make_watermarked_pdf(
                merged_bytes,
                watermark_text=f"{store_name.upper()} · PREVIEW",
            )
            if wm_pdf:
                zf.writestr("TPT_Preview_Watermarked.pdf", wm_pdf)

        # สร้างหน้าตารางบันทึกคะแนนนักเรียน (Score Tracker)
        theme_src = cover_ctx.theme if cover_ctx is not None else None
        tracker_html = build_score_tracker_html(
            store_name=store_name,
            grade=grade,
            topics=topics,
            variants_per_topic=variants_per_topic,
            font_family=theme_src.font_family if theme_src else "Nunito",
            primary_color=theme_src.primary if theme_src else "#2c5aa0",
        )
        tracker_pdf = HTML(string=tracker_html, base_url=".").write_pdf()
        zf.writestr("Score_Tracker.pdf", tracker_pdf)

        listing_txt = build_tpt_listing(
            store_name=store_name,
            grade=grade,
            difficulty=difficulty,
            topics=topics,
            variants_per_topic=variants_per_topic,
            problems_per_sheet=problems_per_sheet,
        )
        zf.writestr("TPT_Listing.txt", listing_txt.encode("utf-8"))
        zf.writestr("qa_report.json", json.dumps(qa_summary, indent=2, ensure_ascii=False))
        zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))

        log_row = None
        if log_path:
            log_row = append_product_log(
                log_path=log_path,
                store_name=store_name,
                grade=grade,
                difficulty=difficulty,
                topics=topics,
                variants=variants_per_topic,
                n_problems=problems_per_sheet,
                qa_passed=all_qa_passed,
                has_visuals=has_visuals,
            )
            zf.writestr("product_log_entry.json", json.dumps(log_row, indent=2, ensure_ascii=False))

    return buf.getvalue()
