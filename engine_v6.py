"""
engine_v6.py
เครื่องยนต์สร้างโจทย์ K-5 ที่บังคับให้โจทย์ตรงกับ Topic และ Sub-formats ที่เลือกจริง
"""
import random
from typing import Any, Dict, List, Set, Tuple

from curriculum_us_v6 import (
    allowed_subformats,
    build_directions,
    classify_topic,
    get_grade_spec,
    get_grade_topics,
)

NAMES = ["Mia", "Leo", "Sam", "Zoe", "Max", "Ava", "Ben", "Kai", "Eva", "Eli"]
ITEMS = ["apples", "pencils", "stars", "blocks", "stickers", "shells", "books", "erasers"]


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
    return {"Pre-K": (0, 5), "K": (0, 10), "1": (1, 20), "2": (10, 99), "3": (12, 199), "4": (25, 499), "5": (50, 999)}.get(grade, (0, 10))


def _build_problem(grade: str, topic: str, sf: str, rng: random.Random) -> Dict[str, Any]:
    mode = classify_topic(topic)
    lo, hi = _bounds(grade, topic)

    if mode == "clock":
        hour = rng.randint(1, 12)
        minute = 0 if grade in ("Pre-K", "K") else (rng.choice([0, 30]) if grade == "1" else rng.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55]))
        ans = f"{hour}:{minute:02d}"
        if sf == "clock_mcq":
            w1 = f"{(hour % 12) + 1}:{minute:02d}"
            w2 = f"{hour}:{(minute + 30 if grade in ('Pre-K', 'K', '1') else (minute + 15) % 60):02d}"
            opts = [ans, w1, w2]
            rng.shuffle(opts)
            letters = ["A", "B", "C"]
            return {"kind": "clock_mcq", "clock_hour": hour, "clock_minute": minute, "options": [{"letter": l, "val": v} for l, v in zip(letters, opts)], "answer": f"{letters[opts.index(ans)]} ({ans})"}
        if sf == "clock_tf":
            is_t = rng.choice([True, False])
            shown = ans if is_t else f"{(hour % 12) + 1}:{minute:02d}"
            return {"kind": "clock_tf", "clock_hour": hour, "clock_minute": minute, "shown_time": shown, "answer": "True" if is_t else "False"}
        return {"kind": "clock", "clock_hour": hour, "clock_minute": minute, "answer": ans}

    if mode == "ten_frame":
        cap = 5 if grade == "Pre-K" else min(10, max(5, hi))
        cnt = rng.randint(1, cap)
        if sf == "ten_frame_mcq":
            vals = sorted({cnt, max(1, cnt - 1), min(cap, cnt + 1)})
            while len(vals) < 3:
                vals.append((cnt + len(vals)) % cap + 1)
            rng.shuffle(vals)
            letters = ["A", "B", "C"]
            return {"kind": "ten_frame_mcq", "count": cnt, "options": [{"letter": l, "val": str(v)} for l, v in zip(letters, vals[:3])], "answer": f"{letters[vals[:3].index(cnt)]} ({cnt})"}
        if sf == "ten_frame_tf":
            is_t = rng.choice([True, False])
            shown = cnt if is_t else (cnt + 1 if cnt < cap else cnt - 1)
            return {"kind": "ten_frame_tf", "count": cnt, "shown": shown, "answer": "True" if is_t else "False"}
        return {"kind": "ten_frame", "count": cnt, "answer": str(cnt)}

    if mode == "fraction":
        den = rng.choice([4, 5, 6, 8, 10])
        num = rng.randint(1, den - 1)
        ans = f"{num}/{den}"
        if sf == "fraction_mcq":
            opts = [ans, f"{min(den-1, num+1)}/{den}", f"{max(1, num-1)}/{den}"]
            rng.shuffle(opts)
            letters = ["A", "B", "C"]
            return {"kind": "fraction_mcq", "den": den, "shaded": num, "options": [{"letter": l, "val": v} for l, v in zip(letters, opts)], "answer": f"{letters[opts.index(ans)]} ({ans})"}
        if sf == "fraction_tf":
            is_t = rng.choice([True, False])
            shown = ans if is_t else f"{min(den-1, num+1)}/{den}"
            return {"kind": "fraction_tf", "den": den, "shaded": num, "shown": shown, "answer": "True" if is_t else "False"}
        return {"kind": "fraction", "den": den, "shaded": num, "answer": ans}

    if mode == "place_value":
        tens = rng.randint(1, 9)
        ones = rng.randint(0, 9)
        huns = rng.randint(1, 9) if grade in ("2", "3", "4", "5") else 0
        val = huns * 100 + tens * 10 + ones
        if sf == "pv_missing" and huns > 0:
            return {"kind": "eq", "left": f"{huns*100} +", "op": "box", "right": f"+ {ones}", "eq": str(val), "answer": str(tens*10)}
        if sf == "pv_mcq":
            ans = str(val)
            opts = [ans, str(val + 10), str(max(1, val - 10))]
            rng.shuffle(opts)
            letters = ["A", "B", "C"]
            prompt = f"{huns*100} + {tens*10} + {ones}" if huns > 0 else f"{tens} tens + {ones} ones"
            return {"kind": "mcq", "question": prompt, "options": [{"letter": l, "val": v} for l, v in zip(letters, opts)], "answer": f"{letters[opts.index(ans)]} ({ans})"}
        prompt = f"{huns*100} + {tens*10} + {ones} =" if huns > 0 else f"{tens} tens + {ones} ones ="
        return {"kind": "eq", "left": prompt, "op": "", "right": "", "eq": "box", "answer": str(val)}

    t_low = topic.lower()
    if "subtract" in t_low or "subtrahend" in t_low:
        res = rng.randint(lo, hi)
        b = rng.randint(0, max(0, hi - res))
        a = min(hi, res + b)
        op, ans = "−", a - b
    elif "mult" in t_low or "factor" in t_low or "array" in t_low or "volume" in t_low:
        cap = 5 if grade in ("Pre-K", "K", "1") else 12
        a, b = rng.randint(1, cap), rng.randint(1, cap)
        op, ans = "×", a * b
    elif "div" in t_low or "quotient" in t_low:
        cap = 6 if grade in ("Pre-K", "K", "1", "2", "3") else 12
        b, ans = rng.randint(1, cap), rng.randint(1, cap)
        a = b * ans
        op = "÷"
    else:
        a = rng.randint(lo, hi)
        b = rng.randint(0, max(0, hi - a))
        op, ans = "+", a + b

    if mode == "compare":
        other = max(0, ans + rng.choice([-2, -1, 0, 1, 2]))
        sym = "=" if ans == other else (">" if ans > other else "<")
        if sf == "compare_mcq":
            opts = ["<", "=", ">"]
            return {"kind": "mcq", "question": f"{a} {op} {b}  ?  {other}", "options": [{"letter": l, "val": v} for l, v in zip(["A", "B", "C"], opts)], "answer": f"{['A','B','C'][opts.index(sym)]} ({sym})"}
        if sf == "compare_tf":
            shown_sym = rng.choice(["<", "=", ">"])
            return {"kind": "tf", "question": f"{a} {op} {b} {shown_sym} {other}", "answer": "True" if shown_sym == sym else "False"}
        return {"kind": "cmp", "left": f"{a} {op} {b}", "right": str(other), "answer": sym}

    if mode == "word":
        name = rng.choice(NAMES)
        item = rng.choice(ITEMS)
        verb = "gives away" if op == "−" else "gets"
        q = f"{name} has {a} {item} and {verb} {b}."
        if sf == "word_mcq":
            opts = [str(ans), str(ans + 1), str(max(0, ans - 1))]
            rng.shuffle(opts)
            letters = ["A", "B", "C"]
            return {"kind": "mcq", "question": q, "options": [{"letter": l, "val": v} for l, v in zip(letters, opts)], "answer": f"{letters[opts.index(str(ans))]} ({ans})"}
        return {"kind": "word", "question": q, "answer": str(ans)}

    if sf == "number_line_jump" and hi <= 20 and op in ("+", "−"):
        max_nl = 10 if hi <= 10 else 20
        start_v = min(max_nl, max(0, a))
        jump_v = min(max_nl - start_v if op == "+" else start_v, max(0, b))
        end_v = start_v + jump_v if op == "+" else start_v - jump_v
        return {"kind": "number_line", "max_nl": max_nl, "expr": f"{start_v} {op} {jump_v}", "answer": str(end_v)}
    if sf == "missing_first" and op == "+":
        return {"kind": "eq", "left": "box", "op": "+", "right": str(b), "eq": str(ans), "answer": str(a)}
    if sf == "missing_middle" and op == "+":
        return {"kind": "eq", "left": str(a), "op": "+", "right": "box", "eq": str(ans), "answer": str(b)}
    if sf == "tf_bottom":
        is_t = rng.choice([True, False])
        shown = ans if is_t else max(0, ans + rng.choice([-1, 1, 2]))
        if not is_t and shown == ans:
            shown = ans + 1
        return {"kind": "tf", "question": f"{a} {op} {b} = {shown}", "answer": "True" if is_t else "False"}
    if sf == "mcq_bottom":
        opts = [str(ans), str(ans + 1), str(max(0, ans - 1))]
        rng.shuffle(opts)
        letters = ["A", "B", "C"]
        return {"kind": "mcq", "question": f"{a} {op} {b} = ?", "options": [{"letter": l, "val": v} for l, v in zip(letters, opts)], "answer": f"{letters[opts.index(str(ans))]} ({ans})"}
    return {"kind": "eq", "left": str(a), "op": op, "right": str(b), "eq": "box", "answer": str(ans)}


