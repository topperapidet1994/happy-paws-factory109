"""
test_factory.py
สคริปต์ตรวจสอบความถูกต้องของ Worksheet Factory ทั้ง 13 หัวข้อ
รันได้ทั้งแบบ `python test_factory.py` และ `pytest test_factory.py`
"""
import io
import zipfile
from typing import List

import generators
from models import LayoutConfig, MetaConfig, ThemeConfig, WorksheetContext
from pack_exporter import build_tpt_pack_zip
from qa_verifier import verify_problems


def _dummy_render_pdf(template_name: str, ctx_json: str) -> bytes:
    payload = f"{template_name}:{len(ctx_json)}".encode("utf-8")
    return b"%PDF-1.4\n" + payload + b"\n%%EOF"


def _dummy_pdf_to_png(pdf_bytes: bytes, dpi: int = 110) -> List[bytes]:
    assert pdf_bytes.startswith(b"%PDF-"), "Invalid mock PDF header"
    return [b"\x89PNG\r\n\x1a\n" + f"dpi={dpi}".encode("ascii")]


def test_all_topics_deterministic_and_qa_pass():
    for topic in generators.GENERATOR_MAP.keys():
        p1 = generators.generate(topic=topic, n=12, level="3", use_visual=True, difficulty="Standard", seed=20261221)
        p2 = generators.generate(topic=topic, n=12, level="3", use_visual=True, difficulty="Standard", seed=20261221)

        assert len(p1) > 0, f"{topic}: no problems generated"
        assert [x.question for x in p1] == [x.question for x in p2], f"{topic}: seed not deterministic"
        assert [x.answer for x in p1] == [x.answer for x in p2], f"{topic}: answers not deterministic"

        qa = verify_problems([x.__dict__ for x in p1])
        assert qa["passed"], f"{topic}: QA failed -> {qa['errors']}"

        report = generators.layout_qa_report(p1, columns=2)
        assert 0.0 <= report["score"] <= 100.0, f"{topic}: invalid layout score"


def test_pack_exporter_creates_valid_zip():
    topics = ["Addition", "Fractions", "Area & Perimeter"]
    items = []
    for t in topics:
        probs = generators.generate(topic=t, n=10, level="3", use_visual=True, difficulty="Standard", seed=42)
        ctx = WorksheetContext(
            problems=[p.__dict__ for p in probs],
            theme=ThemeConfig(),
            layout=LayoutConfig(),
            meta=MetaConfig(title=t, badge="Grade 3"),
        )
        items.append({"topic": t, "variant": 1, "ctx": ctx})

    zip_bytes = build_tpt_pack_zip(
        items=items,
        render_pdf_fn=_dummy_render_pdf,
        pdf_to_png_fn=_dummy_pdf_to_png,
        store_name="Happy Paws Learning",
        grade="3",
        difficulty="Standard",
        topics=topics,
        variants_per_topic=1,
        problems_per_sheet=10,
    )

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "qa_report.json" in names
        assert "TPT_Listing.txt" in names
        assert "Cover_1x1_TPT.png" in names
        assert any(n.startswith("Worksheets/") for n in names)
        assert any(n.startswith("Answer_Keys/") for n in names)


if __name__ == "__main__":
    test_all_topics_deterministic_and_qa_pass()
    test_pack_exporter_creates_valid_zip()
    print("ALL TESTS PASSED")
