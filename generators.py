"""
generators.py
เครื่องสร้างโจทย์อัจฉริยะ 13 ประเภท + Adaptive Difficulty + กันซ้ำ + ประเมินภาระหน้ากระดาษ
"""
import math
import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional
import illustrations as ill


@dataclass
class Problem:
    number: int
    question: str
    answer: str
    skill_tag: str = "core"
    weight: float = 1.0
    svg: Optional[str] = None
    sub_svgs: List[str] = field(default_factory=list)


NAMES = ["Anna", "Ben", "Cara", "Dan", "Emma", "Finn", "Gina", "Hugo", "Ivy", "Jack", "Lily", "Max"]
ITEMS = ["apples", "pencils", "stickers", "cookies", "books", "marbles", "crayons", "oranges", "balloons"]
PLACES = ["park", "library", "classroom", "garden", "store", "playground"]


def _scaled_range(level: str, difficulty: str):
    ranges = {
        "K": (1, 5),
        "1": (1, 10),
        "2": (1, 20),
        "3": (2, 50),
        "4": (5, 100),
        "5": (10, 200),
    }
    lo, hi = ranges.get(level, (1, 20))
    if difficulty == "Mild":
        return (lo, max(lo + 2, int(hi * 0.65)))
    if difficulty == "Challenge":
        return (max(lo, int(lo * 1.3)), int(hi * 1.35))
    return (lo, hi)


def _collect_unique(
    factory: Callable[[random.Random], Problem],
    n: int,
    rng: random.Random,
    max_attempts: int = 800,
) -> List[Problem]:
    seen = set()
    probs: List[Problem] = []
    attempts = 0
    while len(probs) < n and attempts < max_attempts:
        attempts += 1
        p = factory(rng)
        key = (p.question, p.skill_tag)
        if key in seen:
            continue
        seen.add(key)
        p.number = len(probs) + 1
        probs.append(p)
    return probs


