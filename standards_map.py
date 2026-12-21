"""
standards_map.py
จับคู่หัวข้อและระดับชั้นกับรหัสมาตรฐาน Common Core State Standards (CCSS) แบบย่อ
"""
from typing import Dict, List


CCSS_MAP: Dict[str, Dict[str, str]] = {
    "Addition": {
        "K": "K.OA.A.1, K.OA.A.5",
        "1": "1.OA.C.6",
        "2": "2.OA.B.2",
        "3": "3.NBT.A.2",
        "4": "4.NBT.B.4",
        "5": "5.NBT.B.7",
    },
    "Subtraction": {
        "K": "K.OA.A.1, K.OA.A.5",
        "1": "1.OA.C.6",
        "2": "2.OA.B.2",
        "3": "3.NBT.A.2",
        "4": "4.NBT.B.4",
        "5": "5.NBT.B.7",
    },
    "Multiplication": {
        "2": "2.OA.C.4",
        "3": "3.OA.C.7",
        "4": "4.NBT.B.5",
        "5": "5.NBT.B.5",
    },
    "Division": {
        "3": "3.OA.C.7",
        "4": "4.NBT.B.6",
        "5": "5.NBT.B.6",
    },
    "Missing Addends": {
        "K": "K.OA.A.4",
        "1": "1.OA.D.8",
        "2": "2.OA.B.2",
    },
    "Word Problems": {
        "K": "K.OA.A.2",
        "1": "1.OA.A.1",
        "2": "2.OA.A.1",
        "3": "3.OA.A.3",
        "4": "4.OA.A.2",
        "5": "5.NF.A.2",
    },
    "Fractions": {
        "2": "2.G.A.3",
        "3": "3.NF.A.1, 3.NF.A.3",
        "4": "4.NF.B.3",
        "5": "5.NF.A.1",
    },
    "Decimals": {
        "4": "4.NF.C.6",
        "5": "5.NBT.B.7",
    },
    "Percentages": {
        "5": "5.NBT.A.3",
    },
    "Area & Perimeter": {
        "3": "3.MD.C.7, 3.MD.D.8",
        "4": "4.MD.A.3",
        "5": "5.NF.B.4",
    },
    "Telling Time": {
        "1": "1.MD.B.3",
        "2": "2.MD.C.7",
        "3": "3.MD.A.1",
    },
    "Place Value": {
        "K": "K.NBT.A.1",
        "1": "1.NBT.B.2",
        "2": "2.NBT.A.1",
        "3": "3.NBT.A.1",
        "4": "4.NBT.A.2",
        "5": "5.NBT.A.1",
    },
}


def get_standards(topic: str, grade: str) -> str:
    return CCSS_MAP.get(topic, {}).get(grade, "CCSS Math Practice")


def get_bundle_standards(topics: List[str], grade: str) -> str:
    codes = []
    for t in topics:
        code = CCSS_MAP.get(t, {}).get(grade)
        if code:
            for c in code.split(","):
                c = c.strip()
                if c not in codes:
                    codes.append(c)
    return ", ".join(codes) if codes else "CCSS Math Practice"
