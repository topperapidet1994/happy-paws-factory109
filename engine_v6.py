"""
engine_v6.py
Happy Paws Learning — Distinct Multi-Topic Math Problem Generator (Pre-K to Grade 5)
"""
from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Sequence

from curriculum_us_v6 import allowed_subformats, get_grade_spec, get_grade_topics

SHAPE_ITEMS: List[tuple[str, str, int]] = [
    ("circle", "Circle", 0),
    ("triangle", "Triangle", 3),
    ("square", "Square", 4),
    ("star", "Star", 5),
    ("heart", "Heart", 0),
]
FRUIT_ICONS: List[str] = ["apple", "orange", "star", "heart"]
PATTERN_ICONS: List[str] = ["circle", "square", "triangle", "star", "heart"]


def _spec_value(spec: Any, key: str, default: Any) -> Any:
    if isinstance(spec, dict):
        return spec.get(key, default)
    return getattr(spec, key, default)


def _mcq(correct: str, distractors: List[str], rng: random.Random) -> List[Dict[str, str]]:
    pool: List[str] = []
    for d in distractors:
        s = str(d)
        if s != correct and s not in pool:
            pool.append(s)
    rng.shuffle(pool)
    picked = [correct] + pool[:2]
    rng.shuffle(picked)
    return [{"letter": ["A", "B", "C"][i], "val": picked[i]} for i in range(len(picked))]