def gen_addition(n=20, level="1", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    lo, hi = _scaled_range(level, difficulty)

    def _factory(r: random.Random) -> Problem:
        a, b = r.randint(lo, hi), r.randint(lo, hi)
        svg = (
            ill.number_line(0, a + b, 1, highlight=[a, a + b], jump_from=a, jump_to=a + b)
            if (use_visual and a + b <= 20)
            else None
        )
        return Problem(0, f"{a} + {b} = ______", str(a + b), skill_tag="add", weight=1.35 if svg else 1.0, svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_subtraction(n=20, level="1", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    lo, hi = _scaled_range(level, difficulty)

    def _factory(r: random.Random) -> Problem:
        a = r.randint(max(lo, 2), hi)
        b = r.randint(1, a)
        svg = (
            ill.number_line(0, a, 1, highlight=[a - b, a], jump_from=a, jump_to=a - b)
            if (use_visual and a <= 20)
            else None
        )
        return Problem(0, f"{a} − {b} = ______", str(a - b), skill_tag="sub", weight=1.35 if svg else 1.0, svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_multiplication(n=20, level="2", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    base_f = 5 if level in ("1", "2") else (10 if level in ("3", "4") else 12)
    max_f = max(3, int(base_f * (0.75 if difficulty == "Mild" else (1.25 if difficulty == "Challenge" else 1.0))))

    def _factory(r: random.Random) -> Problem:
        a, b = r.randint(1, max_f), r.randint(1, max_f)
        svg = ill.array_grid(a, b) if (use_visual and a <= 5 and b <= 5) else None
        return Problem(0, f"{a} × {b} = ______", str(a * b), skill_tag="mul", weight=1.35 if svg else 1.0, svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_division(n=20, level="3", use_visual=False, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    base_d = 5 if level == "2" else (10 if level in ("3", "4") else 12)
    max_div = max(3, int(base_d * (0.75 if difficulty == "Mild" else (1.25 if difficulty == "Challenge" else 1.0))))

    def _factory(r: random.Random) -> Problem:
        b, ans = r.randint(2, max_div), r.randint(2, max_div)
        svg = ill.array_grid(b, ans) if (use_visual and b <= 5 and ans <= 5) else None
        return Problem(0, f"{b * ans} ÷ {b} = ______", str(ans), skill_tag="div", weight=1.35 if svg else 1.0, svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_mixed(n=20, level="2", use_visual=False, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    lo, hi = _scaled_range(level, difficulty)
    ops = ["+", "-", "×"] if level in ("1", "2") else ["+", "-", "×", "÷"]

    def _factory(r: random.Random) -> Problem:
        op = r.choice(ops)
        if op == "+":
            a, b = r.randint(lo, hi), r.randint(lo, hi)
            ans = a + b
        elif op == "-":
            a = r.randint(max(lo, 2), hi)
            b = r.randint(1, a)
            ans = a - b
        elif op == "×":
            a, b = r.randint(2, 10), r.randint(2, 10)
            ans = a * b
        else:
            b, ans = r.randint(2, 10), r.randint(2, 10)
            a = b * ans
        return Problem(0, f"{a} {op} {b} = ______", str(ans), skill_tag=f"mixed_{op}", weight=1.1)

    return _collect_unique(_factory, n, rng)


def gen_missing_addend(n=15, level="1", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    lo, hi = _scaled_range(level, difficulty)
    hi = min(hi, 25)

    def _factory(r: random.Random) -> Problem:
        missing, known = r.randint(lo, hi), r.randint(lo, hi)
        total = missing + known
        jump_from = r.choice([known, missing])
        svg = (
            ill.number_line(0, total, 1, highlight=[jump_from, total], jump_from=jump_from, jump_to=total)
            if (use_visual and total <= 20)
            else None
        )
        q = f"_____ + {known} = {total}" if r.random() < 0.5 else f"{known} + _____ = {total}"
        return Problem(0, q, str(missing), skill_tag="missing_addend", weight=1.35 if svg else 1.05, svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_word_problems(n=10, level="2", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()

    def _factory(r: random.Random) -> Problem:
        name, item, place = r.choice(NAMES), r.choice(ITEMS), r.choice(PLACES)
        kind = "add" if level in ("K", "1") else r.choice(["add", "sub", "mul"])
        mult = 0.7 if difficulty == "Mild" else (1.5 if difficulty == "Challenge" else 1.0)

        if kind == "add":
            a, b = max(2, int(r.randint(3, 20) * mult)), max(2, int(r.randint(2, 15) * mult))
            q = f"{name} has {a} {item}. {name} gets {b} more at the {place}. How many {item} does {name} have now?"
            ans = a + b
            svg = ill.bar_model([a, b], total=ans) if use_visual else None
        elif kind == "sub":
            a = max(12, int(r.randint(10, 30) * mult))
            b = r.randint(2, a - 2)
            q = f"{name} had {a} {item}. {name} gave {b} {item} to a friend. How many {item} are left?"
            ans = a - b
            svg = ill.bar_model([ans, b], total=a) if use_visual else None
        else:
            a, b = max(2, int(r.randint(2, 6) * mult)), max(2, int(r.randint(2, 6) * mult))
            q = f"{name} has {a} bags. Each bag has {b} {item}. How many {item} are there in all?"
            ans = a * b
            svg = ill.array_grid(a, b) if use_visual else None
        return Problem(0, q, str(ans), skill_tag=f"wp_{kind}", weight=1.9 if svg else 1.5, svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_fractions(n=12, level="3", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    dens = (
        [2, 3, 4]
        if difficulty == "Mild"
        else ([2, 3, 4, 5, 6, 8, 10, 12] if difficulty == "Challenge" else [2, 3, 4, 5, 6, 8])
    )

    def _factory(r: random.Random) -> Problem:
        den = r.choice(dens)
        num = r.randint(1, den - 1)
        mode = "identify" if level == "2" else r.choice(["identify", "add_like", "compare"])

        if mode == "identify":
            svg = ill.fraction_circle(num, den) if use_visual else None
            return Problem(0, "What fraction is shaded? ______", f"{num}/{den}", skill_tag="frac_id", weight=1.5 if svg else 1.0, svg=svg)
        if mode == "compare":
            den2 = r.choice(dens)
            num2 = r.randint(1, den2 - 1)
            v1, v2 = num / den, num2 / den2
            ans = "=" if abs(v1 - v2) < 1e-9 else (">" if v1 > v2 else "<")
            svg = ill.fraction_compare_svg((num, den), (num2, den2)) if use_visual else None
            return Problem(0, f"Compare {num}/{den} and {num2}/{den2}: ______", ans, skill_tag="frac_cmp", weight=1.5 if svg else 1.0, svg=svg)

        num2 = r.randint(1, den - num)
        ans_num = num + num2
        g = math.gcd(ans_num, den)
        ans = f"{ans_num//g}/{den//g}" if den // g != 1 else str(ans_num // g)
        svg = ill.fraction_bar(num, den) if use_visual else None
        return Problem(0, f"{num}/{den} + {num2}/{den} = ______", ans, skill_tag="frac_add", weight=1.4 if svg else 1.0, svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_decimals(n=15, level="4", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    digits = 1 if (level in ("K", "1", "2", "3") or difficulty == "Mild") else 2

    def _factory(r: random.Random) -> Problem:
        op = r.choice(["+", "−"])
        scale = 10 ** digits
        a_i = r.randint(1 * scale, 20 * scale)
        b_i = r.randint(1 * scale, 10 * scale)
        if op == "−" and b_i > a_i:
            a_i, b_i = b_i, a_i
        a, b = a_i / scale, b_i / scale
        ans = (a_i + b_i) / scale if op == "+" else (a_i - b_i) / scale
        fmt = f"{{:.{digits}f}}"
        q = f"{fmt.format(a)} {op} {fmt.format(b)} = ______"
        return Problem(0, q, fmt.format(ans), skill_tag=f"dec_{op}", weight=1.1)

    return _collect_unique(_factory, n, rng)


def gen_percentages(n=12, level="5", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    bases = [20, 40, 50, 100] if difficulty == "Mild" else [20, 40, 50, 60, 80, 100, 200]
    pcts = [10, 20, 25, 50, 75] if difficulty != "Challenge" else [5, 10, 15, 20, 25, 30, 40, 50, 75, 80]

    def _factory(r: random.Random) -> Problem:
        mode = r.choice(["grid", "of_number"]) if use_visual else "of_number"
        pct = r.choice(pcts)
        if mode == "grid":
            svg = ill.percent_grid(pct)
            return Problem(0, "What percent of the grid is shaded? ______%", f"{pct}%", skill_tag="pct_grid", weight=1.55, svg=svg)
        base = r.choice(bases)
        ans = (pct * base) / 100
        ans_str = str(int(ans)) if ans.is_integer() else f"{ans:.2f}"
        return Problem(0, f"What is {pct}% of {base}? ______", ans_str, skill_tag="pct_of", weight=1.15)

    return _collect_unique(_factory, n, rng)


def gen_area_perimeter(n=12, level="3", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()
    hi = 8 if difficulty == "Mild" else (15 if difficulty == "Challenge" else 12)

    def _factory(r: random.Random) -> Problem:
        length = r.randint(3, hi)
        width = r.randint(2, min(length, hi - 1))
        unit = r.choice(["cm", "m", "in"])
        kind = r.choice(["area", "perimeter"])
        svg = ill.rectangle_dims(length, width, unit) if use_visual else None
        if kind == "area":
            q = f"Find the AREA of the rectangle: ______ {unit}²"
            ans = f"{length * width} {unit}²"
        else:
            q = f"Find the PERIMETER of the rectangle: ______ {unit}"
            ans = f"{2 * (length + width)} {unit}"
        return Problem(0, q, ans, skill_tag=kind, weight=1.6 if svg else 1.15, svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_time(n=10, level="2", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()

    def _factory(r: random.Random) -> Problem:
        hour = r.randint(1, 12)
        if level in ("K", "1") or difficulty == "Mild":
            minute = 0
        elif level == "2":
            minute = r.choice([0, 30])
        else:
            minute = r.choice([0, 5, 10, 15, 20, 30, 45, 55] if difficulty == "Challenge" else [0, 15, 30, 45])
        svg = ill.clock(hour, minute) if use_visual else None
        return Problem(0, "What time is shown on the clock? ______", f"{hour}:{minute:02d}", skill_tag="time", weight=1.6 if svg else 1.0, svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_place_value(n=12, level="2", use_visual=True, difficulty="Standard", rng=None):
    rng = rng or random.Random()

    def _factory(r: random.Random) -> Problem:
        if level in ("K", "1") or difficulty == "Mild":
            num = r.randint(11, 19)
            svg = ill.base_ten(0, num // 10, num % 10) if use_visual else None
        else:
            h, t, o = r.randint(1, 9), r.randint(1, 9), r.randint(1, 9)
            num = h * 100 + t * 10 + o
            svg = ill.base_ten(h, t, o) if use_visual else None
        return Problem(0, "Write the number shown by the blocks: ______", str(num), skill_tag="pv", weight=1.5 if svg else 1.0, svg=svg)

    return _collect_unique(_factory, n, rng)


GENERATOR_MAP: Dict[str, Callable] = {
    "Addition": gen_addition,
    "Subtraction": gen_subtraction,
    "Multiplication": gen_multiplication,
    "Division": gen_division,
    "Mixed Operations": gen_mixed,
    "Missing Addends": gen_missing_addend,
    "Word Problems": gen_word_problems,
    "Fractions": gen_fractions,
    "Decimals": gen_decimals,
    "Percentages": gen_percentages,
    "Area & Perimeter": gen_area_perimeter,
    "Telling Time": gen_time,
    "Place Value": gen_place_value,
}


def generate(
    topic: str,
    n: int,
    level: str,
    use_visual: bool = True,
    difficulty: str = "Standard",
    seed: Optional[int] = None,
) -> List[Problem]:
    rng = random.Random(seed) if seed is not None else random.Random()
    fn = GENERATOR_MAP.get(topic, gen_addition)
    return fn(n=n, level=level, use_visual=use_visual, difficulty=difficulty, rng=rng)


def layout_qa_report(problems: List[Problem], columns: int) -> Dict:
    """ประเมินความสมดุลหน้ากระดาษเบื้องต้นก่อนส่งออก"""
    total_weight = sum(p.weight for p in problems)
    capacity = columns * 13.5
    ratio = total_weight / max(capacity, 1.0)
    if ratio > 1.25:
        status, note = "Dense / Overflow Risk", "ภาระหน้ากระดาษสูง อาจล้นเกิน 1 หน้า"
    elif ratio < 0.45:
        status, note = "Sparse", "พื้นที่ว่างเยอะ สามารถเพิ่มจำนวนข้อได้"
    else:
        status, note = "Balanced", "สัดส่วนเหมาะสำหรับพิมพ์ 1 หน้า"
    return {
        "score": round(min(100.0, max(0.0, (1.0 - abs(ratio - 0.85)) * 100)), 1),
        "ratio": round(ratio, 2),
        "status": status,
        "note": note,
    }
