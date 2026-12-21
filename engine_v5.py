"""
engine_v5.py
เครื่องยนต์สร้างโจทย์ K-5 ตามหลักสูตร US Common Core
- เคารพชนิดหัวข้อจริง (Time, Ten Frames, Fractions, Place Value, Compare, Word, Ops)
- ห้ามซ้ำในหน้าเดียวกัน
- รองรับ 10-100 หน้า
"""
import random
from typing import Any, Dict, List, Set, Tuple

from curriculum_us_v5 import SUBFORMATS, TOPIC_DIRECTIONS, get_grade_spec, get_grade_topics

NAMES = ["Mia", "Leo", "Sam", "Zoe", "Max", "Ava", "Ben", "Kai", "Eva", "Eli"]
ITEMS = ["apples", "pencils", "stars", "blocks", "stickers", "shells", "books", "erasers"]


def _classify_topic(topic: str) -> str:
    t = topic.lower()
    if "time" in t or "clock" in t:
        return "clock"
    if "ten frame" in t or "counting" in t or "quantities" in t or "recognition" in t:
        return "ten_frame"
    if "compare" in t or "more or fewer" in t or "size comparison" in t:
        return "compare"
    if "fraction" in t:
        return "fraction"
    if "place value" in t or "expanded" in t or "powers of 10" in t or "rounding" in t:
        return "place_value"
    if "word problem" in t:
        return "word"
    if "subtract" in t or "subtrahend" in t:
        return "sub"
    if "mult" in t or "factor" in t or "array" in t or "product" in t or "volume" in t:
        return "mul"
    if "div" in t or "quotient" in t:
        return "div"
    return "add"


def _bounds(grade: str, topic: str) -> Tuple[int, int]:
    t = topic.lower()
    if "to 5" in t or "within 5" in t or "1-5" in t:
        return (0, 5)
    if "within 10" in t or "1-10" in t or "make 10" in t:
        return (0, 10)
    if "within 20" in t or "to 20" in t:
        return (0, 20)
    if "2-digit" in t:
        return (10, 99)
    if "3-digit" in t:
        return (100, 899)
    return {
        "Pre-K": (0, 5),
        "K": (0, 10),
        "1": (1, 20),
        "2": (10, 99),
        "3": (12, 199),
        "4": (25, 499),
        "5": (50, 999),
    }.get(grade, (0, 10))


