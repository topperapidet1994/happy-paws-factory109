"""
qa_verifier.py
ตรวจคุณภาพโจทย์และเฉลยอัตโนมัติก่อนส่งออกหรือลงขายบน TPT
รองรับทั้ง Problem/dict ของ generators.py และ pages ของ engine_v6.py
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence


@dataclass
class QAIssue:
    severity: str  # "error" | "warning"
    problem_number: int
    message: str


def _eval_simple_fraction(expr: str) -> float:
    num, den = expr.split("/")
    return int(num.strip()) / int(den.strip())


def verify_problems(problems: List[Dict[str, Any]]) -> Dict[str, Any]:
    issues: List[QAIssue] = []
    seen_questions = set()

    for idx, p in enumerate(problems, start=1):
        num = int(p.get("number", idx))
        q = str(p.get("question", "")).strip()
        ans = str(p.get("answer", "")).strip()

        if not q or not ans:
            issues.append(QAIssue("error", num, "โจทย์หรือเฉลยว่างเปล่า"))
            continue

        if q in seen_questions:
            issues.append(QAIssue("warning", num, f"โจทย์ซ้ำ: {q}"))
        seen_questions.add(q)

        # ตรวจสมการเลขพื้นฐาน: a (+|-|−|×|÷) b = _____
        m = re.match(r"^\s*(\d+)\s*([+\-−×÷])\s*(\d+)\s*=\s*_+\s*$", q)
        if m:
            a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
            expected: Optional[str] = None
            if op == "+":
                expected = str(a + b)
            elif op in ("-", "−"):
                expected = str(a - b)
            elif op == "×":
                expected = str(a * b)
            elif op == "÷":
                expected = str(a // b) if b != 0 and a % b == 0 else None
            if expected is not None and ans != expected:
                issues.append(QAIssue("error", num, f"เฉลยไม่ตรง ({ans} != {expected})"))

        # ตรวจบวกเศษส่วนส่วนเท่ากัน: a/d + b/d = _____
        fm = re.match(r"^\s*(\d+/\d+)\s*\+\s*(\d+/\d+)\s*=\s*_+\s*$", q)
        if fm and "/" in ans:
            try:
                lhs = _eval_simple_fraction(fm.group(1)) + _eval_simple_fraction(fm.group(2))
                rhs = _eval_simple_fraction(ans)
                if abs(lhs - rhs) > 1e-6:
                    issues.append(QAIssue("error", num, f"ผลบวกเศษส่วนไม่ตรง ({ans})"))
            except Exception:
                issues.append(QAIssue("warning", num, f"ตรวจสอบรูปแบบเศษส่วนไม่ได้: {ans}"))

    errors = [i.__dict__ for i in issues if i.severity == "error"]
    warnings = [i.__dict__ for i in issues if i.severity == "warning"]

    return {
        "passed": len(errors) == 0,
        "total_checked": len(problems),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def verify_v6_pages(
    pages: Sequence[Dict[str, Any]],
    expected_per_page: Optional[int] = None,
) -> Dict[str, Any]:
    """ตรวจความถูกต้องของหน้าใบงานที่สร้างจาก engine_v6.generate_pages_v6"""
    page_reports: List[Dict[str, Any]] = []
    total_errors = 0
    total_warnings = 0

    for p_idx, page in enumerate(pages, start=1):
        probs = list(page.get("problems", []))
        issues: List[QAIssue] = []

        if expected_per_page is not None and len(probs) != expected_per_page:
            issues.append(
                QAIssue("error", 0, f"หน้า {p_idx}: จำนวนข้อ {len(probs)} ไม่ตรงกับที่กำหนด {expected_per_page}")
            )

        seen_sigs = set()
        for q_idx, pr in enumerate(probs, start=1):
            num = int(pr.get("num", q_idx))
            kind = str(pr.get("kind", "")).strip()
            ans = str(pr.get("answer", "")).strip()

            if not kind or not ans:
                issues.append(QAIssue("error", num, f"หน้า {p_idx}: ขาด kind หรือ answer"))
                continue

            if "clock_hour" in pr:
                h = int(pr.get("clock_hour", -1))
                m = int(pr.get("clock_minute", -1))
                if not (1 <= h <= 12):
                    issues.append(QAIssue("error", num, f"หน้า {p_idx}: clock_hour ผิดปกติ ({h})"))
                if not (0 <= m <= 59):
                    issues.append(QAIssue("error", num, f"หน้า {p_idx}: clock_minute ผิดปกติ ({m})"))
                if kind == "clock_mcq":
                    opts = pr.get("options", [])
                    vals = [str(o.get("val", "")).strip() for o in opts]
                    if len(vals) < 2 or len(set(vals)) != len(vals):
                        issues.append(QAIssue("error", num, f"หน้า {p_idx}: ตัวเลือก clock_mcq ซ้ำหรือไม่ครบ"))
                    if any(v.endswith(":60") for v in vals):
                        issues.append(QAIssue("error", num, f"หน้า {p_idx}: พบตัวเลือกนาฬิกา :60"))

            if kind == "picture_compare":
                lc = int(pr.get("left_count", 0))
                rc = int(pr.get("right_count", 0))
                expected_cmp = ">" if lc > rc else ("<" if lc < rc else "=")
                if ans != expected_cmp:
                    issues.append(QAIssue("error", num, f"หน้า {p_idx}: picture_compare เฉลย {ans} != {expected_cmp}"))

            if kind == "picture_math":
                lc = int(pr.get("left_count", 0))
                rc = int(pr.get("right_count", 0))
                op = pr.get("op", "+")
                expected_val = str(lc + rc if op == "+" else lc - rc)
                if ans != expected_val:
                    issues.append(QAIssue("error", num, f"หน้า {p_idx}: picture_math เฉลย {ans} != {expected_val}"))

            if kind.endswith("_tf") or kind == "tf":
                if ans not in ("True", "False"):
                    issues.append(QAIssue("error", num, f"หน้า {p_idx}: คำตอบ T/F ผิดรูปแบบ ({ans})"))

            sig = (kind, ans, str(pr.get("question", pr.get("expr", pr.get("prompt", "")))))
            if sig in seen_sigs:
                issues.append(QAIssue("warning", num, f"หน้า {p_idx}: โจทย์/เฉลยซ้ำในหน้าเดียวกัน"))
            seen_sigs.add(sig)

        errs = [i.__dict__ for i in issues if i.severity == "error"]
        warns = [i.__dict__ for i in issues if i.severity == "warning"]
        total_errors += len(errs)
        total_warnings += len(warns)

        page_reports.append(
            {
                "page_num": page.get("page_num", p_idx),
                "topic": page.get("topic", ""),
                "passed": len(errs) == 0,
                "error_count": len(errs),
                "warning_count": len(warns),
                "errors": errs,
                "warnings": warns,
            }
        )

    return {
        "passed": total_errors == 0,
        "total_pages": len(pages),
        "error_count": total_errors,
        "warning_count": total_warnings,
        "pages": page_reports,
    }
