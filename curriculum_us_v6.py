"""
curriculum_us_v6.py
หลักสูตรคณิตศาสตร์ K-5 แบบผูก Topic กับ Sub-formats จริง (ไม่ฝืนครบ 10 ถ้าไม่ตรง)
และคำชี้แจงเปลี่ยนตามรูปแบบที่ใช้งานจริง
"""
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class GradeSpec:
    title_pt: int
    question_pt: int
    problems_per_page: int
    grid_budget_px: int


GRADE_SPECS: Dict[str, GradeSpec] = {
    "Pre-K": GradeSpec(title_pt=22, question_pt=19, problems_per_page=8,  grid_budget_px=670),
    "K":     GradeSpec(title_pt=20, question_pt=18, problems_per_page=10, grid_budget_px=675),
    "1":     GradeSpec(title_pt=19, question_pt=17, problems_per_page=10, grid_budget_px=675),
    "2":     GradeSpec(title_pt=18, question_pt=16, problems_per_page=12, grid_budget_px=675),
    "3":     GradeSpec(title_pt=18, question_pt=16, problems_per_page=12, grid_budget_px=675),
    "4":     GradeSpec(title_pt=17, question_pt=15, problems_per_page=12, grid_budget_px=675),
    "5":     GradeSpec(title_pt=17, question_pt=15, problems_per_page=12, grid_budget_px=675),
}

GRADE_TOPICS: Dict[str, List[str]] = {
    "Pre-K": [
        "Counting Objects to 5",
        "Counting Objects to 10",
        "More or Fewer Groups",
        "Number Recognition 1-5",
        "Matching Quantities",
        "2D Shapes Identification",
        "AB Color & Dot Patterns",
        "Size Comparison (Big/Small)",
        "Missing Number in Sequence (1-5)",
        "Simple Picture Addition (to 5)",
    ],
    "K": [
        "Counting & Cardinality to 20",
        "Ten Frames (1-10)",
        "Add Within 5",
        "Add Within 10",
        "Subtract Within 5",
        "Subtract Within 10",
        "Make 10 / Number Bonds",
        "Compare Numbers (>, <, =)",
        "Missing Addends to 10",
        "Telling Time to the Hour",
    ],
    "1": [
        "Add Within 20",
        "Subtract Within 20",
        "Fact Families & Related Facts",
        "Missing Addends & Subtrahends",
        "Place Value: Tens & Ones",
        "Compare 2-Digit Numbers",
        "Skip Counting (2s, 5s, 10s)",
        "Telling Time (Hour & Half Hour)",
        "Counting Coins (Pennies, Nickels, Dimes)",
        "One-Step Word Problems",
    ],
    "2": [
        "2-Digit Addition (No Regrouping)",
        "2-Digit Addition (With Regrouping)",
        "2-Digit Subtraction (With Regrouping)",
        "Place Value: Hundreds, Tens, Ones",
        "Expanded Form & Standard Form",
        "Even & Odd Numbers",
        "Arrays & Repeated Addition",
        "Telling Time to 5 Minutes",
        "Measurement & Comparing Lengths",
        "Two-Step Word Problems",
    ],
    "3": [
        "Multiplication Facts (0-10)",
        "Division Facts (0-10)",
        "Missing Factors & Quotients",
        "3-Digit Addition & Subtraction",
        "Rounding to Nearest 10 & 100",
        "Fractions on a Number Line",
        "Equivalent Fractions",
        "Area & Perimeter of Rectangles",
        "Elapsed Time Word Problems",
        "Multi-Step Word Problems",
    ],
    "4": [
        "Multi-Digit Multiplication",
        "Long Division (1-Digit Divisor)",
        "Factors, Multiples & Prime Numbers",
        "Add & Subtract Fractions (Like Denom.)",
        "Decompose Fractions",
        "Compare & Order Fractions",
        "Decimals: Tenths & Hundredths",
        "Measuring & Classifying Angles",
        "Area & Perimeter Formulas",
        "Metric & Customary Conversions",
    ],
    "5": [
        "Multi-Digit Whole Number Multiplication",
        "Long Division (2-Digit Divisors)",
        "Order of Operations (PEMDAS)",
        "Add & Subtract Fractions (Unlike Denom.)",
        "Multiply Fractions & Whole Numbers",
        "Decimal Addition & Subtraction",
        "Powers of 10 & Exponents",
        "Volume of Rectangular Prisms",
        "Coordinate Plane Plotting",
        "Intro to Ratios & Percentages",
    ],
}

TOPIC_SUBFORMATS: Dict[str, List[str]] = {
    "clock": [
        "clock_write",
        "clock_mcq",
        "clock_tf",
    ],
    "ten_frame": [
        "ten_frame_write",
        "ten_frame_mcq",
        "ten_frame_tf",
    ],
    "compare": [
        "compare_box",
        "compare_mcq",
        "compare_tf",
    ],
    "fraction": [
        "fraction_write",
        "fraction_mcq",
        "fraction_tf",
    ],
    "place_value": [
        "pv_write",
        "pv_missing",
        "pv_mcq",
    ],
    "word": [
        "word_write",
        "word_mcq",
    ],
    "arith": [
        "eq_box",
        "missing_first",
        "missing_middle",
        "number_line_jump",
        "tf_bottom",
        "mcq_bottom",
    ],
}

BORDER_STYLES: Dict[str, Dict[str, str]] = {
    "Classic Double": {"style": "double", "width": "3px",   "radius": "8px"},
    "Rounded Slate":  {"style": "solid",  "width": "2.5px", "radius": "14px"},
    "Dotted Kids":    {"style": "dotted", "width": "3px",   "radius": "10px"},
    "Clean Box":      {"style": "solid",  "width": "2px",   "radius": "4px"},
}

FONT_OPTIONS: List[str] = [
    "Comic Neue",
    "Fredoka",
    "Nunito",
    "KGPrimaryPenmanship",
    "Arial",
]


def classify_topic(topic: str) -> str:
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
    return "arith"


def allowed_subformats(topic: str) -> List[str]:
    return TOPIC_SUBFORMATS[classify_topic(topic)]


def build_directions(topic: str, active_subformats: List[str]) -> str:
    mode = classify_topic(topic)
    has_mcq = any("mcq" in s for s in active_subformats)
    has_tf = any("tf" in s for s in active_subformats)

    if mode == "clock":
        base = "Read each clock and write the time in the box."
    elif mode == "ten_frame":
        base = "Count the dots in each ten frame and write the number in the box."
    elif mode == "compare":
        base = "Compare the values and write >, <, or = in the box."
    elif mode == "fraction":
        base = "Write the shaded fraction in the box."
    elif mode == "place_value":
        base = "Complete the place value or expanded form in the box."
    elif mode == "word":
        base = "Read each word problem and write the answer in the box."
    else:
        base = "Solve each problem and write your answer in the box."

    extras = []
    if has_mcq:
        extras.append("circle A, B, or C for multiple-choice items")
    if has_tf:
        extras.append("mark True or False for statement items")
    if extras:
        base = base[:-1] + "; " + " and ".join(extras) + "."
    return f"Directions: {base}"


def get_grade_spec(grade: str) -> GradeSpec:
    return GRADE_SPECS.get(grade, GRADE_SPECS["K"])


def get_grade_topics(grade: str) -> List[str]:
    return GRADE_TOPICS.get(grade, GRADE_TOPICS["K"])