def _build_problem(grade: str, topic: str, subformat: str, rng: random.Random, scale: float) -> Dict[str, Any]:
    mode = _classify_topic(topic)
    lo, hi = _bounds(grade, topic)

    if mode == "clock":
        hour = rng.randint(1, 12)
        if grade in ("Pre-K", "K"):
            minute = 0
        elif grade == "1":
            minute = rng.choice([0, 30])
        elif grade == "2":
            minute = rng.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55])
        else:
            minute = rng.randint(0, 59)
        ans = f"{hour}:{minute:02d}"
        if subformat == "mcq_bottom":
            w1 = f"{(hour % 12) + 1}:{minute:02d}"
            w2 = f"{hour}:{(minute + 15 if grade != 'K' else 30) % 60:02d}"
            opts = [ans, w1, w2]
            rng.shuffle(opts)
            letters = ["A", "B", "C"]
            return {
                "kind": "mcq",
                "clock_hour": hour,
                "clock_minute": minute,
                "prompt": "Choose the correct time:",
                "options": [{"letter": l, "val": v} for l, v in zip(letters, opts)],
                "answer": f"{letters[opts.index(ans)]} ({ans})",
            }
        return {
            "kind": "clock",
            "clock_hour": hour,
            "clock_minute": minute,
            "prompt": "Write the time:",
            "answer": ans,
        }

    if mode == "ten_frame":
        cap = 5 if grade == "Pre-K" else min(10, max(5, hi))
        cnt = rng.randint(1, cap)
        if subformat == "mcq_bottom":
            vals = sorted({cnt, max(1, cnt - 1), min(cap, cnt + 1)})
            while len(vals) < 3:
                vals.append((cnt + len(vals)) % cap + 1)
            rng.shuffle(vals)
            letters = ["A", "B", "C"]
            return {
                "kind": "mcq",
                "count": cnt,
                "scale": scale,
                "prompt": "How many dots?",
                "options": [{"letter": l, "val": str(v)} for l, v in zip(letters, vals[:3])],
                "answer": f"{letters[vals[:3].index(cnt)]} ({cnt})",
            }
        return {
            "kind": "ten_frame",
            "count": cnt,
            "scale": scale,
            "prompt": "Count the dots:",
            "answer": str(cnt),
        }

    if mode == "fraction":
        den = rng.choice([4, 5, 6, 8, 10])
        num = rng.randint(1, den - 1)
        ans = f"{num}/{den}"
        if subformat == "mcq_bottom":
            w1 = f"{min(den - 1, num + 1)}/{den}"
            w2 = f"{max(1, num - 1)}/{den}"
            opts = [ans, w1, w2]
            rng.shuffle(opts)
            letters = ["A", "B", "C"]
            return {
                "kind": "mcq",
                "den": den,
                "shaded": num,
                "prompt": "Which fraction is shaded?",
                "options": [{"letter": l, "val": v} for l, v in zip(letters, opts)],
                "answer": f"{letters[opts.index(ans)]} ({ans})",
            }
        return {
            "kind": "fraction",
            "den": den,
            "shaded": num,
            "prompt": "Write the shaded fraction:",
            "answer": ans,
        }

    if mode == "place_value":
        tens = rng.randint(1, 9)
        ones = rng.randint(0, 9)
        if grade in ("2", "3", "4", "5"):
            huns = rng.randint(1, 9)
            num_val = huns * 100 + tens * 10 + ones
            if subformat == "missing_middle":
                return {
                    "kind": "eq",
                    "left": f"{huns * 100} +",
                    "right": f"+ {ones}",
                    "op": "box",
                    "eq": str(num_val),
                    "answer": str(tens * 10),
                }
            return {
                "kind": "eq",
                "left": str(num_val),
                "op": "=",
                "right": f"{huns * 100} +",
                "eq": "box",
                "answer": f"{tens * 10} + {ones}",
            }
        num_val = tens * 10 + ones
        return {
            "kind": "eq",
            "left": f"{tens} tens + {ones} ones",
            "op": "=",
            "right": "",
            "eq": "box",
            "answer": str(num_val),
        }

    # Arithmetic modes (add, sub, mul, div, compare, word)
    if mode == "sub":
        ans = rng.randint(lo, hi)
        b = rng.randint(0, max(0, hi - ans))
        a = min(hi, ans + b)
        op, res = "−", a - b
    elif mode == "mul":
        cap = 5 if grade in ("Pre-K", "K", "1") else 12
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

    if subformat == "number_line_jump" and hi <= 20 and op in ("+", "−"):
        max_nl = 10 if hi <= 10 else 20
        start_v = min(max_nl, max(0, a))
        jump_v = min(max_nl - start_v if op == "+" else start_v, max(0, b))
        end_v = start_v + jump_v if op == "+" else start_v - jump_v
        return {
            "kind": "number_line",
            "max_nl": max_nl,
            "start": start_v,
            "end": end_v,
            "expr": f"{start_v} {op} {jump_v}",
            "answer": str(end_v),
        }

    if mode == "compare" or subformat == "compare_boxes":
        other = max(0, res + rng.choice([-2, -1, 0, 1, 2]))
        sym = "=" if res == other else (">" if res > other else "<")
        return {"kind": "cmp", "left": f"{a} {op} {b}", "right": str(other), "answer": sym}

    if subformat == "true_false_bottom":
        is_t = rng.choice([True, False])
        shown = res if is_t else max(0, res + rng.choice([-1, 1, 2]))
        if not is_t and shown == res:
            shown = res + 1
        return {"kind": "tf", "question": f"{a} {op} {b} = {shown}", "answer": "True" if is_t else "False"}

    if subformat == "mcq_bottom":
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

    if mode == "word" or subformat == "word_problem_box":
        name = rng.choice(NAMES)
        item = rng.choice(ITEMS)
        verb = "gives away" if mode == "sub" else "gets"
        return {
            "kind": "word",
            "question": f"{name} has {a} {item} and {verb} {b} more. How many now?",
            "answer": str(res),
        }

    if subformat == "missing_first" and op == "+":
        return {"kind": "eq", "left": "box", "op": "+", "right": str(b), "eq": str(res), "answer": str(a)}
    if subformat == "missing_middle" and op == "+":
        return {"kind": "eq", "left": str(a), "op": "+", "right": "box", "eq": str(res), "answer": str(b)}

    return {"kind": "eq", "left": str(a), "op": op, "right": str(b), "eq": "box", "answer": str(res)}


def generate_pages_v5(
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
        mode = _classify_topic(topic)
        directions = TOPIC_DIRECTIONS.get(mode, TOPIC_DIRECTIONS["add"])
        seen_in_page: Set[str] = set()
        problems: List[Dict[str, Any]] = []

        for idx in range(spec.problems_per_page):
            chosen: Dict[str, Any] | None = None
            for _ in range(140):
                sf = sf_pool[(idx + page_num) % len(sf_pool)] if rng.random() < 0.35 else rng.choice(sf_pool)
                prob = _build_problem(grade, topic, sf, rng, spec.visual_scale)
                sig = f"{prob['kind']}:{prob.get('question','')}:{prob.get('expr','')}:{prob.get('left','')}:{prob.get('answer','')}"
                if sig not in seen_in_page and sig not in seen_global:
                    seen_in_page.add(sig)
                    seen_global.add(sig)
                    chosen = prob
                    break

            if chosen is None:
                for attempt in range(250):
                    sf = rng.choice(sf_pool)
                    prob = _build_problem(grade, topic, sf, rng, spec.visual_scale)
                    sig = f"{prob['kind']}:{prob.get('question','')}:{prob.get('expr','')}:{prob.get('left','')}:{prob.get('answer','')}"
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
            "directions": directions,
            "title_pt": spec.title_pt,
            "question_pt": spec.question_pt,
            "min_row_height_px": spec.min_row_height_px,
            "problems": problems,
        })

    return pages