def _gen_problem(
    grade: str,
    topic: str,
    subformat: str,
    num: int,
    rng: random.Random,
    used_sigs: set[str],
) -> Dict[str, Any]:
    spec = get_grade_spec(grade)
    max_num = int(_spec_value(spec, "max_num", 100))
    t = topic.lower()
    sf = subformat.lower()

    for _ in range(80):
        # 1) Ten Frames
        if "ten frame" in t or "ten frame" in sf:
            hi = 5 if grade == "Pre-K" else 10
            cnt = ((num - 1) % hi) + 1 if num <= hi else rng.randint(1, hi)
            sig = f"tf_grid:{num}:{cnt}:{sf}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "ten_frame_mcq",
                    "count": cnt,
                    "options": _mcq(str(cnt), [str(max(1, cnt + d)) for d in (-2, -1, 1, 2, 3)], rng),
                    "answer": str(cnt),
                }
            if "t/f" in sf:
                is_true = rng.random() < 0.5
                shown = cnt if is_true else max(1, min(hi, cnt + rng.choice([-1, 1, 2])))
                return {
                    "num": num,
                    "kind": "ten_frame_tf",
                    "count": cnt,
                    "shown": shown,
                    "answer": "True" if is_true else "False",
                }
            return {"num": num, "kind": "ten_frame", "count": cnt, "answer": str(cnt)}

        # 2) Shapes & Repeating Patterns
        if "shape" in t and ("ident" in t or "sides" in t):
            is_sides = "sides" in t
            pool_items = SHAPE_ITEMS[:4]
            icon, name, sides = pool_items[(num - 1) % len(pool_items)]
            correct_val = str(sides) if is_sides else name
            pool = ["0", "3", "4", "5"] if is_sides else [x[1] for x in pool_items]
            sig = f"shape:{num}:{icon}:{sf}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "t/f" in sf:
                wrong_val = rng.choice([v for v in pool if v != correct_val])
                is_true = rng.random() < 0.5
                shown = correct_val if is_true else wrong_val
                return {
                    "num": num,
                    "kind": "shape_tf",
                    "icon": icon,
                    "shown_name": shown,
                    "answer": "True" if is_true else "False",
                }
            return {
                "num": num,
                "kind": "shape_mcq",
                "icon": icon,
                "prompt": "How many sides?" if is_sides else "Shape?",
                "options": _mcq(correct_val, pool, rng),
                "answer": correct_val,
            }

        if "pattern" in t:
            a_icon, b_icon = rng.sample(PATTERN_ICONS, 2)
            seq = [a_icon, b_icon, a_icon, b_icon, a_icon]
            ans_icon = b_icon
            sig = f"pat:{num}:{a_icon}:{b_icon}:{sf}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "t/f" in sf:
                is_true = rng.random() < 0.5
                shown_icon = ans_icon if is_true else a_icon
                return {
                    "num": num,
                    "kind": "pattern_tf",
                    "seq": seq,
                    "shown_icon": shown_icon,
                    "answer": "True" if is_true else "False",
                }
            distractors = [ic for ic in PATTERN_ICONS if ic != ans_icon]
            rng.shuffle(distractors)
            picked = [ans_icon] + distractors[:2]
            rng.shuffle(picked)
            opts = [{"letter": ["A", "B", "C"][i], "icon": picked[i]} for i in range(3)]
            return {
                "num": num,
                "kind": "pattern_mcq",
                "seq": seq,
                "options": opts,
                "answer_icon": ans_icon,
                "answer": ans_icon,
            }

        # 3) Picture Counting & Picture Compare / Math
        if "picture compare" in t or "more / less" in t or "picture compare" in sf:
            hi = 5 if grade == "Pre-K" else 10
            l_cnt, r_cnt = rng.randint(1, hi), rng.randint(1, hi)
            icon = rng.choice(FRUIT_ICONS + ["circle", "triangle"])
            sig = f"pcmp:{num}:{icon}:{l_cnt}:{r_cnt}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            ans = ">" if l_cnt > r_cnt else ("<" if l_cnt < r_cnt else "=")
            return {
                "num": num,
                "kind": "picture_compare",
                "icon": icon,
                "left_count": l_cnt,
                "right_count": r_cnt,
                "answer": ans,
            }

        if "picture addition" in t or "picture subtraction" in t or "picture math" in sf:
            is_sub = "subtract" in t
            hi = 5 if grade == "Pre-K" else 8
            if is_sub:
                a = rng.randint(2, hi)
                b = rng.randint(1, a - 1)
                ans = a - b
                op = "-"
            else:
                a = rng.randint(1, max(2, hi - 1))
                b = rng.randint(1, max(1, hi - a))
                ans = a + b
                op = "+"
            icon = rng.choice(FRUIT_ICONS)
            sig = f"pmath:{num}:{op}:{icon}:{a}:{b}"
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

        if "picture counting" in t or "count & true/false" in t or "count box" in sf:
            hi = 5 if grade == "Pre-K" else 10
            cnt = rng.randint(1, hi)
            icon = rng.choice(FRUIT_ICONS + ["circle", "square", "triangle"])
            sig = f"pcount:{num}:{icon}:{cnt}:{sf}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "picture_count_mcq",
                    "icon": icon,
                    "count": cnt,
                    "options": _mcq(str(cnt), [str(max(1, cnt + d)) for d in (-2, -1, 1, 2)], rng),
                    "answer": str(cnt),
                }
            if "t/f" in sf or "true/false" in t:
                is_true = rng.random() < 0.5
                shown = cnt if is_true else max(1, cnt + rng.choice([-1, 1, 2]))
                return {
                    "num": num,
                    "kind": "picture_count_tf",
                    "icon": icon,
                    "count": cnt,
                    "shown": shown,
                    "answer": "True" if is_true else "False",
                }
            return {"num": num, "kind": "picture_count", "icon": icon, "count": cnt, "answer": str(cnt)}

        # 4) Telling Time
        if "time" in t or "clock" in t:
            hour = rng.randint(1, 12)
            if "hour & half" in t:
                minute = rng.choice([0, 30])
            elif "5-minute" in t:
                minute = rng.choice([0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55])
            else:
                minute = rng.choice([0, 15, 30, 45])
            period = rng.choice(["AM", "PM"])
            hour_disp = 12 if hour % 12 == 0 else hour % 12
            clean = f"{hour_disp}:{minute:02d}"
            sig = f"clk:{num}:{hour_disp}:{minute}:{period}:{sf}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "t/f" in sf:
                is_true = rng.random() < 0.5
                alt_h = 12 if hour_disp == 1 else hour_disp - 1
                return {
                    "num": num,
                    "kind": "clock_tf",
                    "clock_hour": hour_disp,
                    "clock_minute": minute,
                    "period": period,
                    "shown_time": clean if is_true else f"{alt_h}:{minute:02d}",
                    "answer": "True" if is_true else "False",
                }
            if "mcq" in sf:
                prev_h = 12 if hour_disp == 1 else hour_disp - 1
                next_h = 1 if hour_disp == 12 else hour_disp + 1
                alt_m = (minute + 30) % 60
                candidates = [
                    f"{prev_h}:{minute:02d}",
                    f"{next_h}:{minute:02d}",
                    f"{hour_disp}:{alt_m:02d}",
                ]
                return {
                    "num": num,
                    "kind": "clock_mcq",
                    "clock_hour": hour_disp,
                    "clock_minute": minute,
                    "period": period,
                    "options": _mcq(clean, candidates, rng),
                    "answer": f"{clean} {period}",
                }
            return {
                "num": num,
                "kind": "clock_write",
                "clock_hour": hour_disp,
                "clock_minute": minute,
                "period": period,
                "answer": f"{clean} {period}",
            }

        # 5) Number Lines
        if "number line" in t or "number line" in sf:
            hi = 5 if grade == "Pre-K" else (10 if grade == "K" else (20 if grade == "1" else 100))
            step_max = 10 if hi > 20 else hi
            start_v = rng.randint(0, max(1, step_max // 2))
            jump = rng.randint(1, min(5, step_max - start_v))
            is_sub = "subtract" in t or (grade in ("2", "3") and rng.random() < 0.4)
            end_v = max(0, start_v - jump) if is_sub else min(step_max, start_v + jump)
            expr = f"{start_v} - {jump}" if is_sub else f"{start_v} + {jump}"
            ans = end_v
            sig = f"nl:{num}:{expr}:{step_max}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "mcq",
                    "question": f"Hop: {expr} = ?",
                    "options": _mcq(str(ans), [str(max(0, ans + d)) for d in (-2, -1, 1, 2)], rng),
                    "answer": str(ans),
                }
            return {"num": num, "kind": "number_line", "max_nl": step_max, "expr": expr, "answer": str(ans)}

        # 6) Fractions
        if "fraction" in t or "fraction" in sf:
            den = rng.choice([2, 3, 4, 6, 8] if grade in ("3", "4", "5") else [2, 3, 4])
            shaded = rng.randint(1, den - 1)
            frac = f"{shaded}/{den}"
            sig = f"frac:{num}:{shaded}:{den}:{sf}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "t/f" in sf:
                is_true = rng.random() < 0.5
                shown = frac if is_true else f"{min(den, shaded + 1)}/{den}"
                return {"num": num, "kind": "fraction_tf", "den": den, "shaded": shaded, "shown": shown, "answer": "True" if is_true else "False"}
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "fraction_mcq",
                    "den": den,
                    "shaded": shaded,
                    "options": _mcq(frac, [f"1/{den}", f"{den-shaded}/{den}", f"{shaded}/{den+1}"], rng),
                    "answer": frac,
                }
            return {"num": num, "kind": "fraction", "den": den, "shaded": shaded, "answer": frac}

        # 7) Skip Counting
        if "skip count" in t:
            step = 10 if grade == "K" else rng.choice([2, 5, 10] if grade == "1" else [5, 10, 100])
            start = step * rng.randint(1, 4)
            seq = [start, start + step, start + 2 * step]
            ans = start + 3 * step
            sig = f"skip:{num}:{start}:{step}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "mcq",
                    "question": f"{seq[0]}, {seq[1]}, {seq[2]}, ___",
                    "options": _mcq(str(ans), [str(ans + step), str(ans - step), str(ans + 2)], rng),
                    "answer": str(ans),
                }
            return {"num": num, "kind": "skip_count", "seq": seq, "answer": str(ans)}

        # 8) Place Value
        if "place value" in t or "powers of 10" in t or "place value" in sf:
            val = rng.randint(12, 98) if grade == "1" else rng.randint(120, 989)
            tens = (val // 10) % 10
            ones = val % 10
            sig = f"pv:{num}:{val}:{sf}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "t/f" in sf:
                is_true = rng.random() < 0.5
                shown = tens if is_true else (tens + 1) % 10
                return {"num": num, "kind": "tf", "question": f"In {val}, tens digit is {shown}.", "answer": "True" if is_true else "False"}
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "mcq",
                    "question": f"Tens digit in {val}?",
                    "options": _mcq(str(tens), [str(ones), str((tens + 1) % 10), str((tens + 2) % 10)], rng),
                    "answer": str(tens),
                }
            return {"num": num, "kind": "place_value", "prompt": f"{val} = ___ tens + {ones} ones", "answer": str(tens)}

        # 9) Compare Numbers & Expressions
        if "compare" in t or "compare box" in sf:
            if "decimal" in t:
                a = round(rng.uniform(0.1, 9.9), 1)
                b = round(rng.uniform(0.1, 9.9), 1)
            else:
                hi = 5 if grade == "Pre-K" else (10 if grade == "K" else (99 if grade == "1" else 999))
                a, b = rng.randint(1, hi), rng.randint(1, hi)
            sig = f"cmp:{num}:{a}:{b}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            ans = ">" if a > b else ("<" if a < b else "=")
            if "mcq" in sf:
                return {"num": num, "kind": "mcq", "question": f"{a} [ ? ] {b}", "options": _mcq(ans, [">", "<", "="], rng), "answer": ans}
            if "t/f" in sf:
                sym = rng.choice([">", "<", "="])
                return {"num": num, "kind": "tf", "question": f"{a} {sym} {b}", "answer": "True" if sym == ans else "False"}
            return {"num": num, "kind": "cmp", "left": str(a), "right": str(b), "answer": ans}

        # 10) Rounding
        if "rounding" in t or "rounding" in sf:
            base = rng.choice([10, 100, 1000]) if grade in ("3", "4") else 10
            val = rng.randint(base + 1, base * 9)
            ans = int(round(val / base) * base)
            sig = f"rnd:{num}:{val}:{base}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "mcq",
                    "question": f"Round {val} to {base}",
                    "options": _mcq(str(ans), [str(ans + base), str(max(0, ans - base)), str(val)], rng),
                    "answer": str(ans),
                }
            if "t/f" in sf:
                shown = ans if rng.random() < 0.5 else ans + base
                return {"num": num, "kind": "tf", "question": f"{val} rounds to {shown} (nearest {base})", "answer": "True" if shown == ans else "False"}
            return {"num": num, "kind": "rounding", "prompt": f"Round {val} to {base}:", "answer": str(ans)}

        # 11) Order of Operations
        if "order of operations" in t or "order ops" in sf:
            a, b, c = rng.randint(2, 9), rng.randint(2, 6), rng.randint(2, 5)
            expr = f"{a} + {b} x {c}"
            ans = a + b * c
            sig = f"oop:{num}:{expr}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "mcq",
                    "question": f"{expr} = ?",
                    "options": _mcq(str(ans), [str((a + b) * c), str(ans + 1), str(ans - 1)], rng),
                    "answer": str(ans),
                }
            return {"num": num, "kind": "order_ops", "expr": expr, "answer": str(ans)}

        # 12) Area / Perimeter / Volume
        if "area" in t or "perimeter" in t or "volume" in t or "measurement" in t:
            w, h = rng.randint(2, 10), rng.randint(2, 9)
            if "volume" in t:
                d = rng.randint(2, 6)
                ans = w * h * d
                q = f"Volume ({w} x {h} x {d}):"
            elif "perimeter" in t and "area" not in t:
                ans = 2 * (w + h)
                q = f"Perimeter ({w} x {h}):"
            else:
                ans = w * h
                q = f"Area ({w} x {h}):"
            sig = f"geom:{num}:{q}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "mcq",
                    "question": q,
                    "options": _mcq(str(ans), [str(ans + w), str(max(1, ans - 2)), str(w + h)], rng),
                    "answer": str(ans),
                }
            return {"num": num, "kind": "geo_measure", "prompt": q, "answer": str(ans)}

        # 13) Missing Addend / Factor
        if "missing" in t or "fact families" in t or "missing" in sf:
            if "factor" in t or "multiplic" in t or "division" in t:
                a, b = rng.randint(2, 10), rng.randint(2, 10)
                prod = a * b
                sig = f"mf:{num}:{a}:{b}"
                if sig in used_sigs:
                    continue
                used_sigs.add(sig)
                return {"num": num, "kind": "missing_eq", "expr": f"___ x {b} = {prod}", "answer": str(a)}
            hi = 5 if grade == "Pre-K" else (10 if grade == "K" else 20)
            a = rng.randint(1, hi - 1)
            b = rng.randint(1, hi - a)
            sig = f"ma:{num}:{a}:{b}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            return {"num": num, "kind": "missing_eq", "expr": f"{a} + ___ = {a + b}", "answer": str(b)}

        # 14) Multiplication / Division
        if "multiplic" in t or "division" in t:
            a, b = rng.randint(2, 12), rng.randint(2, 9)
            if "division" in t:
                dividend = a * b
                ans = a
                expr = f"{dividend} / {b}"
            else:
                ans = a * b
                expr = f"{a} x {b}"
            sig = f"md:{num}:{expr}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "mcq",
                    "question": f"{expr} = ?",
                    "options": _mcq(str(ans), [str(ans + b), str(max(1, ans - b)), str(a + b)], rng),
                    "answer": str(ans),
                }
            if "t/f" in sf:
                shown = ans if rng.random() < 0.5 else ans + 1
                return {"num": num, "kind": "tf", "question": f"{expr} = {shown}", "answer": "True" if shown == ans else "False"}
            parts = expr.split(" ")
            return {"num": num, "kind": "eq", "left": parts[0], "op": parts[1], "right": parts[2], "eq": "box", "answer": str(ans)}

        # 15) Decimals
        if "decimal" in t:
            a = round(rng.uniform(1.1, 19.9), 1)
            b = round(rng.uniform(0.5, 9.5), 1)
            is_sub = "subtract" in t
            if is_sub and a < b:
                a, b = b, a
            ans = round(a - b if is_sub else a + b, 1)
            op = "-" if is_sub else "+"
            sig = f"dec:{num}:{a}:{op}:{b}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                distractors = [
                    f"{round(ans + 0.1, 1):.1f}",
                    f"{max(0.0, round(ans - 0.1, 1)):.1f}",
                    f"{round(ans + 1.0, 1):.1f}",
                ]
                return {
                    "num": num,
                    "kind": "mcq",
                    "question": f"{a:.1f} {op} {b:.1f} = ?",
                    "options": _mcq(f"{ans:.1f}", distractors, rng),
                    "answer": f"{ans:.1f}",
                }
            return {
                "num": num,
                "kind": "eq",
                "left": f"{a:.1f}",
                "op": op,
                "right": f"{b:.1f}",
                "eq": "box",
                "answer": f"{ans:.1f}",
            }

        # 16) Word Problems
        if "word problem" in t:
            a, b = rng.randint(3, 15), rng.randint(1, 9)
            is_sub = "subtract" in t or rng.random() < 0.4
            if is_sub and a <= b:
                a, b = b + 2, a
            ans = a - b if is_sub else a + b
            q = f"Sam has {a} apples, gives {b}. Left?" if is_sub else f"Mia has {a} stickers, gets {b}. Total?"
            sig = f"wp:{num}:{q}"
            if sig in used_sigs:
                continue
            used_sigs.add(sig)
            if "mcq" in sf:
                return {
                    "num": num,
                    "kind": "mcq",
                    "question": q,
                    "options": _mcq(str(ans), [str(ans + 1), str(max(0, ans - 1)), str(a + b + 1)], rng),
                    "answer": str(ans),
                }
            return {"num": num, "kind": "word", "question": q, "answer": str(ans)}

        # 17) Standard Add / Subtract fallback with grade-scaled range
        cap = min(max_num, 5 if grade == "Pre-K" else (10 if grade == "K" else (20 if grade == "1" else 999)))
        a = rng.randint(1, max(2, cap - 1))
        b = rng.randint(1, max(1, cap - a))
        op = "-" if "subtract" in t and a > b else "+"
        ans = a - b if op == "-" else a + b
        sig = f"std:{num}:{a}:{op}:{b}"
        if sig in used_sigs:
            continue
        used_sigs.add(sig)
        if "mcq" in sf:
            return {
                "num": num,
                "kind": "mcq",
                "question": f"{a} {op} {b} = ?",
                "options": _mcq(str(ans), [str(ans + 1), str(max(0, ans - 1)), str(ans + 2)], rng),
                "answer": str(ans),
            }
        if "t/f" in sf:
            shown = ans if rng.random() < 0.5 else ans + 1
            return {"num": num, "kind": "tf", "question": f"{a} {op} {b} = {shown}", "answer": "True" if shown == ans else "False"}
        return {"num": num, "kind": "eq", "left": str(a), "op": op, "right": str(b), "eq": "box", "answer": str(ans)}

    # Topic-aware fallback
    if "shape" in t:
        pool_items = SHAPE_ITEMS[:4]
        icon, name, _ = pool_items[(num - 1) % len(pool_items)]
        return {
            "num": num,
            "kind": "shape_mcq",
            "icon": icon,
            "prompt": "Shape?",
            "options": _mcq(name, [x[1] for x in pool_items], rng),
            "answer": name,
        }
    if "pattern" in t:
        a_icon, b_icon = PATTERN_ICONS[0], PATTERN_ICONS[1]
        picked = [b_icon, PATTERN_ICONS[2], PATTERN_ICONS[3]]
        opts = [{"letter": ["A", "B", "C"][i], "icon": picked[i]} for i in range(3)]
        return {
            "num": num,
            "kind": "pattern_mcq",
            "seq": [a_icon, b_icon, a_icon, b_icon, a_icon],
            "options": opts,
            "answer_icon": b_icon,
            "answer": b_icon,
        }
    hi = 5 if grade == "Pre-K" else (10 if grade == "K" else 20)
    a = ((num - 1) % max(1, hi - 1)) + 1
    b = 1
    return {"num": num, "kind": "eq", "left": str(a), "op": "+", "right": str(b), "eq": "box", "answer": str(a + b)}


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
    question_pt = int(_spec_value(spec, "question_pt", 15))

    pages: List[Dict[str, Any]] = []
    for p_idx in range(total_pages):
        topic = all_topics[p_idx % len(all_topics)]
        valid_sfs = allowed_subformats(topic)
        sf_pool = [s for s in (subformats or []) if s in valid_sfs] or valid_sfs
        subformat = sf_pool[p_idx % len(sf_pool)]

        used_sigs: set[str] = set()
        problems = [
            _gen_problem(grade, topic, subformat, q_idx + 1, rng, used_sigs)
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
