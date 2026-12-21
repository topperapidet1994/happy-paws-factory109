"""
curriculum_v2.py
หลักสูตรแยกตามระดับชั้น (Pre-K ถึง Grade 5):
- อย่างน้อย 10 Topics ต่อระดับชั้น
- 10 Sub-formats ต่อ Topic
- ขนาดฟอนต์ตามระดับชั้น (K: title=20pt, question=18pt, visual_scale=1.35)
"""
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class GradeSpec:
    title_pt: int
    question_pt: int
    problems_per_page: int
    visual_scale: float
    min_row_height_px: int


GRADE_SPECS: Dict[str, GradeSpec] = {
    "Pre-K": GradeSpec(title_pt=22, question_pt=20, problems_per_page=8,  visual_scale=1.50, min_row_height_px=155),
    "K":     GradeSpec(title_pt=20, question_pt=18, problems_per_page=10, visual_scale=1.35, min_row_height_px=132),
    "1":     GradeSpec(title_pt=19, question_pt=17, problems_per_page=12, visual_scale=1.20, min_row_height_px=112),
    "2":     GradeSpec(title_pt=18, question_pt=16, problems_per_page=14, visual_scale=1.05, min_row_height_px=96),
    "3":     GradeSpec(title_pt=18, question_pt=16, problems_per_page=16, visual_scale=1.00, min_row_height_px=86),
    "4":     GradeSpec(title_pt=17, question_pt=15, problems_per_page=16, visual_scale=0.95, min_row_height_px=86),
    "5":     GradeSpec(title_pt=17, question_pt=15, problems_per_page=16, visual_scale=0.95, min_row_height_px=86),
}

GRADE_TOPICS: Dict[str, List[str]] = {
    "Pre-K": [
        "Count to 5", "Count to 10", "More or Less", "Trace Numbers 1-5",
        "Same & Different", "Basic Shapes", "AB Patterns", "Big & Small",
        "Missing Number 1-5", "Match Dots to Number",
    ],
    "K": [
        "Count to 20", "Ten Frames", "Add Within 5", "Add Within 10",
        "Subtract Within 5", "Subtract Within 10", "Number Bonds to 10",
        "Compare Numbers 1-20", "Missing Number 1-20", "2D & 3D Shapes",
    ],
    "1": [
        "Add Within 20", "Subtract Within 20", "Fact Families", "Missing Addends",
        "Tens & Ones", "Compare 2-Digit Numbers", "Skip Counting 2s 5s 10s",
        "Telling Time (Hour & Half)", "Coins Counting", "Simple Word Problems",
    ],
    "2": [
        "2-Digit Addition", "2-Digit Subtraction", "Add & Sub Within 100",
        "Place Value Hundreds", "Expanded Form", "Even or Odd",
        "Arrays & Multiplication", "Telling Time (5 Min)",
        "Measurement Inches/cm", "Two-Step Word Problems",
    ],
    "3": [
        "Multiplication Facts 0-12", "Division Facts 0-12", "Missing Factors",
        "3-Digit Addition & Sub", "Rounding 10 & 100", "Intro Fractions",
        "Equivalent Fractions", "Area & Perimeter", "Elapsed Time", "Multi-Step Word Problems",
    ],
    "4": [
        "Multi-Digit Multiplication", "Long Division", "Factors & Multiples",
        "Prime & Composite", "Add & Sub Like Fractions", "Compare Fractions",
        "Decimals Tenths/Hundredths", "Angles & Triangles",
        "Area & Perimeter Rectangles", "Unit Conversion",
    ],
    "5": [
        "Multiply Whole Numbers", "Divide by 2-Digit", "Order of Operations",
        "Unlike Fractions", "Multiply/Divide Fractions", "Decimal Operations",
        "Powers of 10", "Volume Prisms", "Coordinate Plane", "Percent & Ratio",
    ],
}

SUBFORMATS: List[str] = [
    "direct_equation",
    "missing_first",
    "missing_middle",
    "reverse_left",
    "true_false",
    "compare_box",
    "number_line_jump",
    "ten_frame_dots",
    "word_problem",
    "multiple_choice",
]

BORDER_STYLES: Dict[str, Dict[str, str]] = {
    "Classic Double": {"style": "double", "width": "3.5px", "radius": "10px"},
    "Rounded Slate":  {"style": "solid",  "width": "2.5px", "radius": "16px"},
    "Dotted Kids":    {"style": "dotted", "width": "3px",   "radius": "12px"},
    "Clean Box":      {"style": "solid",  "width": "2px",   "radius": "4px"},
}

FONT_OPTIONS: List[str] = [
    "Comic Neue",
    "Fredoka",
    "Nunito",
    "KGPrimaryPenmanship",
    "Arial",
]


def get_grade_spec(grade: str) -> GradeSpec:
    return GRADE_SPECS.get(grade, GRADE_SPECS["K"])


def get_grade_topics(grade: str) -> List[str]:
    return GRADE_TOPICS.get(grade, GRADE_TOPICS["K"])
