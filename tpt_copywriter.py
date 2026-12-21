"""
tpt_copywriter.py
สร้างข้อความลงขาย Teachers Pay Teachers (Title, Description, Tags, Checklist)
"""
from typing import List


def build_tpt_listing(
    store_name: str,
    grade: str,
    difficulty: str,
    topics: List[str],
    variants_per_topic: int,
    problems_per_sheet: int,
) -> str:
    grade_label = "Kindergarten" if grade == "K" else f"Grade {grade}"
    topics_str = ", ".join(topics) if topics else "Math Practice"
    total_sets = len(topics) * variants_per_topic

    title = (
        f"{grade_label} {difficulty} Math Worksheets & Answer Keys | "
        f"{topics[0] if topics else 'Mixed'} Bundle ({total_sets} Sets)"
    )

    bullets = "\n".join(f"- {t} ({variants_per_topic} differentiated variants, {problems_per_sheet} problems each)" for t in topics)

    return f"""TITLE:
{title}

STORE:
{store_name}

DESCRIPTION:
Save prep time with these print-ready {grade_label} math worksheets designed for centers, morning work, homework, intervention, and sub plans.

What's Included:
{bullets}
- Complete Teacher Answer Keys
- Crisp vector SVG visuals (number lines, ten frames, base-ten blocks, fraction models, clocks)
- US Letter (8.5 x 11 in) PDF format

Topics Covered:
{topics_str}

TERMS OF USE:
Single classroom / personal use by {store_name}.
"""
