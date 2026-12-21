"""
grade_curriculum.py
หลักสูตรคณิตศาสตร์แยกตามระดับชั้น (Pre-K ถึง Grade 5)
- ระดับละ 10 Topics เฉพาะทาง
- แต่ละ Topic มี 10 Sub-formats ที่ต่างกันจริง
- กำหนดขนาดฟอนต์ (pt) และจำนวนข้อต่อหน้าตามระดับชั้น
"""
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class GradeTypography:
    title_pt: int
    question_pt: int
    sub_pt: int
    problems_per_page: int
    columns: int
    row_padding_px: int


GRADE_TYPOGRAPHY: Dict[str, GradeTypography] = {
    "Pre-K": GradeTypography(title_pt=22, question_pt=20, sub_pt=13, problems_per_page=8,  columns=2, row_padding_px=14),
    "K":     GradeTypography(title_pt=20, question_pt=18, sub_pt=12, problems_per_page=10, columns=2, row_padding_px=12),
    "1":     GradeTypography(title_pt=19, question_pt=17, sub_pt=11, problems_per_page=12, columns=2, row_padding_px=10),
    "2":     GradeTypography(title_pt=18, question_pt=16, sub_pt=11, problems_per_page=14, columns=2, row_padding_px=9),
    "3":     GradeTypography(title_pt=18, question_pt=16, sub_pt=10, problems_per_page=16, columns=2, row_padding_px=8),
    "4":     GradeTypography(title_pt=17, question_pt=15, sub_pt=10, problems_per_page=16, columns=2, row_padding_px=7),
    "5":     GradeTypography(title_pt=17, question_pt=15, sub_pt=10, problems_per_page=16, columns=2, row_padding_px=7),
}

# 10 Topics เฉพาะของแต่ละระดับชั้น
GRADE_TOPICS: Dict[str, List[str]] = {
    "Pre-K": [
        "Count to 5", "Count to 10", "More or Less", "Trace & Write Numbers",
        "Same & Different", "Basic Shapes", "AB Patterns", "Big & Small",
        "Missing Number 1-5", "Match Number to Dots",
    ],
    "K": [
        "Count to 20", "Ten Frames", "Add Within 5", "Add Within 10",
        "Subtract Within 5", "Subtract Within 10", "Number Bonds to 10",
        "Compare Numbers 1-20", "Missing Number 1-20", "2D & 3D Shapes",
    ],
    "1": [
        "Add Within 20", "Subtract Within 20", "Fact Families", "Missing Addends",
        "Place Value (Tens & Ones)", "Compare 2-Digit Numbers", "Skip Counting 2s 5s 10s",
        "Telling Time (Hour & Half)", "Coins (Penny Nickel Dime)", "Simple Word Problems",
    ],
    "2": [
        "2-Digit Addition", "2-Digit Subtraction", "Add & Sub Within 100",
        "Place Value (Hundreds)", "Expanded Form", "Even or Odd",
        "Arrays & Intro Multiplication", "Telling Time (5 Minutes)",
        "Measurement (Inches/cm)", "Two-Step Word Problems",
    ],
    "3": [
        "Multiplication Facts 0-12", "Division Facts 0-12", "Missing Factors",
        "3-Digit Addition & Sub", "Rounding to 10 & 100", "Intro Fractions",
        "Equivalent Fractions", "Area & Perimeter", "Elapsed Time", "Multi-Step Word Problems",
    ],
    "4": [
        "Multi-Digit Multiplication", "Long Division (1-Digit Divisor)",
        "Factors & Multiples", "Prime vs Composite", "Add & Sub Like Fractions",
        "Compare Fractions", "Decimals (Tenths & Hundredths)", "Angles & Triangles",
        "Area & Perimeter (Rectangles)", "Conversion (Length/Weight)",
    ],
    "5": [
        "Multiply Multi-Digit Whole", "Divide by 2-Digit Divisors",
        "Order of Operations (PEMDAS)", "Add & Sub Unlike Fractions",
        "Multiply & Divide Fractions", "Decimal Operations",
        "Powers of 10", "Volume of Rectangular Prisms",
        "Coordinate Plane Basics", "Percent & Ratio Intro",
    ],
}

# 10 Sub-formats (รูปแบบย่อย) ต่อ 1 Topic — ต่างกันจริงทั้งโครงสร้างและวิธีคิด
SUB_FORMATS: List[Dict[str, str]] = [
    {"id": "sf01", "name": "Direct Equation",        "desc": "โจทย์สมการตรงๆ"},
    {"id": "sf02", "name": "Missing First Box",      "desc": "เติมตัวเลขช่องแรก"},
    {"id": "sf03", "name": "Missing Second Box",     "desc": "เติมตัวเลขช่องกลาง"},
    {"id": "sf04", "name": "Reverse Answer Left",    "desc": "คำตอบอยู่ด้านซ้าย"},
    {"id": "sf05", "name": "True or False",          "desc": "เลือกจริงหรือเท็จ (T/F)"},
    {"id": "sf06", "name": "Compare (<, >, =)",      "desc": "เปรียบเทียบสองฝั่ง"},
    {"id": "sf07", "name": "Number Sequence",        "desc": "เติมเลขที่หายในลำดับ"},
    {"id": "sf08", "name": "Balance Equation",       "desc": "สมการสองฝั่งเท่ากัน"},
    {"id": "sf09", "name": "Mini Word Problem",      "desc": "โจทย์ปัญหาสั้น 1 บรรทัด"},
    {"id": "sf10", "name": "Pick the Correct One",   "desc": "ตัวเลือก A / B / C"},
]


def get_topics(grade: str) -> List[str]:
    return GRADE_TOPICS.get(grade, GRADE_TOPICS["K"])


def get_typography(grade: str) -> GradeTypography:
    return GRADE_TYPOGRAPHY.get(grade, GRADE_TYPOGRAPHY["K"])


def get_sub_formats() -> List[Dict[str, str]]:
    return list(SUB_FORMATS)
