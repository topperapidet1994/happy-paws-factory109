"""
engine_v6.py
Happy Paws Learning — Worksheet Page & Problem Generator
(Clocks, Ten-Frames, Fractions, Number Lines, Compare, Picture Shapes/Fruits)
"""
from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Sequence

from curriculum_us_v6 import allowed_subformats, get_grade_spec, get_grade_topics

PICTURE_ICONS: List[str] = ["apple", "orange", "star", "heart", "circle", "triangle", "square"]
SHAPE_ICONS: List[str] = ["circle", "triangle", "square"]
FRUIT_ICONS: List[str] = ["apple", "orange", "star", "heart"]


def _spec_value(spec: Any, key: str, default: Any) -> Any:
    if isinstance(spec, dict):
        return spec.get(key, default)
    return getattr(spec, key, default)


def _is_picture_topic(topic: str) -> bool:
    t = topic.lower()
    return any(k in t for k in ("count", "picture", "shape", "fruit", "ten frame"))


def _make_options(correct: str, candidates: List[str], rng: random.Random) -> List[Dict[str, str]]:
    pool: List[str] = []
    for c in candidates:
        if c != correct and c not in pool:
            pool.append(c)
    rng.shuffle(pool)
    picked = [correct] + pool[:2]
    rng.shuffle(picked)
    letters = ["A", "B", "C"]
    return [{"letter": letters[i], "val": picked[i]} for i in range(len(picked))]


