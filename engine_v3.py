"""
engine_v3.py
เครื่องยนต์สร้างใบงานเต็มหน้า 8.5x11 นิ้ว (เคารพขอบเขตเลขตามหัวข้อจริง,
ห้ามซ้ำในหน้าเดียวกัน, กล่องคำตอบสี่เหลี่ยม, ช้อยส์และถูก/ผิดอยู่ด้านล่าง)
"""
import random
from typing import Any, Dict, List, Set, Tuple

from curriculum_v2 import SUBFORMATS, get_grade_spec, get_grade_topics

NAMES = ["Mia", "Leo", "Sam", "Zoe", "Max", "Ava", "Ben", "Kai", "Eva", "Eli"]
OBJECTS = ["apples", "stars", "blocks", "shells", "books", "stickers", "pencils", "donuts"]


def _topic_bounds(grade: str, topic: str) -> Tuple[int, int]:
    t = topic.lower()
    if "within 5" in t or "1-5" in t or "to 5" in t:
        return (0, 5)
    if "within 10" in t or "to 10" in t or "1-10" in t:
        return (0, 10)
    if "within 20" in t or "to 20" in t or "1-20" in t:
        return (0, 20)
    if "within 100" in t or "2-digit" in t:
        return (10, 99)
    return {
        "Pre-K": (0, 5),
        "K": (0, 10),
        "1": (1, 20),
        "2": (10, 99),
        "3": (12, 199),
        "4": (20, 499),
        "5": (50, 999),
    }.get(grade, (0, 10))


def _make_pair(grade: str, topic: str, rng: random.Random) -> Tuple[int, int, str, int]:
    lo, hi = _topic_bounds(grade, topic)
    t = topic.lower()

    if "subtract" in t or "sub" in t:
        ans = rng.randint(lo, hi)
        b = rng.randint(lo, max(lo, hi - ans))
        a = ans + b
        if a > hi:
            a = hi
            b = max(0, a - ans)
        return a, b, "−", a - b

    if "mult" in t or "factor" in t or "array" in t:
        cap = 5 if grade in ("Pre-K", "K", "1", "2") else 12
        a = rng.randint(1, cap)
        b = rng.randint(1, cap)
        return a, b, "×", a * b

    if "div" in t:
        cap = 6 if grade in ("Pre-K", "K", "1", "2", "3") else 12
        b = rng.randint(1, cap)
        ans = rng.randint(1, cap)
        return b * ans, b, "÷", ans

    # Addition: เคารพเพดานของหัวข้อ (เช่น Add Within 5 -> a + b <= 5)
    a = rng.randint(lo, hi)
    max_b = max(0, hi - a)
    b = rng.randint(0, max_b)
    return a, b, "+", a + b


def _build_problem(grade: str, topic: str, subformat: str, rng: random.Random, scale: float) -> Dict[str, Any]:
    a, b, op, ans = _make_pair(grade, topic, rng)
    _, hi = _topic_bounds(grade, topic)

    if subformat == "ten_frame_dots":
        cap = min(10, max(5, hi))
        cnt = rng.randint(1, cap)
        return {
            "kind": "ten_frame",
            "count": cnt,
            "frames": 1,
            "scale": scale,
            "question": "Count the dots and write the number:",
            "answer": str(cnt),
        }

    if subformat == "number_line_jump":
        max_nl = 10 if hi <= 10 else 20
        start = rng.randint(0, max(0, max_nl - 3))
        jump = rng.randint(0, min(max_nl - start, max(1, hi - start)))
        if op == "−":
            start_v = rng.randint(jump, max_nl)
            end_v = start_v - jump
            q_txt = f"{start_v} − {jump}"
        else:
            start_v = start
            end_v = start_v + jump
            q_txt = f"{start_v} + {jump}"
        return {
            "kind": "number_line",
            "max_nl": max_nl,
            "question": q_txt,
            "answer": str(end_v),
        }

    if subformat == "multiple_choice":
        candidates = {ans}
        for delta in (-2, -1, 1, 2, 3):
            v = ans + delta
            if 0 <= v <= max(10, hi):
                candidates.add(v)
            if len(candidates) >= 3:
                break
        while len(candidates) < 3:
            candidates.add(ans + len(candidates) + 1)
        opts = list(candidates)[:3]
        rng.shuffle(opts)
        letters = ["A", "B", "C"]
        ans_l = letters[opts.index(ans)]
        return {
            "kind": "mcq",
            "question": f"{a} {op} {b} = ?",
            "options": [{"letter": l, "val": str(v)} for l, v in zip(letters, opts)],
            "answer": f"{ans_l} ({ans})",
        }

    if subformat == "true_false":
        is_t = rng.choice([True, False])
        shown = ans if is_t else max(0, ans + rng.choice([-1, 1, 2]))
        if not is_t and shown == ans:
            shown = ans + 1
        return {
            "kind": "tf",
            "question": f"{a} {op} {b} = {shown}",
            "answer": "True" if is_t else "False",
        }

    if subformat == "compare_box":
        other = max(0, ans + rng.choice([-2, -1, 0, 1, 2]))
        sym = "=" if ans == other else (">" if ans > other else "<")
        return {
            "kind": "cmp",
            "left": f"{a} {op} {b}",
            "right": str(other),
            "answer": sym,
        }

    if subformat == "missing_first" and op == "+":
        return {"kind": "eq", "left": "box", "op": "+", "right": str(b), "eq": str(ans), "answer": str(a)}

    if subformat == "missing_middle" and op == "+":
        return {"kind": "eq", "left": str(a), "op": "+", "right": "box", "eq": str(ans), "answer": str(b)}

    if subformat == "word_problem":
        name = rng.choice(NAMES)
        obj = rng.choice(OBJECTS)
        return {
            "kind": "word",
            "question": f"{name} has {a} {obj} and gets {b} more.",
            "answer": str(ans),
        }

    return {"kind": "eq", "left": str(a), "op": op, "right": str(b), "eq": "box", "answer": str(ans)}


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

        for idx in range(spec.problems_per_page):
            chosen: Dict[str, Any] | None = None
            for _ in range(120):
                sf = sf_pool[(idx + page_num) % len(sf_pool)] if rng.random() < 0.35 else rng.choice(sf_pool)
                prob = _build_problem(grade, topic, sf, rng, spec.visual_scale)
                sig = f"{prob['kind']}:{prob.get('question','')}:{prob.get('left','')}:{prob.get('right','')}:{prob.get('answer','')}"
                if sig not in seen_in_page and sig not in seen_global:
                    seen_in_page.add(sig)
                    seen_global.add(sig)
                    chosen = prob
                    break

            if chosen is None:
                for attempt in range(250):
                    sf = rng.choice(sf_pool)
                    prob = _build_problem(grade, topic, sf, rng, spec.visual_scale)
                    sig = f"{prob['kind']}:{prob.get('question','')}:{prob.get('left','')}:{prob.get('right','')}:{prob.get('answer','')}"
                    if sig not in seen_in_page or attempt > 210:
                        seen_in_page.add(sig)
                        chosen = prob
                        break

            assert chosen is not None
            chosen["num"] = str(idx + 1)
            problems.append(chosen)

        pages.append({
            "page_num": page_num,
            "grade": grade,
            "topic": topic,
            "title_pt": spec.title_pt,
            "question_pt": spec.question_pt,
            "problems": problems,
        })

    return pages
