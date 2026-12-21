"""
product_log.py
บันทึกประวัติการผลิตแพ็กขายลง CSV (สำหรับกันลงขายซ้ำและทำบัญชีสต็อกดิจิทัล)
"""
import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List


def suggest_price_usd(total_sets: int, has_visuals: bool = True) -> float:
    base = 2.50 + total_sets * 0.45 + (0.75 if has_visuals else 0.0)
    return round(min(max(base, 3.00), 18.00) * 2) / 2


def make_pack_fingerprint(
    grade: str,
    difficulty: str,
    topics: List[str],
    variants: int,
    n_problems: int,
) -> str:
    raw = f"{grade}|{difficulty}|{','.join(sorted(topics))}|v={variants}|n={n_problems}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def append_product_log(
    log_path: str,
    store_name: str,
    grade: str,
    difficulty: str,
    topics: List[str],
    variants: int,
    n_problems: int,
    qa_passed: bool,
    has_visuals: bool = True,
) -> Dict[str, object]:
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    total_sets = len(topics) * variants
    row: Dict[str, object] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fingerprint": make_pack_fingerprint(grade, difficulty, topics, variants, n_problems),
        "store": store_name,
        "grade": grade,
        "difficulty": difficulty,
        "topics": "; ".join(topics),
        "variants_per_topic": variants,
        "problems_per_sheet": n_problems,
        "total_sets": total_sets,
        "qa_passed": qa_passed,
        "suggested_price_usd": f"{suggest_price_usd(total_sets, has_visuals):.2f}",
    }

    write_header = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        if write_header:
            writer.writeheader()
        writer.writerow(row)

    return row
