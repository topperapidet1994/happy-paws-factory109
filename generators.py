"""
generators.py
เครื่องสร้างโจทย์ใบงาน 10 ประเภท + กันโจทย์ซ้ำ + คำนวณเฉลยอัตโนมัติ
"""
import math
import random
from dataclasses import dataclass, field
from typing import Callable, List, Optional
import illustrations as ill


@dataclass
class Problem:
    number: int
    question: str
    answer: str
    skill_tag: str = "core"
    svg: Optional[str] = None
    sub_svgs: List[str] = field(default_factory=list)


NAMES = ["Anna", "Ben", "Cara", "Dan", "Emma", "Finn", "Gina", "Hugo", "Ivy", "Jack", "Lily", "Max"]
ITEMS = ["apples", "pencils", "stickers", "cookies", "books", "marbles", "crayons", "oranges", "balloons"]
PLACES = ["park", "library", "classroom", "garden", "store", "playground"]


def _safe_range(level: str):
    if level == "K":
        return (1, 5)
    if level == "1":
        return (1, 10)
    if level == "2":
        return (1, 20)
    if level == "3":
        return (2, 50)
    if level == "4":
        return (5, 100)
    return (10, 200)


def _collect_unique(factory: Callable[[random.Random], Problem], n: int, rng: random.Random, max_attempts: int = 600) -> List[Problem]:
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