def _gen_picture_problem(
    grade: str,
    topic: str,
    subformat: str,
    num: int,
    rng: random.Random,
    used_sigs: set[str],
) -> Dict[str, Any]:
    grade_max = {"Pre-K": 5, "K": 10, "1": 12, "2": 15, "3": 18, "4": 20, "5": 20}.get(grade, 10)
    t_low = topic.lower()
    sf_low = subformat.lower()
    pool_icons = SHAPE_ICONS if "shape" in t_low or "shape" in sf_low else PICTURE_ICONS

    for _ in range(40):
        icon = rng.choice(pool_icons)

        if "compare" in t_low or "more" in sf_low or "less" in sf_low or "cmp" in sf_low:
            left_c = rng.randint(1, min(10, grade_max))
            right_c = rng.randint(1, min(10, grade_max))
            if rng.random() < 0.2:
                right_c = left_c
            sig = f"pic_cmp:{icon}:{left_c}:{right_c}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            sym = ">" if left_c > right_c else ("<" if left_c < right_c else "=")
            return {
                "num": num,
                "kind": "picture_compare",
                "icon": icon,
                "left_count": left_c,
                "right_count": right_c,
                "answer": sym,
            }

        if (
            "add" in sf_low
            or "sub" in sf_low
            or "math" in sf_low
            or ("count" not in sf_low and "frame" not in sf_low and rng.random() < 0.25)
        ):
            op = "+" if (grade in ("Pre-K", "K") or rng.random() < 0.65) else "-"
            if op == "+":
                a = rng.randint(1, max(2, grade_max // 2))
                b = rng.randint(1, max(2, min(6, grade_max - a)))
                ans = a + b
            else:
                a = rng.randint(2, min(12, grade_max))
                b = rng.randint(1, a - 1)
                ans = a - b
            sig = f"pic_math:{icon}:{a}:{op}:{b}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            return {
                "num": num,
                "kind": "picture_math",
                "icon": icon,
                "left_count": a,
                "right_count": b,
                "op": op,
                "answer": str(ans),
            }

        count = rng.randint(1, min(12, grade_max))
        sig = f"pic_count:{subformat}:{icon}:{count}"
        if sig in used_sigs:
            continue
        used_sigs.add(sig)

        if "mcq" in sf_low:
            cands = [str(max(0, count + d)) for d in (-2, -1, 1, 2, 3)]
            return {
                "num": num,
                "kind": "picture_count_mcq",
                "icon": icon,
                "count": count,
                "options": _make_options(str(count), cands, rng),
                "answer": str(count),
            }
        if "tf" in sf_low:
            is_true = rng.random() < 0.5
            shown = count if is_true else max(1, count + rng.choice([-1, 1, 2]))
            return {
                "num": num,
                "kind": "picture_count_tf",
                "icon": icon,
                "count": count,
                "shown": shown,
                "is_true": is_true,
                "answer": "True" if is_true else "False",
            }
        return {
            "num": num,
            "kind": "picture_count",
            "icon": icon,
            "count": count,
            "answer": str(count),
        }

    return {"num": num, "kind": "picture_count", "icon": "apple", "count": 3, "answer": "3"}


def _gen_compare_problem(grade: str, num: int, rng: random.Random, used_sigs: set[str]) -> Dict[str, Any]:
    cap = {"Pre-K": 10, "K": 20, "1": 99, "2": 200, "3": 500, "4": 999, "5": 9999}.get(grade, 99)
    for _ in range(40):
        a = rng.randint(10, min(90, cap))
        b = rng.randint(0, min(20, cap - a))
        lhs_val = a + b
        delta = rng.choice([-2, -1, 0, 1, 2])
        rhs_val = max(0, lhs_val + delta)
        sig = f"cmp:{a}:{b}:{rhs_val}"
        if sig in used_sigs:
            continue
        used_sigs.add(sig)
        sym = ">" if lhs_val > rhs_val else ("<" if lhs_val < rhs_val else "=")
        return {
            "num": num,
            "kind": "cmp",
            "left": f"{a} + {b}",
            "right": str(rhs_val),
            "answer": sym,
        }
    return {"num": num, "kind": "cmp", "left": "19 + 57", "right": "78", "answer": "<"}


def _gen_clock_problem(subformat: str, num: int, rng: random.Random, used_sigs: set[str]) -> Dict[str, Any]:
    sf = subformat.lower()
    for _ in range(40):
        hour = rng.randint(1, 12)
        minute = rng.choice([0, 30])
        period = rng.choice(["AM", "PM"])
        sig = f"clock:{sf}:{hour}:{minute}:{period}"
        if sig in used_sigs:
            continue
        used_sigs.add(sig)

        clean_time = f"{hour}:{minute:02d}"
        if "tf" in sf:
            is_true = rng.random() < 0.5
            alt_h = 12 if hour == 1 else hour - 1
            shown_time = clean_time if is_true else f"{alt_h}:{minute:02d}"
            return {
                "num": num,
                "kind": "clock_tf",
                "clock_hour": hour,
                "clock_minute": minute,
                "period": period,
                "shown_time": shown_time,
                "is_true": is_true,
                "answer": "True" if is_true else "False",
            }
        if "mcq" in sf:
            alt_m = 30 if minute == 0 else 0
            wrong1 = f"{hour}:{alt_m:02d}"
            wrong2 = f"{hour}:60"
            return {
                "num": num,
                "kind": "clock_mcq",
                "clock_hour": hour,
                "clock_minute": minute,
                "period": period,
                "options": _make_options(clean_time, [wrong1, wrong2, f"{12 if hour == 1 else hour - 1}:{minute:02d}"], rng),
                "answer": f"{clean_time} {period}",
            }
        return {
            "num": num,
            "kind": "clock_write",
            "clock_hour": hour,
            "clock_minute": minute,
            "period": period,
            "answer": f"{clean_time} {period}",
        }
    return {
        "num": num,
        "kind": "clock_write",
        "clock_hour": 3,
        "clock_minute": 0,
        "period": "AM",
        "answer": "3:00 AM",
    }


def _gen_math_problem(
    grade: str,
    topic: str,
    subformat: str,
    num: int,
    rng: random.Random,
    used_sigs: set[str],
) -> Dict[str, Any]:
    t_low = topic.lower()
    if _is_picture_topic(topic):
        return _gen_picture_problem(grade, topic, subformat, num, rng, used_sigs)
    if "compare" in t_low:
        return _gen_compare_problem(grade, num, rng, used_sigs)
    if "time" in t_low or "clock" in t_low:
        return _gen_clock_problem(subformat, num, rng, used_sigs)

    cap = {"Pre-K": 10, "K": 20, "1": 30, "2": 100, "3": 500, "4": 999, "5": 9999}.get(grade, 50)
    for _ in range(40):
        a = rng.randint(1, cap)
        b = rng.randint(1, cap)
        op = "-" if "sub" in t_low and a > b else "+"
        ans = a + b if op == "+" else a - b
        sig = f"eq:{a}:{op}:{b}"
        if sig in used_sigs:
            continue
        used_sigs.add(sig)
        return {
            "num": num,
            "kind": "eq",
            "left": str(a),
            "op": op,
            "right": str(b),
            "eq": "box",
            "answer": str(ans),
        }
    return {"num": num, "kind": "eq", "left": "2", "op": "+", "right": "3", "eq": "box", "answer": "5"}


def generate_pages_v6(
    grade: str,
    topics: Sequence[str],
    subformats: Optional[Sequence[str]],
    total_pages: int,
    seed: int,
) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    spec = get_grade_spec(grade)
    all_topics = list(topics) if topics else get_grade_topics(grade)
    probs_per_page = int(_spec_value(spec, "problems_per_page", 10))
    question_pt = int(_spec_value(spec, "question_pt", 16))

    pages: List[Dict[str, Any]] = []
    for p_idx in range(total_pages):
        topic = all_topics[p_idx % len(all_topics)]
        valid_sfs = allowed_subformats(topic)
        sf_pool = [s for s in (subformats or []) if s in valid_sfs] or valid_sfs
        subformat = sf_pool[p_idx % len(sf_pool)]

        used_sigs: set[str] = set()
        problems = [
            _gen_math_problem(grade, topic, subformat, q_idx + 1, rng, used_sigs)
            for q_idx in range(probs_per_page)
        ]
        pages.append(
            {
                "page_num": p_idx + 1,
                "grade": grade,
                "topic": topic,
                "question_pt": question_pt,
                "problems": problems,
            }
        )
    return pages
