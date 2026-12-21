"""
pack_exporter.py
รวมไฟล์ PDF ใบงาน, เฉลย, ปก 1:1, รายงาน QA และคำอธิบาย TPT เป็น ZIP เดียว
"""
import base64
import io
import json
import zipfile
from typing import Callable, Dict, List

from models import WorksheetContext
from qa_verifier import verify_problems
from tpt_copywriter import build_tpt_listing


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
) -> bytes:
    """
    items: list of dict -> {topic, variant, ctx: WorksheetContext}
    """
    buf = io.BytesIO()
    manifest = []
    qa_summary = []
    cover_ctx = None
    first_thumb = None

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for it in items:
            topic = it["topic"]
            variant = it["variant"]
            ctx: WorksheetContext = it["ctx"]
            ctx_json = ctx.model_dump_json()

            w_pdf = render_pdf_fn("worksheet.html", ctx_json)
            a_pdf = render_pdf_fn("answer_key.html", ctx_json)
            thumbs = pdf_to_png_fn(w_pdf, 130)
            thumb_png = thumbs[0] if thumbs else b""

            qa = verify_problems([p.model_dump() for p in ctx.problems])
            slug = f"{topic.lower().replace(' ', '_')}_g{grade}_{difficulty.lower()}_v{variant:02d}"

            zf.writestr(f"Worksheets/{slug}_worksheet.pdf", w_pdf)
            zf.writestr(f"Answer_Keys/{slug}_answer_key.pdf", a_pdf)
            if thumb_png:
                zf.writestr(f"Thumbnails/{slug}_page1.png", thumb_png)
                if first_thumb is None:
                    first_thumb = thumb_png
                    cover_ctx = ctx

            manifest.append({"topic": topic, "grade": grade, "difficulty": difficulty, "variant": variant, "slug": slug, "qa_passed": qa["passed"]})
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

    return buf.getvalue()
