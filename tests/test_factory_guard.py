"""
tests/test_factory_guard.py
Regression guard for Happy Paws Learning Worksheet Factory.
Covers every grade and every topic in curriculum_us_v6 + engine_v6 + qa_verifier + PyMuPDF split.
Run: pytest -q   OR   python tests/test_factory_guard.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from curriculum_us_v6 import allowed_subformats, get_grade_spec, get_grade_topics
from engine_v6 import generate_pages_v6
from qa_verifier import verify_v6_pages

try:
    import pymupdf as _pdfmod
except ImportError:
    import fitz as _pdfmod


GRADES = ["Pre-K", "K", "1", "2", "3", "4", "5"]


def _spec_probs_per_page(grade: str) -> int:
    spec = get_grade_spec(grade)
    if isinstance(spec, dict):
        return int(spec.get("problems_per_page", 10))
    return int(getattr(spec, "problems_per_page", 10))


def _problem_fingerprint(pr: Dict[str, Any]) -> tuple:
    opts = pr.get("options", [])
    opt_sig = tuple(
        (str(o.get("letter", "")), str(o.get("val", o.get("icon", ""))))
        for o in opts
    )
    return (
        str(pr.get("kind", "")),
        str(pr.get("clock_hour", "")),
        str(pr.get("clock_minute", "")),
        str(pr.get("period", "")),
        str(pr.get("left_count", "")),
        str(pr.get("right_count", "")),
        str(pr.get("count", "")),
        str(pr.get("den", "")),
        str(pr.get("shaded", "")),
        tuple(pr.get("seq", [])),
        str(pr.get("question", pr.get("expr", pr.get("prompt", "")))),
        str(pr.get("answer", "")),
        opt_sig,
    )


def _split_pdf_pages_smoke(page_count: int = 3) -> List[bytes]:
    doc = _pdfmod.open()
    try:
        for i in range(page_count):
            page = doc.new_page(width=612, height=792)
            page.insert_text((72, 72), f"Guard Page {i + 1}")
        raw_pdf = doc.tobytes()
    finally:
        doc.close()

    src = _pdfmod.open(stream=raw_pdf, filetype="pdf")
    out: List[bytes] = []
    try:
        for i in range(len(src)):
            single = _pdfmod.open()
            try:
                single.insert_pdf(src, from_page=i, to_page=i)
                out.append(single.tobytes())
            finally:
                single.close()
    finally:
        src.close()
    return out


def run_all_checks(seed: int = 20261223) -> List[str]:
    failures: List[str] = []

    for g_idx, grade in enumerate(GRADES):
        expected_per_page = _spec_probs_per_page(grade)
        topics = get_grade_topics(grade)
        if not topics:
            failures.append(f"[{grade}] No topics returned by get_grade_topics")
            continue

        for t_idx, topic in enumerate(topics):
            sfs = allowed_subformats(topic)
            if not sfs:
                failures.append(f"[{grade} | {topic}] No allowed_subformats")
                continue

            pages = generate_pages_v6(
                grade=grade,
                topics=[topic],
                subformats=sfs,
                total_pages=max(1, len(sfs)),
                seed=seed + g_idx * 100 + t_idx,
            )

            report = verify_v6_pages(pages, expected_per_page=expected_per_page)
            if not report["passed"]:
                for p_rep in report["pages"]:
                    for err in p_rep["errors"]:
                        failures.append(f"[{grade} | {topic}] {err['message']}")

            for p_idx, page in enumerate(pages, start=1):
                probs = page.get("problems", [])
                seen = set()
                for pr in probs:
                    fp = _problem_fingerprint(pr)
                    if fp in seen:
                        failures.append(
                            f"[{grade} | {topic} | p{p_idx}] Duplicate problem fingerprint on same sheet: #{pr.get('num')}"
                        )
                    seen.add(fp)

                    if pr.get("kind") == "clock_mcq":
                        for opt in pr.get("options", []):
                            val = str(opt.get("val", ""))
                            if val.endswith(":60"):
                                failures.append(
                                    f"[{grade} | {topic} | p{p_idx}] Invalid :60 option in clock_mcq: {val}"
                                )

                    if "decimal" in topic.lower() and pr.get("op") == "-":
                        ans_txt = str(pr.get("answer", "")).strip()
                        if ans_txt.startswith("-"):
                            failures.append(
                                f"[{grade} | {topic} | p{p_idx}] Negative decimal subtraction answer: {ans_txt}"
                            )

    split_pages = _split_pdf_pages_smoke(3)
    if len(split_pages) != 3 or any(len(b) == 0 for b in split_pages):
        failures.append("[PDF Split] PyMuPDF per-page insert_pdf smoke check failed")

    return failures


def test_all_grades_and_topics_factory_guard() -> None:
    failures = run_all_checks()
    assert not failures, "Factory guard failures:\n" + "\n".join(failures)


if __name__ == "__main__":
    errs = run_all_checks()
    if errs:
        print(f"FAIL ({len(errs)}):")
        for e in errs:
            print(" -", e)
        raise SystemExit(1)
    print("PASS: All grades, topics, subformats, QA checks, and PDF splits are clean.")
