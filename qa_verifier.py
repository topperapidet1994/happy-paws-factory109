"""
qa_verifier.py
ตรวจคุณภาพโจทย์และเฉลยอัตโนมัติก่อนส่งออกหรือลงขายบน TPT
"""
import re
from dataclasses import dataclass
from typing import Dict, List


@dataclass
class QAIssue:
    severity: str  # "error" | "warning"
    problem_number: int
    message: str


def _eval_simple_fraction(expr: str) -> float:
    num, den = expr.split("/")
    return int(num.strip()) / int(den.strip())


def verify_problems(problems: List[Dict]) -> Dict:
    issues: List[QAIssue] = []
    seen_questions = set()

    for idx, p in enumerate(problems, start=1):
        num = p.get("number", idx)
        q = str(p.get("question", "")).strip()
        ans = str(p.get("answer", "")).strip()

        if not q or not ans:
            issues.append(QAIssue("error", num, "โจทย์หรือเฉลยว่างเปล่า"))
            continue

        if q in seen_questions:
            issues.append(QAIssue("warning", num, f"โจทย์ซ้ำ: {q}"))
        seen_questions.add(q)

        # ตรวจสมการเลขพื้นฐาน: a (+|-|×|÷) b = _____
        m = re.match(r"^\s*(\d+)\s*([+\-−×÷])\s*(\d+)\s*=\s*_+\s*$", q)
        if m:
            a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
            expected = None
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
    passed = len(errors) == 0

    return {
        "passed": passed,
        "total_checked": len(problems),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }
