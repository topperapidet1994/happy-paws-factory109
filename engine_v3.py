"""
engine_v4.py
เครื่องยนต์สร้างโจทย์ K-5 ที่ผูกกับ Topic จริง (ไม่หลุดไปเป็นบวกในเรื่องเวลา/Ten Frames)
- รองรับ 10 รูปแบบย่อยจริง
- ห้ามซ้ำในหน้าเดียวกัน และลดการซ้ำข้ามหน้า
"""
import random
from typing import Any, Dict, List, Set, Tuple

from curriculum_v2 import SUBFORMATS, get_grade_spec, get_grade_topics

NAMES = ["Mia", "Leo", "Sam", "Zoe", "Max", "Ava", "Ben", "Kai", "Eva", "Eli"]
OBJECTS = ["apples", "stars", "blocks", "shells", "books", "stickers", "pencils", "donuts"]


def _topic_mode(topic: str) -> str:
    t = topic.lower()
    if "time" in t or "clock" in t:
        return "clock"
    if "ten frame" in t or "count" in t or "dots" in t or "trace" in t:
        return "ten_frame"
    if "compare" in t or "more or less" in t:
        return "compare"
    if "subtract" in t or "sub" in t:
        return "sub"
    if "mult" in t or "array" in t or "factor" in t:
        return "mul"
    if "div" in t:
        return "div"
    if "word" in t:
        return "word"
    if "fraction" in t:
        return "fraction"
    return "add"


def _bounds(grade: str, topic: str) -> Tuple[int, int]:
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


def _build_problem(grade: str, topic: str, subformat: str, rng: random.Random, scale: float) -> Dict[str, Any]:
    mode = _topic_mode(topic)
    lo, hi = _bounds(grade, topic)

    if mode == "clock":
        hour = rng.randint(1, 12)
        minute = 0 if grade in ("Pre-K", "K", "1") else rng.choice([0, 15, 30, 45, 5, 10, 20, 25, 35, 40, 50, 55])
        ans_str = f"{hour}:{minute:02d}"
        if subformat == "multiple_choice":
            wrong1 = f"{(hour % 12) + 1}:{minute:02d}"
            wrong2 = f"{hour}:{(minute + 30) % 60:02d}"
            opts = [ans_str, wrong1, wrong2]
            rng.shuffle(opts)
            letters = ["A", "B", "C"]
            return {
                "kind": "mcq",
                "clock_hour": hour,
                "clock_minute": minute,
                "question": "Which time does the clock show?",
                "options": [{"letter": l, "val": v} for l, v in zip(letters, opts)],
                "answer": f"{letters[opts.index(ans_str)]} ({ans_str})",
            }
        return {
            "kind": "clock",
            "clock_hour": hour,
            "clock_minute": minute,
            "question": "Read the clock and write the time:",
            "answer": ans_str,
        }

    if mode == "ten_frame":
        cap = 5 if grade == "Pre-K" else min(10, max(5, hi))
        cnt = rng.randint(1, cap)
        if subformat == "multiple_choice":
            vals = sorted({cnt, max(1, cnt - 1 if cnt > 1 else cnt + 1), min(cap, cnt + 1 if cnt < cap else cnt - 1)})
            while len(vals) < 3:
                vals.append((vals[-1] % cap) + 1)
            rng.shuffle(vals)
            letters = ["A", "B", "C"]
            return {
                "kind": "mcq",
                "count": cnt,
                "scale": scale,
                "question": "How many dots are in the ten frame?",
                "options": [{"letter": l, "val": str(v)} for l, v in zip(letters, vals[:3])],
                "answer": f"{letters[vals[:3].index(cnt)]} ({cnt})",
            }
        return {
            "kind": "ten_frame",
            "count": cnt,
            "scale": scale,
            "question": "Count the dots and write the number:",
            "answer": str(cnt),
        }

    # Arithmetic modes
    if mode == "sub":
        ans = rng.randint(lo, hi)
        b = rng.randint(0, max(0, hi - ans))
        a = min(hi, ans + b)
        op, res = "−", a - b
    elif mode == "mul":
        cap = 5 if grade in ("Pre-K", "K", "1", "2") else 12
        a, b = rng.randint(1, cap), rng.randint(1, cap)
        op, res = "×", a * b
    elif mode == "div":
        cap = 6 if grade in ("Pre-K", "K", "1", "2", "3") else 12
        b, res = rng.randint(1, cap), rng.randint(1, cap)
        a = b * res
        op = "÷"
    else:
        a = rng.randint(lo, hi)
        b = rng.randint(0, max(0, hi - a))
        op, res = "+", a + b

    if mode == "compare" or subformat == "compare_box":
        other = max(0, res + rng.choice([-2, -1, 0, 1, 2]))
        sym = "=" if res == other else (">" if res > other else "<")
        return {
            "kind": "cmp",
            "left": f"{a} {op} {b}",
            "right": str(other),
            "answer": sym,
        }

    if subformat == "multiple_choice":
        cands = {res}
        for d in (-2, -1, 1, 2, 3):
            v = res + d
            if 0 <= v <= max(10, hi):
                cands.add(v)
            if len(cands) >= 3:
                break
        while len(cands) < 3:
            cands.add(res + len(cands) + 1)
        opts = list(cands)[:3]
        rng.shuffle(opts)
        letters = ["A", "B", "C"]
        return {
            "kind": "mcq",
            "question": f"{a} {op} {b} = ?",
            "options": [{"letter": l, "val": str(v)} for l, v in zip(letters, opts)],
            "answer": f"{letters[opts.index(res)]} ({res})",
        }

    if subformat == "true_false":
        is_t = rng.choice([True, False])
        shown = res if is_t else max(0, res + rng.choice([-1, 1, 2]))
        if not is_t and shown == res:
            shown = res + 1
        return {
            "kind": "tf",
            "question": f"{a} {op} {b} = {shown}",
            "answer": "True" if is_t else "False",
        }

    if mode == "word" or subformat == "word_problem":
        name = rng.choice(NAMES)
        obj = rng.choice(OBJECTS)
        verb = "gives away" if mode == "sub" else "gets"
        return {
            "kind": "word",
            "question": f"{name} has {a} {obj} and {verb} {b} more.",
            "answer": str(res),
        }

    if subformat == "missing_first" and op == "+":
        return {"kind": "eq", "left": "box", "op": "+", "right": str(b), "eq": str(res), "answer": str(a)}
    if subformat == "missing_middle" and op == "+":
        return {"kind": "eq", "left": str(a), "op": "+", "right": "box", "eq": str(res), "answer": str(b)}

    return {"kind": "eq", "left": str(a), "op": op, "right": str(b), "eq": "box", "answer": str(res)}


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
            for _ in range(140):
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
