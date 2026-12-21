"""
batch_100_engine.py
เครื่องยนต์สร้างโจทย์ 10-100 หน้า สไตล์ใบงานพิมพ์ TPT (มีชนิดโจทย์ภาพ/ตารางจริง)
"""
import random
from typing import Any, Dict, List, Set, Tuple

from grade_curriculum import get_sub_formats, get_topics, get_typography

NAMES = ["Mia", "Leo", "Sam", "Zoe", "Max", "Ava", "Ben", "Kai", "Eva", "Eli"]
ITEMS = ["apples", "stars", "pencils", "blocks", "shells", "books", "stickers", "donuts"]


def _grade_range(grade: str) -> Tuple[int, int]:
    return {
        "Pre-K": (1, 5),
        "K":     (1, 10),
        "1":     (2, 20),
        "2":     (10, 99),
        "3":     (12, 199),
        "4":     (20, 499),
        "5":     (50, 999),
    }.get(grade, (1, 10))


def _choose_visual_kind(grade: str, topic: str, sf_id: str, rng: random.Random) -> str:
    t = topic.lower()
    if "ten frame" in t or "count" in t or grade == "Pre-K":
        return "ten_frame"
    if "time" in t or "clock" in t:
        return "clock"
    if "fraction" in t:
        return "fraction_bar"
    if "array" in t or "mult" in t and grade in ("2", "3"):
        return "array_grid"
    if "number line" in t or (grade == "K" and sf_id in ("sf01", "sf02", "sf03")):
        return "number_line"
    if sf_id == "sf06":
        return "compare_box"
    if sf_id == "sf09":
        return "word_box"
    if sf_id == "sf10":
        return "mcq"
    if grade in ("2", "3", "4", "5") and sf_id in ("sf01", "sf04"):
        return "vertical"
    return rng.choice(["missing_box", "vertical"])