def generate_pages_v6(
    grade: str,
    topics: List[str],
    subformat_override: List[str] | None,
    total_pages: int,
    seed: int,
) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    spec = get_grade_spec(grade)
    topic_pool = topics or get_grade_topics(grade)
    seen_global: Set[str] = set()
    pages: List[Dict[str, Any]] = []

    for page_num in range(1, total_pages + 1):
        topic = topic_pool[(page_num - 1) % len(topic_pool)]
        valid_sfs = allowed_subformats(topic)
        sf_pool = [s for s in (subformat_override or valid_sfs) if s in valid_sfs] or valid_sfs
        directions = build_directions(topic, sf_pool)

        seen_in_page: Set[str] = set()
        problems: List[Dict[str, Any]] = []

        for idx in range(spec.problems_per_page):
            chosen: Dict[str, Any] | None = None
            for _ in range(140):
                sf = sf_pool[(idx + page_num) % len(sf_pool)] if rng.random() < 0.4 else rng.choice(sf_pool)
                prob = _build_problem(grade, topic, sf, rng)
                sig = f"{prob['kind']}:{prob.get('clock_hour','')}:{prob.get('clock_minute','')}:{prob.get('count','')}:{prob.get('question','')}:{prob.get('expr','')}:{prob.get('left','')}:{prob.get('answer','')}"
                if sig not in seen_in_page and sig not in seen_global:
                    seen_in_page.add(sig)
                    seen_global.add(sig)
                    chosen = prob
                    break
            if chosen is None:
                for attempt in range(200):
                    sf = rng.choice(sf_pool)
                    prob = _build_problem(grade, topic, sf, rng)
                    sig = f"{prob['kind']}:{prob.get('clock_hour','')}:{prob.get('clock_minute','')}:{prob.get('count','')}:{prob.get('question','')}:{prob.get('expr','')}:{prob.get('left','')}:{prob.get('answer','')}"
                    if sig not in seen_in_page or attempt > 160:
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
            "grid_budget_px": spec.grid_budget_px,
            "problems": problems,
        })

    return pages
