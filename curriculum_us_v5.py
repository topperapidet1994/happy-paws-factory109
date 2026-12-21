"""
curriculum_us_v5.py
หลักสูตรคณิตศาสตร์ระดับ Pre-K ถึง Grade 5 อ้างอิงแนวทาง US Common Core (CCSS)
- ระดับละ 10 Topics เฉพาะทาง
- 10 Sub-formats ต่อ Topic
- คำชี้แจง (Directions) ชัดเจนตรงหัวข้อ
- สเปกฟอนต์และจำนวนข้อต่อหน้า (K: title=20pt, question=18pt)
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
    "Pre-K": GradeSpec(title_pt=22, question_pt=20, problems_per_page=8,  visual_scale=1.35, min_row_height_px=155),
    "K":     GradeSpec(title_pt=20, question_pt=18, problems_per_page=10, visual_scale=1.25, min_row_height_px=132),
    "1":     GradeSpec(title_pt=19, question_pt=17, problems_per_page=10, visual_scale=1.15, min_row_height_px=132),
    "2":     GradeSpec(title_pt=18, question_pt=16, problems_per_page=12, visual_scale=1.05, min_row_height_px=112),
    "3":     GradeSpec(title_pt=18, question_pt=16, problems_per_page=12, visual_scale=1.00, min_row_height_px=112),
    "4":     GradeSpec(title_pt=17, question_pt=15, problems_per_page=12, visual_scale=0.95, min_row_height_px=112),
    "5":     GradeSpec(title_pt=17, question_pt=15, problems_per_page=12, visual_scale=0.95, min_row_height_px=112),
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

SUBFORMATS: List[str] = [
    "standard_box",
    "missing_first",
    "missing_middle",
    "number_line_jump",
    "ten_frame_visual",
    "clock_reading",
    "compare_boxes",
    "true_false_bottom",
    "mcq_bottom",
    "word_problem_box",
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

TOPIC_DIRECTIONS: Dict[str, str] = {
    "clock": "Directions: Read each analog clock carefully and write the time in the answer box (or select A, B, or C).",
    "ten_frame": "Directions: Count the dots in each ten frame and write the total in the box.",
    "compare": "Directions: Solve both sides if needed, then write >, <, or = inside the square box.",
    "fraction": "Directions: Look at the shaded fraction model and write the matching fraction in the box.",
    "place_value": "Directions: Identify the value or expanded form and write your answer neatly in the box.",
    "word": "Directions: Read each word problem carefully, show your thinking, and write the final answer in the box.",
    "sub": "Directions: Subtract to find the difference. Write your answer in the square box.",
    "mul": "Directions: Multiply to find the product. Write your answer in the square box.",
    "div": "Directions: Divide to find the quotient. Write your answer in the square box.",
    "add": "Directions: Add to find the sum. Use the visual model if provided and write your answer in the box.",
}


def get_grade_spec(grade: str) -> GradeSpec:
    return GRADE_SPECS.get(grade, GRADE_SPECS["K"])


def get_grade_topics(grade: str) -> List[str]:
    return GRADE_TOPICS.get(grade, GRADE_TOPICS["K"])
