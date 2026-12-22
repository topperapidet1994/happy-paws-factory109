"""
curriculum_us_v6.py
Happy Paws Learning — US K-5 Curriculum Specs, Topics & Sub-formats
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class GradeSpec:
    grade: str
    problems_per_page: int
    question_pt: int
    max_num: int


GRADE_SPECS: Dict[str, GradeSpec] = {
    "Pre-K": GradeSpec("Pre-K", problems_per_page=8, question_pt=17, max_num=5),
    "K": GradeSpec("K", problems_per_page=8, question_pt=17, max_num=10),
    "1": GradeSpec("1", problems_per_page=10, question_pt=15, max_num=100),
    "2": GradeSpec("2", problems_per_page=10, question_pt=14, max_num=1000),
    "3": GradeSpec("3", problems_per_page=10, question_pt=13, max_num=1000),
    "4": GradeSpec("4", problems_per_page=10, question_pt=12, max_num=10000),
    "5": GradeSpec("5", problems_per_page=10, question_pt=12, max_num=100000),
}

GRADE_TOPICS: Dict[str, List[str]] = {
    "Pre-K": [
        "Picture Counting (1-5)",
        "Ten Frames (1-5)",
        "Basic Shapes Identification",
        "Simple Repeating Patterns",
        "Compare Groups (More / Less)",
        "Picture Addition (Sums to 5)",
        "Picture Subtraction (Within 5)",
        "Missing Number (1-5)",
        "Number Line Hops (0-5)",
        "Count & True/False Check",
    ],
    "K": [
        "Picture Counting (1-10)",
        "Ten Frames (1-10)",
        "Compare Numbers (>, <, =)",
        "Picture Compare Groups",
        "Addition Within 10",
        "Subtraction Within 10",
        "Missing Addends (To 10)",
        "Skip Counting by 10s",
        "Shapes & Sides Count",
        "Number Line Addition (0-10)",
    ],
    "1": [
        "Telling Time (Hour & Half Hour)",
        "Compare 2-Digit Numbers",
        "Picture Counting & MCQ",
        "Ten Frames & Place Value",
        "Addition Within 20",
        "Subtraction Within 20",
        "Missing Numbers (Within 20)",
        "Skip Counting (2s, 5s, 10s)",
        "Number Line Jumps (0-20)",
        "Word Problems (Add & Subtract)",
    ],
    "2": [
        "Place Value (Hundreds, Tens, Ones)",
        "2-Digit Addition & Subtraction",
        "Compare 3-Digit Numbers",
        "Skip Counting (5s, 10s, 100s)",
        "Telling Time (5-Minute Intervals)",
        "Number Line Operations (0-100)",
        "Missing Addends (Within 100)",
        "Basic Fractions (Halves, Thirds, Fourths)",
        "Measurement & Perimeter",
        "Two-Step Word Problems",
    ],
    "3": [
        "Multiplication Facts (0-12)",
        "Division Facts (Within 100)",
        "Fact Families (Multiply & Divide)",
        "Fractions on Bars (Compare & Identify)",
        "Rounding to Nearest 10 & 100",
        "Elapsed & Analog Clocks",
        "Area & Perimeter Rectangles",
        "Missing Factors & Quotients",
        "3-Digit Add & Subtract",
        "Multi-Step Word Problems",
    ],
    "4": [
        "Multi-Digit Multiplication",
        "Long Division with Remainders",
        "Equivalent Fractions & Bars",
        "Decimals (Tenths & Hundredths)",
        "Compare Decimals & Fractions",
        "Rounding (Thousands & Ten-Thousands)",
        "Factors, Multiples & Prime Check",
        "Order of Operations (No Parentheses)",
        "Angles, Area & Perimeter",
        "Fraction Word Problems",
    ],
    "5": [
        "Decimal Addition & Subtraction",
        "Decimal Multiplication & Division",
        "Fraction Addition & Subtraction",
        "Fraction Multiplication",
        "Order of Operations (PEMDAS)",
        "Powers of 10 & Place Value",
        "Volume of Rectangular Prisms",
        "Rounding Decimals",
        "Compare Expressions (>, <, =)",
        "Multi-Step Mixed Word Problems",
    ],
}

TOPIC_SUBFORMATS: Dict[str, List[str]] = {
    "Picture Counting (1-5)": ["Count Box", "MCQ (A/B/C)", "True/False"],
    "Ten Frames (1-5)": ["Ten Frame Count", "Ten Frame MCQ", "Ten Frame T/F"],
    "Basic Shapes Identification": ["Shape Name MCQ", "Shape T/F"],
    "Simple Repeating Patterns": ["Next Shape MCQ", "Pattern T/F"],
    "Compare Groups (More / Less)": ["Picture Compare", "Compare T/F"],
    "Picture Addition (Sums to 5)": ["Picture Math", "MCQ (A/B/C)"],
    "Picture Subtraction (Within 5)": ["Picture Math", "MCQ (A/B/C)"],
    "Missing Number (1-5)": ["Missing Box", "MCQ (A/B/C)"],
    "Number Line Hops (0-5)": ["Number Line", "MCQ (A/B/C)"],
    "Count & True/False Check": ["True/False", "Count Box"],
    "Picture Counting (1-10)": ["Count Box", "MCQ (A/B/C)", "True/False"],
    "Ten Frames (1-10)": ["Ten Frame Count", "Ten Frame MCQ", "Ten Frame T/F"],
    "Compare Numbers (>, <, =)": ["Compare Box", "MCQ (A/B/C)", "True/False"],
    "Picture Compare Groups": ["Picture Compare", "MCQ (A/B/C)"],
    "Addition Within 10": ["Equation Box", "MCQ (A/B/C)", "True/False"],
    "Subtraction Within 10": ["Equation Box", "MCQ (A/B/C)", "True/False"],
    "Missing Addends (To 10)": ["Missing Box", "MCQ (A/B/C)"],
    "Skip Counting by 10s": ["Skip Sequence", "MCQ (A/B/C)"],
    "Shapes & Sides Count": ["Shape Name MCQ", "True/False"],
    "Number Line Addition (0-10)": ["Number Line", "MCQ (A/B/C)"],
    "Telling Time (Hour & Half Hour)": ["Clock Write", "Clock MCQ", "Clock T/F"],
    "Compare 2-Digit Numbers": ["Compare Box", "MCQ (A/B/C)", "True/False"],
    "Picture Counting & MCQ": ["MCQ (A/B/C)", "Count Box", "True/False"],
    "Ten Frames & Place Value": ["Ten Frame Count", "Place Value Box"],
    "Addition Within 20": ["Equation Box", "MCQ (A/B/C)", "True/False"],
    "Subtraction Within 20": ["Equation Box", "MCQ (A/B/C)", "True/False"],
    "Missing Numbers (Within 20)": ["Missing Box", "MCQ (A/B/C)"],
    "Skip Counting (2s, 5s, 10s)": ["Skip Sequence", "MCQ (A/B/C)"],
    "Number Line Jumps (0-20)": ["Number Line", "MCQ (A/B/C)"],
    "Word Problems (Add & Subtract)": ["Word Problem", "MCQ (A/B/C)"],
    "Place Value (Hundreds, Tens, Ones)": ["Place Value Box", "MCQ (A/B/C)", "True/False"],
    "2-Digit Addition & Subtraction": ["Equation Box", "MCQ (A/B/C)", "True/False"],
    "Compare 3-Digit Numbers": ["Compare Box", "MCQ (A/B/C)", "True/False"],
    "Skip Counting (5s, 10s, 100s)": ["Skip Sequence", "MCQ (A/B/C)"],
    "Telling Time (5-Minute Intervals)": ["Clock Write", "Clock MCQ", "Clock T/F"],
    "Number Line Operations (0-100)": ["Number Line", "MCQ (A/B/C)"],
    "Missing Addends (Within 100)": ["Missing Box", "MCQ (A/B/C)"],
    "Basic Fractions (Halves, Thirds, Fourths)": ["Fraction Bar", "Fraction MCQ", "Fraction T/F"],
    "Measurement & Perimeter": ["Area/Perimeter Box", "MCQ (A/B/C)"],
    "Two-Step Word Problems": ["Word Problem", "MCQ (A/B/C)"],
    "Multiplication Facts (0-12)": ["Equation Box", "MCQ (A/B/C)", "True/False"],
    "Division Facts (Within 100)": ["Equation Box", "MCQ (A/B/C)", "True/False"],
    "Fact Families (Multiply & Divide)": ["Missing Box", "Equation Box"],
    "Fractions on Bars (Compare & Identify)": ["Fraction Bar", "Fraction MCQ", "Fraction T/F"],
    "Rounding to Nearest 10 & 100": ["Rounding Box", "MCQ (A/B/C)", "True/False"],
    "Elapsed & Analog Clocks": ["Clock Write", "Clock MCQ", "Clock T/F"],
    "Area & Perimeter Rectangles": ["Area/Perimeter Box", "MCQ (A/B/C)"],
    "Missing Factors & Quotients": ["Missing Box", "MCQ (A/B/C)"],
    "3-Digit Add & Subtract": ["Equation Box", "MCQ (A/B/C)", "True/False"],
    "Multi-Step Word Problems": ["Word Problem", "MCQ (A/B/C)"],
    "Multi-Digit Multiplication": ["Equation Box", "MCQ (A/B/C)", "True/False"],
    "Long Division with Remainders": ["Equation Box", "MCQ (A/B/C)"],
    "Equivalent Fractions & Bars": ["Fraction Bar", "Fraction MCQ", "Fraction T/F"],
    "Decimals (Tenths & Hundredths)": ["Decimal Box", "MCQ (A/B/C)", "True/False"],
    "Compare Decimals & Fractions": ["Compare Box", "MCQ (A/B/C)", "True/False"],
    "Rounding (Thousands & Ten-Thousands)": ["Rounding Box", "MCQ (A/B/C)", "True/False"],
    "Factors, Multiples & Prime Check": ["True/False", "MCQ (A/B/C)"],
    "Order of Operations (No Parentheses)": ["Order Ops Box", "MCQ (A/B/C)"],
    "Angles, Area & Perimeter": ["Area/Perimeter Box", "MCQ (A/B/C)"],
    "Fraction Word Problems": ["Word Problem", "MCQ (A/B/C)"],
    "Decimal Addition & Subtraction": ["Decimal Box", "MCQ (A/B/C)", "True/False"],
    "Decimal Multiplication & Division": ["Decimal Box", "MCQ (A/B/C)"],
    "Fraction Addition & Subtraction": ["Fraction MCQ", "Equation Box"],
    "Fraction Multiplication": ["Equation Box", "MCQ (A/B/C)"],
    "Order of Operations (PEMDAS)": ["Order Ops Box", "MCQ (A/B/C)"],
    "Powers of 10 & Place Value": ["Place Value Box", "MCQ (A/B/C)", "True/False"],
    "Volume of Rectangular Prisms": ["Area/Perimeter Box", "MCQ (A/B/C)"],
    "Rounding Decimals": ["Rounding Box", "MCQ (A/B/C)", "True/False"],
    "Compare Expressions (>, <, =)": ["Compare Box", "MCQ (A/B/C)", "True/False"],
    "Multi-Step Mixed Word Problems": ["Word Problem", "MCQ (A/B/C)"],
}

BORDER_STYLES: Dict[str, Dict[str, str]] = {
    "Classic Double": {"width": "3px", "style": "double", "radius": "10px"},
    "Clean Solid": {"width": "2.4px", "style": "solid", "radius": "8px"},
    "Soft Dashed": {"width": "2.2px", "style": "dashed", "radius": "12px"},
}

FONT_OPTIONS: List[str] = [
    "KGPrimaryPenmanship",
    "Comic Neue",
    "Arial",
    "DejaVu Sans",
]


def get_grade_spec(grade: str) -> GradeSpec:
    return GRADE_SPECS.get(grade, GRADE_SPECS["1"])


def get_grade_topics(grade: str) -> List[str]:
    return list(GRADE_TOPICS.get(grade, GRADE_TOPICS["1"]))


def allowed_subformats(topic: str) -> List[str]:
    if topic in TOPIC_SUBFORMATS:
        return list(TOPIC_SUBFORMATS[topic])
    return ["Equation Box", "MCQ (A/B/C)", "True/False"]
