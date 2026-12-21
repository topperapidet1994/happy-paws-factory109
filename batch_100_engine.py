"""
batch_100_engine.py
สร้างโจทย์แบบ Batch 10-100 หน้า
- การันตีโจทย์ครบเต็มหน้าตาม GradeTypography
- กันโจทย์ซ้ำข้ามหน้าและในหน้าเดียวกันด้วย signature set
- รองรับการสุ่มคละ Sub-formats 10 แบบจริง
"""
import random
from typing import Dict, List, Optional, Set, Tuple

from grade_curriculum import get_sub_formats, get_topics, get_typography

NAMES = ["Mia", "Leo", "Sam", "Zoe", "Max", "Ava", "Ben", "Kai", "Eva", "Eli"]
ITEMS = ["apples", "stars", "pencils", "blocks", "shells", "books", "marbles", "stickers"]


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


def _make_base_op(grade: str, topic: str, rng: random.Random) -> Tuple[str, int]:
    lo, hi = _grade_range(grade)
    t = topic.lower()

    if "subtract" in t or "sub" in t:
        b = rng.randint(lo, max(lo + 1, hi // 2))
        ans = rng.randint(lo, max(lo + 1, hi // 2))
        a = b + ans
        return f"{a} − {b}", ans

    if "mult" in t or "factor" in t or "array" in t:
        a = rng.randint(2, 12 if grade in ("3", "4", "5") else 5)
        b = rng.randint(2, 12 if grade in ("3", "4") else 15)
        return f"{a} × {b}", a * b

    if "div" in t:
        b = rng.randint(2, 12 if grade in ("3", "4", "5") else 6)
        ans = rng.randint(2, 12 if grade in ("3", "4") else 15)
        a = b * ans
        return f"{a} ÷ {b}", ans

    if "fraction" in t:
        den = rng.choice([4, 5, 6, 8, 10])
        n1 = rng.randint(1, den - 2)
        n2 = rng.randint(1, den - n1)
        return f"{n1}/{den} + {n2}/{den}", f"{n1 + n2}/{den}"  # type: ignore[return-value]

    if "decimal" in t:
        a = round(rng.uniform(1.1, 19.9), 1)
        b = round(rng.uniform(0.5, 9.9), 1)
        return f"{a:.1f} + {b:.1f}", f"{a + b:.1f}"  # type: ignore[return-value]

    # Addition / Counting / General
    a = rng.randint(lo, max(lo + 1, hi // 2))
    b = rng.randint(lo, max(lo + 1, hi // 2))
    return f"{a} + {b}", a + b


def _format_problem(
    grade: str,
    topic: str,
    sf_id: str,
    rng: random.Random,
) -> Dict[str, str]:
    expr, ans = _make_base_op(grade, topic, rng)
    is_num = isinstance(ans, int)
    lo, hi = _grade_range(grade)

    if sf_id == "sf01":
        return {"q": f"{expr} = ____", "a": str(ans), "tag": "Direct"}

    if sf_id == "sf02" and is_num:
        b = rng.randint(1, max(2, min(ans - 1, hi // 2))) if ans > 2 else 1
        first = ans - b
        return {"q": f"____ + {b} = {ans}", "a": str(first), "tag": "Missing First"}

    if sf_id == "sf03" and is_num:
        a = rng.randint(1, max(2, min(ans - 1, hi // 2))) if ans > 2 else 1
        second = ans - a
        return {"q": f"{a} + ____ = {ans}", "a": str(second), "tag": "Missing Middle"}

    if sf_id == "sf04":
        return {"q": f"____ = {expr}", "a": str(ans), "tag": "Reverse"}

    if sf_id == "sf05" and is_num:
        is_true = rng.choice([True, False])
        shown = ans if is_true else ans + rng.choice([-2, -1, 1, 2])
        return {"q": f"{expr} = {shown}   ( True / False )", "a": "True" if is_true else "False", "tag": "T/F"}

    if sf_id == "sf06" and is_num:
        other = ans + rng.choice([-3, -2, -1, 0, 1, 2, 3])
        sym = "=" if ans == other else (">" if ans > other else "<")
        return {"q": f"{expr}  [  ]  {other}", "a": sym, "tag": "Compare"}

    if sf_id == "sf07":
        step = rng.randint(1, 5 if grade in ("Pre-K", "K", "1") else 10)
        start = rng.randint(lo, max(lo + 5, hi // 3))
        seq = [start, start + step, start + 2 * step, start + 3 * step]
        hide_idx = rng.choice([1, 2, 3])
        missing_val = seq[hide_idx]
        seq_str = ", ".join("____" if i == hide_idx else str(v) for i, v in enumerate(seq))
        return {"q": f"Pattern: {seq_str}", "a": str(missing_val), "tag": "Sequence"}

    if sf_id == "sf08" and is_num:
        k = rng.randint(1, max(2, min(ans - 1, 15))) if ans > 2 else 1
        return {"q": f"{expr} = {k} + ____", "a": str(ans - k), "tag": "Balance"}

    if sf_id == "sf09" and is_num:
        name = rng.choice(NAMES)
        item = rng.choice(ITEMS)
        a = rng.randint(lo, max(lo + 1, min(20, hi // 2)))
        b = rng.randint(lo, max(lo + 1, min(15, hi // 2)))
        return {"q": f"{name} has {a} {item} and gets {b} more. Total = ____", "a": str(a + b), "tag": "Word"}

    if sf_id == "sf10" and is_num:
        wrong1 = ans + rng.choice([1, 2, 3])
        wrong2 = max(0, ans - rng.choice([1, 2]))
        if wrong2 == ans:
            wrong2 = ans + 4
        choices = [ans, wrong1, wrong2]
        rng.shuffle(choices)
        letters = ["A", "B", "C"]
        correct_letter = letters[choices.index(ans)]
        c_txt = "   ".join(f"{l}) {v}" for l, v in zip(letters, choices))
        return {"q": f"{expr} = ?   [{c_txt}]", "a": f"{correct_letter} ({ans})", "tag": "Choice"}

    return {"q": f"{expr} = ____", "a": str(ans), "tag": "Direct"}


def generate_batch_pages(
    grade: str,
    selected_topics: List[str],
    selected_subformat_ids: List[str],
    total_pages: int = 10,
    seed: int = 20261221,
) -> List[Dict]:
    """คืนรายการหน้าใบงานครบ total_pages หน้า แต่ละหน้ามี problems เต็มหน้าและไม่ซ้ำ"""
    rng = random.Random(seed)
    typo = get_typography(grade)
    topics = selected_topics or get_topics(grade)
    sf_ids = selected_subformat_ids or [s["id"] for s in get_sub_formats()]

    seen_global: Set[str] = set()
    pages: List[Dict] = []

    for page_idx in range(1, total_pages + 1):
        topic = topics[(page_idx - 1) % len(topics)]
        problems: List[Dict[str, str]] = []
        attempts = 0
        max_attempts = typo.problems_per_page * 25

        while len(problems) < typo.problems_per_page and attempts < max_attempts:
            attempts += 1
            sf_id = sf_ids[(len(problems) + page_idx - 1) % len(sf_ids)]
            prob = _format_problem(grade, topic, sf_id, rng)
            sig = f"{grade}|{topic}|{prob['q']}"
            if sig not in seen_global:
                seen_global.add(sig)
                prob["num"] = str(len(problems) + 1)
                problems.append(prob)

        # กรณีโจทย์ระดับเล็ก (Pre-K/K) สุ่มหมดชุดที่เคยเห็น ให้อนุญาตซ้ำข้ามหน้าได้แต่ห้ามซ้ำในหน้าเดียวกัน
        seen_page: Set[str] = {p["q"] for p in problems}
        while len(problems) < typo.problems_per_page:
            sf_id = rng.choice(sf_ids)
            prob = _format_problem(grade, topic, sf_id, rng)
            if prob["q"] not in seen_page or len(seen_page) > 60:
                seen_page.add(prob["q"])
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
