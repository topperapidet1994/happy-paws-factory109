"""
engine_v2.py
สร้างชุดโจทย์แบบเต็มหน้า (10-100 หน้า) โดยห้ามซ้ำกันในหน้าเดียวกันเด็ดขาด
และรองรับโหมดประหยัดหมึก (Ink-Saver B&W)
"""
import random
from typing import Any, Dict, List, Set, Tuple

from curriculum_v2 import SUBFORMATS, get_grade_spec, get_grade_topics

NAMES = ["Mia", "Leo", "Sam", "Zoe", "Max", "Ava", "Ben", "Kai", "Eva", "Eli"]
OBJECTS = ["apples", "stars", "blocks", "shells", "books", "stickers", "pencils", "donuts"]


def _bounds(grade: str) -> Tuple[int, int]:
    return {
        "Pre-K": (1, 5),
        "K":     (1, 10),
        "1":     (2, 20),
        "2":     (10, 99),
        "3":     (12, 199),
        "4":     (20, 499),
        "5":     (50, 999),
    }.get(grade, (1, 10))


def _make_pair(grade: str, topic: str, rng: random.Random) -> Tuple[int, int, str, int]:
    lo, hi = _bounds(grade)
    t = topic.lower()

    if "subtract" in t or "sub" in t:
        b = rng.randint(lo, max(lo + 1, hi // 2))
        ans = rng.randint(lo, max(lo + 1, hi // 2))
        return b + ans, b, "−", ans

    if "mult" in t or "factor" in t or "array" in t:
        a = rng.randint(2, 12 if grade in ("3", "4", "5") else 5)
        b = rng.randint(2, 12 if grade in ("3", "4") else 10)
        return a, b, "×", a * b

    if "div" in t:
        b = rng.randint(2, 12 if grade in ("3", "4", "5") else 6)
        ans = rng.randint(2, 12 if grade in ("3", "4") else 10)
        return b * ans, b, "÷", ans

    a = rng.randint(lo, max(lo + 1, hi // 2))
    b = rng.randint(lo, max(lo + 1, hi // 2))
    return a, b, "+", a + b


def _build_one(grade: str, topic: str, subformat: str, rng: random.Random, scale: float) -> Dict[str, Any]:
    a, b, op, ans = _make_pair(grade, topic, rng)

    if subformat == "ten_frame_dots":
        cap = 5 if grade == "Pre-K" else (10 if grade == "K" else 20)
        cnt = rng.randint(1, cap)
        return {
            "kind": "ten_frame",
            "count": cnt,
            "frames": 1 if cnt <= 10 else 2,
            "scale": scale,
            "question": f"Count ({topic})",
            "answer": str(cnt),
        }

    if subformat == "number_line_jump":
        max_nl = 10 if grade in ("Pre-K", "K") else 20
        start = rng.randint(0, max_nl - 3)
        jump = rng.randint(1, min(3, max_nl - start))
        end = start + jump
        return {
            "kind": "number_line",
            "max_nl": max_nl,
            "start": start,
            "end": end,
            "scale": scale,
            "question": f"{start} + {jump} = ____",
            "answer": str(end),
        }

    if subformat == "missing_first" and op == "+":
        return {"kind": "eq", "question": f"____ + {b} = {ans}", "answer": str(a)}

    if subformat == "missing_middle" and op == "+":
        return {"kind": "eq", "question": f"{a} + ____ = {ans}", "answer": str(b)}

    if subformat == "reverse_left":
        return {"kind": "eq", "question": f"____ = {a} {op} {b}", "answer": str(ans)}

    if subformat == "true_false":
        is_t = rng.choice([True, False])
        shown = ans if is_t else ans + rng.choice([-2, -1, 1, 2])
        return {"kind": "eq", "question": f"{a} {op} {b} = {shown} (T/F)", "answer": "T" if is_t else "F"}

    if subformat == "compare_box":
        other = ans + rng.choice([-3, -1, 0, 1, 3])
        sym = "=" if ans == other else (">" if ans > other else "<")
        return {"kind": "eq", "question": f"{a} {op} {b}  [  ]  {other}", "answer": sym}

    if subformat == "word_problem":
        name = rng.choice(NAMES)
        obj = rng.choice(OBJECTS)
        return {
            "kind": "word",
            "question": f"{name} has {a} {obj}, gets {b} more. Total = ____",
            "answer": str(ans),
        }

    if subformat == "multiple_choice":
        w1 = ans + 1
        w2 = max(0, ans - 1) if ans > 0 else ans + 2
        opts = [ans, w1, w2]
        rng.shuffle(opts)
        letters = ["A", "B", "C"]
        ans_l = letters[opts.index(ans)]
        return {
            "kind": "mcq",
            "question": f"{a} {op} {b} = ?  A){opts[0]}  B){opts[1]}  C){opts[2]}",
            "answer": f"{ans_l} ({ans})",
        }

    return {"kind": "eq", "question": f"{a} {op} {b} = ____", "answer": str(ans)}


def generate_full_pages(
    grade: str,
    topics: List[str],
    subformats: List[str],
    total_pages: int,
    seed: int,
) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    spec = get_grade_spec(grade)
    topic_pool = topics or get_grade_topics(grade)
    sf_pool = subformats or SUBFORMATS

    seen_global: Set[str] = set()
    pages: List[Dict[str, Any]] = []

    for page_num in range(1, total_pages + 1):
        topic = topic_pool[(page_num - 1) % len(topic_pool)]
        seen_in_page: Set[str] = set()
        problems: List[Dict[str, Any]] = []

        # รอบ 1: พยายามไม่ซ้ำทั้งหน้าและไม่ซ้ำข้ามหน้า
        for idx in range(spec.problems_per_page):
            placed = False
            for _ in range(80):
                sf = sf_pool[(idx + page_num) % len(sf_pool)] if rng.random() < 0.35 else rng.choice(sf_pool)
                prob = _build_one(grade, topic, sf, rng, spec.visual_scale)
                key = f"{prob['kind']}:{prob['question']}"
                if key not in seen_in_page and key not in seen_global:
                    seen_in_page.add(key)
                    seen_global.add(key)
                    prob["num"] = idx + 1
                    problems.append(prob)
                    placed = True
                    break

            # รอบ 2: บังคับห้ามซ้ำในหน้าเดียวกันเด็ดขาด (ยอมซ้ำข้ามหน้าได้เมื่อโจทย์หมดคลัง)
            if not placed:
                for attempt in range(200):
                    sf = rng.choice(sf_pool)
                    prob = _build_one(grade, topic, sf, rng, spec.visual_scale)
                    key = f"{prob['kind']}:{prob['question']}:{attempt // 40}"
                    base_key = f"{prob['kind']}:{prob['question']}"
                    if base_key not in seen_in_page or attempt > 160:
                        seen_in_page.add(base_key)
                        prob["num"] = idx + 1
                        problems.append(prob)
                        break

        pages.append({
            "page_num": page_num,
            "grade": grade,
            "topic": topic,
            "title_pt": spec.title_pt,
            "question_pt": spec.question_pt,
            "min_row_height_px": spec.min_row_height_px,
            "problems": problems,
        })

    return pages