def gen_addition(n=20, level="1", use_visual=True, rng=None):
    rng = rng or random.Random()
    lo, hi = _safe_range(level)

    def _factory(r: random.Random) -> Problem:
        a = r.randint(lo, hi)
        b = r.randint(lo, hi)
        svg = ill.number_line(0, a + b, 1, highlight=[a, a + b], jump_from=a, jump_to=a + b) if (use_visual and a + b <= 20) else None
        return Problem(0, f"{a} + {b} = ______", str(a + b), skill_tag="add", svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_subtraction(n=20, level="1", use_visual=True, rng=None):
    rng = rng or random.Random()
    lo, hi = _safe_range(level)

    def _factory(r: random.Random) -> Problem:
        a = r.randint(max(lo, 2), hi)
        b = r.randint(1, a)
        svg = ill.number_line(0, a, 1, highlight=[a - b, a], jump_from=a, jump_to=a - b) if (use_visual and a <= 20) else None
        return Problem(0, f"{a} − {b} = ______", str(a - b), skill_tag="sub", svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_multiplication(n=20, level="2", use_visual=True, rng=None):
    rng = rng or random.Random()
    max_f = 5 if level in ("1", "2") else (10 if level in ("3", "4") else 12)

    def _factory(r: random.Random) -> Problem:
        a = r.randint(1, max_f)
        b = r.randint(1, max_f)
        svg = ill.array_grid(a, b) if (use_visual and a <= 5 and b <= 5) else None
        return Problem(0, f"{a} × {b} = ______", str(a * b), skill_tag="mul", svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_division(n=20, level="3", use_visual=False, rng=None):
    rng = rng or random.Random()
    max_div = 5 if level == "2" else (10 if level in ("3", "4") else 12)

    def _factory(r: random.Random) -> Problem:
        b = r.randint(2, max_div)
        ans = r.randint(2, max_div)
        a = b * ans
        svg = ill.array_grid(b, ans) if (use_visual and b <= 5 and ans <= 5) else None
        return Problem(0, f"{a} ÷ {b} = ______", str(ans), skill_tag="div", svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_mixed(n=20, level="2", use_visual=False, rng=None):
    rng = rng or random.Random()
    lo, hi = _safe_range(level)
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
            b = r.randint(2, 10)
            ans = r.randint(2, 10)
            a = b * ans
        return Problem(0, f"{a} {op} {b} = ______", str(ans), skill_tag=f"mixed_{op}")

    return _collect_unique(_factory, n, rng)


def gen_missing_addend(n=15, level="1", use_visual=True, rng=None):
    rng = rng or random.Random()
    lo, hi = _safe_range(level)
    hi = min(hi, 15)

    def _factory(r: random.Random) -> Problem:
        missing = r.randint(lo, hi)
        known = r.randint(lo, hi)
        total = missing + known
        jump_from = r.choice([known, missing])
        svg = ill.number_line(0, total, 1, highlight=[jump_from, total], jump_from=jump_from, jump_to=total) if (use_visual and total <= 20) else None
        q = f"_____ + {known} = {total}" if r.random() < 0.5 else f"{known} + _____ = {total}"
        return Problem(0, q, str(missing), skill_tag="missing_addend", svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_word_problems(n=10, level="2", use_visual=True, rng=None):
    rng = rng or random.Random()

    def _factory(r: random.Random) -> Problem:
        name = r.choice(NAMES)
        item = r.choice(ITEMS)
        place = r.choice(PLACES)
        kind = r.choice(["add", "sub", "mul"])

        if kind == "add" or level in ("K", "1"):
            a, b = r.randint(3, 20), r.randint(2, 15)
            q = f"{name} has {a} {item}. {name} gets {b} more at the {place}. How many {item} does {name} have now?"
            ans = a + b
            svg = ill.bar_model([a, b], total=ans) if use_visual else None
        elif kind == "sub":
            a = r.randint(10, 30)
            b = r.randint(2, a - 2)
            q = f"{name} had {a} {item}. {name} gave {b} {item} to a friend. How many {item} are left?"
            ans = a - b
            svg = ill.bar_model([ans, b], total=a) if use_visual else None
        else:
            a, b = r.randint(2, 6), r.randint(2, 6)
            q = f"{name} has {a} bags. Each bag has {b} {item}. How many {item} are there in all?"
            ans = a * b
            svg = ill.array_grid(a, b) if use_visual else None
        return Problem(0, q, str(ans), skill_tag=f"wp_{kind}", svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_fractions(n=12, level="3", use_visual=True, rng=None):
    rng = rng or random.Random()

    def _factory(r: random.Random) -> Problem:
        den = r.choice([2, 3, 4, 5, 6, 8])
        num = r.randint(1, den - 1)
        mode = r.choice(["identify", "add_like", "compare"])

        if mode == "identify" or level == "2":
            svg = ill.fraction_circle(num, den) if use_visual else None
            return Problem(0, "What fraction is shaded? ______", f"{num}/{den}", skill_tag="frac_id", svg=svg)
        if mode == "compare":
            den2 = r.choice([2, 3, 4, 6, 8])
            num2 = r.randint(1, den2 - 1)
            v1, v2 = num / den, num2 / den2
            ans = "=" if abs(v1 - v2) < 1e-9 else (">" if v1 > v2 else "<")
            svg = ill.fraction_compare_svg((num, den), (num2, den2)) if use_visual else None
            return Problem(0, f"Compare {num}/{den} and {num2}/{den2}: ______", ans, skill_tag="frac_cmp", svg=svg)

        num2 = r.randint(1, den - num)
        ans_num = num + num2
        g = math.gcd(ans_num, den)
        ans = f"{ans_num//g}/{den//g}" if den // g != 1 else str(ans_num // g)
        svg = ill.fraction_bar(num, den) if use_visual else None
        return Problem(0, f"{num}/{den} + {num2}/{den} = ______", ans, skill_tag="frac_add", svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_time(n=10, level="2", use_visual=True, rng=None):
    rng = rng or random.Random()

    def _factory(r: random.Random) -> Problem:
        hour = r.randint(1, 12)
        if level in ("K", "1"):
            minute = 0
        elif level == "2":
            minute = r.choice([0, 30])
        else:
            minute = r.choice([0, 15, 30, 45])
        svg = ill.clock(hour, minute) if use_visual else None
        ans = f"{hour}:{minute:02d}"
        return Problem(0, "What time is shown on the clock? ______", ans, skill_tag="time", svg=svg)

    return _collect_unique(_factory, n, rng)


def gen_place_value(n=12, level="2", use_visual=True, rng=None):
    rng = rng or random.Random()

    def _factory(r: random.Random) -> Problem:
        if level in ("K", "1"):
            num = r.randint(11, 19)
            t, o = num // 10, num % 10
            svg = ill.base_ten(0, t, o) if use_visual else None
        else:
            h = r.randint(1, 9)
            t = r.randint(1, 9)
            o = r.randint(1, 9)
            num = h * 100 + t * 10 + o
            svg = ill.base_ten(h, t, o) if use_visual else None
        return Problem(0, "Write the number shown by the blocks: ______", str(num), skill_tag="pv", svg=svg)

    return _collect_unique(_factory, n, rng)


GENERATOR_MAP = {
    "Addition": gen_addition,
    "Subtraction": gen_subtraction,
    "Multiplication": gen_multiplication,
    "Division": gen_division,
    "Mixed Operations": gen_mixed,
    "Missing Addends": gen_missing_addend,
    "Word Problems": gen_word_problems,
    "Fractions": gen_fractions,
    "Telling Time": gen_time,
    "Place Value": gen_place_value,
}


def generate(topic: str, n: int, level: str, use_visual: bool = True, seed: Optional[int] = None):
    """ฟังก์ชันกลางสำหรับสร้างโจทย์ (ใช้ random.Random แยกอิสระ)"""
    rng = random.Random(seed) if seed is not None else random.Random()
    fn = GENERATOR_MAP.get(topic, gen_addition)
    return fn(n=n, level=level, use_visual=use_visual, rng=rng)