def _build_problem(grade: str, topic: str, sf_id: str, rng: random.Random) -> Dict[str, Any]:
    lo, hi = _grade_range(grade)
    t = topic.lower()
    kind = _choose_visual_kind(grade, topic, sf_id, rng)

    # 1) Clock
    if kind == "clock":
        hour = rng.randint(1, 12)
        minute = 0 if grade in ("Pre-K", "K", "1") else rng.choice([0, 15, 30, 45, 5, 10, 20, 25, 35, 40, 50, 55])
        return {
            "kind": "clock",
            "hour": hour,
            "minute": minute,
            "prompt": "Write the time:",
            "a": f"{hour}:{minute:02d}",
        }

    # 2) Fraction Bar
    if kind == "fraction_bar":
        den = rng.choice([4, 5, 6, 8, 10])
        num = rng.randint(1, den - 1)
        return {
            "kind": "fraction_bar",
            "den": den,
            "shaded": num,
            "prompt": "Shade / Write fraction:",
            "a": f"{num}/{den}",
        }

    # 3) Ten Frame / Counting
    if kind == "ten_frame":
        max_n = 5 if grade == "Pre-K" else (10 if grade == "K" else 20)
        count = rng.randint(1, max_n)
        frames = 1 if count <= 10 else 2
        return {
            "kind": "ten_frame",
            "count": count,
            "frames": frames,
            "prompt": "Count the dots:",
            "a": str(count),
        }

    # 4) Array Grid
    if kind == "array_grid":
        rows = rng.randint(2, 5)
        cols = rng.randint(2, 6)
        return {
            "kind": "array_grid",
            "rows": rows,
            "cols": cols,
            "prompt": f"{rows} rows × {cols} cols =",
            "a": str(rows * cols),
        }

    # 5) Number Line (0..10 or 0..20)
    if kind == "number_line":
        max_nl = 10 if grade in ("Pre-K", "K") else 20
        start = rng.randint(0, max_nl - 4)
        jump = rng.randint(1, min(4, max_nl - start))
        is_sub = "subtract" in t or "sub" in t
        if is_sub:
            ans = start
            start_val = start + jump
            op_sym = "−"
            expr = f"{start_val} − {jump}"
            a_val = ans
        else:
            op_sym = "+"
            expr = f"{start} + {jump}"
            a_val = start + jump
        return {
            "kind": "number_line",
            "max_nl": max_nl,
            "start": start_val if is_sub else start,
            "end": a_val,
            "expr": expr,
            "a": str(a_val),
        }

    # Base arithmetic for vertical / compare / missing / word / mcq
    if "subtract" in t or "sub" in t:
        b = rng.randint(lo, max(lo + 1, hi // 2))
        ans = rng.randint(lo, max(lo + 1, hi // 2))
        a = b + ans
        op = "−"
    elif "mult" in t or "factor" in t:
        a = rng.randint(2, 12 if grade in ("3", "4", "5") else 5)
        b = rng.randint(2, 12 if grade in ("3", "4") else 10)
        ans = a * b
        op = "×"
    elif "div" in t:
        b = rng.randint(2, 12 if grade in ("3", "4", "5") else 6)
        ans = rng.randint(2, 12 if grade in ("3", "4") else 10)
        a = b * ans
        op = "÷"
    else:
        a = rng.randint(lo, max(lo + 1, hi // 2))
        b = rng.randint(lo, max(lo + 1, hi // 2))
        ans = a + b
        op = "+"

    if kind == "vertical":
        return {"kind": "vertical", "top": a, "op": op, "bottom": b, "a": str(ans)}

    if kind == "compare_box":
        other = ans + rng.choice([-3, -2, -1, 0, 1, 2, 3])
        sym = "=" if ans == other else (">" if ans > other else "<")
        return {"kind": "compare_box", "left": f"{a} {op} {b}", "right": str(other), "a": sym}

    if kind == "word_box":
        name = rng.choice(NAMES)
        item = rng.choice(ITEMS)
        wa = rng.randint(2, 12 if grade in ("K", "1") else 45)
        wb = rng.randint(1, 10 if grade in ("K", "1") else 35)
        if "subtract" in t or "sub" in t:
            if wb >= wa:
                wa, wb = wb + 4, wa
            text = f"{name} has {wa} {item}. {wb} are given away. How many are left?"
            ans_w = wa - wb
        else:
            text = f"{name} has {wa} {item} and gets {wb} more. How many in all?"
            ans_w = wa + wb
        return {"kind": "word_box", "text": text, "a": str(ans_w)}

    if kind == "mcq":
        w1 = ans + rng.choice([1, 2, 3])
        w2 = max(0, ans - rng.choice([1, 2]))
        if w2 == ans:
            w2 = ans + 4
        opts = [ans, w1, w2]
        rng.shuffle(opts)
        letters = ["A", "B", "C"]
        ans_letter = letters[opts.index(ans)]
        return {
            "kind": "mcq",
            "expr": f"{a} {op} {b} =",
            "options": list(zip(letters, opts)),
            "a": f"{ans_letter} ({ans})",
        }

    # missing_box
    if sf_id == "sf02" and op == "+":
        return {"kind": "missing_box", "left": "___", "op": "+", "right": str(b), "eq": str(ans), "a": str(a)}
    if sf_id == "sf03" and op == "+":
        return {"kind": "missing_box", "left": str(a), "op": "+", "right": "___", "eq": str(ans), "a": str(b)}
    return {"kind": "missing_box", "left": str(a), "op": op, "right": str(b), "eq": "___", "a": str(ans)}


def _problem_sig(p: Dict[str, Any]) -> str:
    k = p.get("kind")
    if k == "vertical":
        return f"v:{p['top']}{p['op']}{p['bottom']}"
    if k == "clock":
        return f"c:{p['hour']}:{p['minute']}"
    if k == "fraction_bar":
        return f"f:{p['shaded']}/{p['den']}"
    if k == "ten_frame":
        return f"tf:{p['count']}/{p['frames']}"
    if k == "array_grid":
        return f"ar:{p['rows']}x{p['cols']}"
    if k == "number_line":
        return f"nl:{p['expr']}"
    if k == "compare_box":
        return f"cmp:{p['left']}vs{p['right']}"
    if k == "word_box":
        return f"w:{p['text']}"
    if k == "mcq":
        return f"mcq:{p['expr']}"
    return f"mb:{p['left']}{p['op']}{p['right']}={p['eq']}"


def generate_batch_pages(
    grade: str,
    selected_topics: List[str],
    selected_subformat_ids: List[str],
    total_pages: int = 10,
    seed: int = 20261221,
) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    typo = get_typography(grade)
    topics = selected_topics or get_topics(grade)
    sf_ids = selected_subformat_ids or [s["id"] for s in get_sub_formats()]

    seen_global: Set[str] = set()
    pages: List[Dict[str, Any]] = []

    for page_idx in range(1, total_pages + 1):
        topic = topics[(page_idx - 1) % len(topics)]
        problems: List[Dict[str, Any]] = []
        attempts = 0
        max_attempts = typo.problems_per_page * 30

        while len(problems) < typo.problems_per_page and attempts < max_attempts:
            attempts += 1
            sf_id = sf_ids[(len(problems) + page_idx - 1) % len(sf_ids)]
            prob = _build_problem(grade, topic, sf_id, rng)
            sig = f"{grade}|{topic}|{_problem_sig(prob)}"
            if sig not in seen_global:
                seen_global.add(sig)
                prob["num"] = str(len(problems) + 1)
                problems.append(prob)

        seen_page: Set[str] = {_problem_sig(p) for p in problems}
        while len(problems) < typo.problems_per_page:
            sf_id = rng.choice(sf_ids)
            prob = _build_problem(grade, topic, sf_id, rng)
            sig = _problem_sig(prob)
            if sig not in seen_page or len(seen_page) > 80:
                seen_page.add(sig)
                prob["num"] = str(len(problems) + 1)
                problems.append(prob)

        pages.append({
            "page_no": page_idx,
            "grade": grade,
            "topic": topic,
            "title_pt": typo.title_pt,
            "question_pt": typo.question_pt,
            "sub_pt": typo.sub_pt,
            "row_padding_px": typo.row_padding_px,
            "problems": problems,
        })

    return pages
